"""Model steps that run the real model (bmi-driver: Noah-OWP + C CFE):
baseline   one uncalibrated pass, Noah outputs saved as f64; SWE scored against NWM
snow       stage 1 (Noah snow vs NWM SWE) on the catchments the gate picks, via calibrate.py
bundle     Noah pass with the stage-1 values (or the baseline's, if stage 1 didn't run), then the
           Rust kernel's input bundle (rust/validation/make_bundle.py)

The model pass is shared code: write a realization, run the engine, read the outputs. It is the
same on the Docker and native engines (calibrate.run_bmi_driver dispatches on CAL_NATIVE_ENGINE).
"""

import json
import shutil
from pathlib import Path

import numpy as np
import pandas as pd
import xarray as xr

from .. import ui
from ..engine import calib_lib, python
from ..method import to_toml
from ..paths import REPO, SCRIPTS
from ..pipeline import Run, sh

NOAH_VARS = ("QINSUR", "EVAPOTRANS", "SNEQV")


# ---------------------------------------------------------------- shared model pass
def work_dir(run: Run) -> Path:
    """The run's NGIAB working copy (made once; every model pass writes its own realization)."""
    w = run.dir / "work"
    if not (w / "config" / "realization.json").exists():
        if w.exists():
            shutil.rmtree(w)  # a half-made copy from an interrupted run (inside this run's folder)
        shutil.copytree(run.basin, w, ignore=shutil.ignore_patterns("raw_gridded_data.nc"))
        if run.engine.kind == "native":
            calib_lib(run.engine).localize_work(w)
    return w


def model_pass(run: Run, tag: str, out_vars, space=None, values=None, fixed=None, f64: bool = True) -> Path:
    """Run every catchment over the full period. Returns the output folder (<cat>.f64/.json, or
    <cat>.csv with f64=False)."""
    C = calib_lib(run.engine)
    w = work_dir(run)
    template, area = C.load_template(w)
    cats = list(area.index)
    if space is None:
        space, values = C.ParamSpace({}), np.empty((len(cats), 0))
    real_path = w / "config" / "realization.json"
    orig = w / "config" / "realization.template.json"
    if not orig.exists():
        shutil.copy(real_path, orig)  # keep NGIAB's own realization; passes overwrite realization.json
    template = json.loads(orig.read_text())
    C.write_realization(template, cats, values, space, real_path, output_variables=tuple(out_vars), fixed=fixed)
    out_rel = f"outputs/{tag}"
    if f64:
        real = json.loads(real_path.read_text())
        real["output_format"], real["output_root"] = "f64", out_rel
        real_path.write_text(json.dumps(real, indent=1))
    out = w / (out_rel if f64 else "outputs/bmi-driver")
    if f64:
        if out.exists():
            shutil.rmtree(out)
        out.mkdir(parents=True)
    (run.dir / "logs").mkdir(exist_ok=True)
    try:
        t = C.run_bmi_driver(w, run.method["engine"]["bmi_driver_image"], run.threads, run.dir / "logs" / f"{tag}.log")
    finally:
        shutil.copy(orig, real_path)  # the work folder always holds NGIAB's realization between passes
    ui.detail(f"model pass {tag}: {len(cats)} catchments in {t:.1f}s")
    return out


def read_f64(folder: Path, cat: str, var: str) -> pd.Series:
    meta = json.loads((folder / f"{cat}.json").read_text())
    a = np.fromfile(folder / f"{cat}.f64", dtype="<f8").reshape(len(meta["columns"]), meta["n_steps"])
    idx = pd.to_datetime(meta["start_epoch"] + 3600 * np.arange(meta["n_steps"]), unit="s")
    return pd.Series(a[meta["columns"].index(var)], index=idx)


# ---------------------------------------------------------------- baseline
def baseline(run: Run):
    out = model_pass(run, "noah_baseline", NOAH_VARS)
    C = calib_lib(run.engine)
    _, area = C.load_template(run.dir / "work")
    cats = list(area.index)
    m = swe_metrics(out, run.nwm, cats)
    m.to_csv(run.dir / "baseline_swe.csv", index=False)
    snowy = m[m.nwm_mean_peak_mm >= run.method["snow"]["min_peak_mm"]]
    med = float(snowy.swe_kge.median()) if len(snowy) else float("nan")
    s = f"{len(cats)} catchments; {len(snowy)} with snow" + (f" (median SWE KGE vs NWM {med:.2f})" if len(snowy) else "")
    return "done", s, {"snowy": len(snowy)}


def swe_metrics(out: Path, nwm: Path, cats) -> pd.DataFrame:
    """Per catchment, the stage-1 gate's metrics (compare_noah_swe.score, SWE part only), scored at
    NWM's 3-hourly valid times over the whole record."""
    import sys
    sys.path.insert(0, str(SCRIPTS))
    from compare_noah_swe import kge, meltout  # noqa: E402
    land = xr.open_dataset(next(nwm.glob("nwm_ldasout_*.nc")))
    t = pd.DatetimeIndex(land.time.values)
    rows = []
    for c in cats:
        o = land["SNEQV"].sel(cat_id=c).to_pandas()
        s = read_f64(out, c, "SNEQV").reindex(t)
        wy = o.index.year + (o.index.month >= 10)
        dts = []
        for y in np.unique(wy):
            mk = wy == y
            if mk.sum() < 2900 or o[mk].max() < 10:
                continue
            oy, sy = o[mk], s[mk]
            to, ts = meltout(oy, oy.idxmax(), oy.max()), meltout(sy, oy.idxmax(), oy.max())
            if pd.notna(to) and pd.notna(ts):
                dts.append((ts - to).total_seconds() / 86400)
        full = o.groupby(wy).size() >= 2900
        rows.append({"cat_id": c, "swe_kge": kge(s.to_numpy(), o.to_numpy()),
                     "meltout_days": np.median(dts) if dts else np.nan,
                     "nwm_mean_peak_mm": float(o.groupby(wy).max()[full].mean())})
    land.close()
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- snow (stage 1)
def snow(run: Run):
    sm = run.method["snow"]
    if not sm["enabled"]:
        return "skipped", "disabled in the method", {"gated": 0}
    m = pd.read_csv(run.dir / "baseline_swe.csv")
    q = (f"nwm_mean_peak_mm >= {sm['min_peak_mm']} and "
         f"(swe_kge < {sm['max_swe_kge']} or abs(meltout_days) > {sm['max_meltout_days']})")
    gated = m.query(q)
    if gated.empty:
        return "skipped", "no catchment needs it (no snow, or Noah's snow already fits NWM)", {"gated": 0}
    p = run.method["period"]
    cfg = {"run": {
        "basin": str(run.dir / "work"), "nwm_dir": str(run.nwm), "target": "swe",
        "score_start": p["calib_start"], "score_end": p["calib_end"],
        "iterations": int(sm["iterations"]), "seed": int(sm["seed"]), "procs": run.threads,
        "engine": "bmi-driver", "engine_image": run.method["engine"]["bmi_driver_image"],
        "image": run.method["engine"]["image"], "objective": "kge", "dds_r": float(sm["dds_r"]),
        "noah_only": True, "output_format": "f64",
        "select_metrics": str(run.dir / "baseline_swe.csv"), "select_query": q},
        "params": sm["params"]}
    cfg_path = run.dir / "stage1.toml"
    cfg_path.write_text("# generated by ngencal: stage 1, Noah snow vs NWM SWE\n" + to_toml(cfg))
    stage = run.dir / "stage1"
    if stage.exists():
        shutil.rmtree(stage)  # this run's earlier, unfinished stage 1 (calibrate.py won't overwrite)
    sh(python() + [SCRIPTS / "calibrate.py", cfg_path, "--name", "stage1", "--out-root", run.dir],
       run.dir / "logs" / "stage1.log", env=run.engine.script_env(), progress_prefix="snow")
    best = pd.read_csv(stage / "best_params.csv")
    hist = pd.read_csv(stage / "history.csv", usecols=["iteration", "kge"])
    before = hist[hist.iteration == 0].kge.median()  # uncalibrated, same window as the calibrated score
    return "done", (f"{len(gated)} of {len(m)} catchments; SWE KGE vs NWM {before:.2f} -> {best.kge.median():.2f} "
                    "(calibration years)"), {"gated": int(len(gated))}


# ---------------------------------------------------------------- bundle
def stage2_config(run: Run, params: dict, name: str) -> Path:
    """A calibrate.py/cfe-calib TOML for stage 2 with the given [params.CFE] table."""
    p, cm = run.method["period"], run.method["calibrate"]
    rc = {"basin": str(run.dir / "work"), "nwm_dir": str(run.nwm_targets), "target": "flow",
          "score_start": p["calib_start"], "score_end": p["calib_end"],
          "iterations": int(cm["iterations"]), "seed": 1, "procs": 1, "engine": "bmi-driver",
          "image": run.method["engine"]["image"], "objective": cm["objective"],
          "et_weight": float(cm["et_weight"]), "et_tolerance": float(cm["et_tolerance"]), "dds_r": float(cm["dds_r"])}
    # optional flow-term variants of the objective (Rust kernel, rust/cfe-calib/src/flowmetric.rs)
    for k in ("flow_metric", "score_step_hours", "lowflow_transform", "lowflow_weight", "split_wy",
              "vol_weight", "vol_tolerance"):
        if k in cm:
            rc[k] = cm[k]
    if (run.dir / "stage1" / "best_params.csv").exists() and run.info("snow").get("status") == "done":
        rc["fixed_params"] = str(run.dir / "stage1" / "best_params.csv")
    path = run.dir / f"{name}.toml"
    path.write_text(f"# generated by ngencal: stage 2 ({name})\n" + to_toml({"run": rc, "params": {"CFE": params}}))
    return path


def snow_fixed(run: Run, cats) -> dict | None:
    if run.info("snow").get("status") != "done":
        return None
    return calib_lib(run.engine).load_fixed(run.dir / "stage1" / "best_params.csv", cats, [])


def bundle(run: Run):
    C = calib_lib(run.engine)
    _, area = C.load_template(run.dir / "work")
    cats = list(area.index)
    fixed = snow_fixed(run, cats)
    noah = model_pass(run, "noah_snow", NOAH_VARS, fixed=fixed) if fixed else run.dir / "work" / "outputs" / "noah_baseline"
    cfg = stage2_config(run, run.method["calibrate"]["params"]["CFE"], "stage2_all")
    b = run.dir / "bundle"
    if b.exists():
        shutil.rmtree(b)  # this run's own earlier bundle (make_bundle.py won't overwrite)
    # catchments with no NWM target at all (their only reaches are missing from the retrospective,
    # seen at border gauges) can't be calibrated: left out here, given the basin median at evaluate
    no_t = no_target(run, cats)
    extra = []
    if no_t:
        keep = run.dir / "bundle_cats.csv"
        pd.DataFrame({"cat_id": [c for c in cats if c not in no_t]}).to_csv(keep, index=False)
        pd.DataFrame({"cat_id": no_t}).to_csv(run.dir / "no_target.csv", index=False)
        extra = ["--cats", keep]
    sh(python() + [REPO / "rust" / "validation" / "make_bundle.py", cfg, noah, b] + extra, run.dir / "logs" / "bundle.log")
    mb = sum(f.stat().st_size for f in b.iterdir()) / 1e6
    left = f"; {len(no_t)} with no NWM target left out" if no_t else ""
    return "done", f"{len(cats) - len(no_t)} catchments, {mb:.0f} MB{left}" + (" (Noah with stage-1 snow values)" if fixed else ""), {}


def no_target(run: Run, cats) -> list:
    """Catchments none of whose crosswalk reaches is in the fetched CHRTOUT."""
    xw = pd.read_csv(run.nwm_targets / "crosswalk.csv")
    ds = xr.open_dataset(next(run.nwm_targets.glob("nwm_chrtout_*.nc")))
    have = set(xw[xw.nwm_feature_id.isin(ds.feature_id.values)].cat_id)
    ds.close()
    return [c for c in cats if c not in have]
