"""evaluate: score the calibrated parameters on the held-out years, with the real model.

1. Rerun the full model (bmi-driver: Noah + C CFE) over the whole period, uncalibrated and
   calibrated, and score each catchment's flow against its NWM target, in the calibration and
   held-out windows: nMAE (mean |sim - NWM| / mean NWM, the headline metric, D0.7) and KGE. Medians leave out catchments whose target failed QA (`flag`).
2. Basin total (sum of catchment flows, not routed) against NWM's summed targets, daily.
3. Against the USGS gauge at the outlet, daily and monthly, with NWM's summed targets scored the
   same way as the reference. Unrouted, so hourly timing is not compared (--route: planned).
4. ET: calibrated CFE ET / NWM ET per catchment (Rust kernel, same parameters).
5. Physical checks on the calibrated parameters (Q3.13, D3.8; scripts/param_checks.py): per catchment
   impossible / implausible / pegged flags, nearest soil texture and soil store, written to
   param_checks.csv for the catchment's provenance. A diagnostic, not a filter.
Also checks that the kernel and the C model agree on the held-out KGE (they should, closely).
"""

import importlib.util
import json
from pathlib import Path

import numpy as np
import pandas as pd

from .. import ui
from ..engine import calib_lib
from ..pipeline import Run
from .kernel import score
from .model import model_pass, snow_fixed
from ..paths import SCRIPTS

# per-catchment provenance columns from param_checks.check()
CHECK_COLS = ["any_impossible", "any_implausible", "impl_texture", "impl_fc_le_wilt", "impl_gw_fast",
              "texture_nearest", "texture_nearest_apriori", "soil_storage_mm", "soil_storage_mm_apriori",
              "maxsmc_below_porosity", "gw_half_h", "n_pegged", "pegged", "pegged_class"]


def physical_checks(run_dir: Path) -> dict | None:
    """param_checks.py on the run's best_params.csv against the bundle's a priori values and the
    stage-2 ranges. Writes param_checks.csv; returns shares for eval.json (None if no bundle)."""
    meta, cfg, bp = run_dir / "bundle" / "meta.json", run_dir / "stage2.toml", run_dir / "best_params.csv"
    if not (meta.exists() and cfg.exists() and bp.exists()):
        return None
    spec = importlib.util.spec_from_file_location("param_checks", SCRIPTS / "param_checks.py")
    pc = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pc)
    apri, _ = pc.load_apriori(meta)
    r = pc.check(pc.read_best_params(bp), apri, pc.load_space(cfg))
    r[CHECK_COLS].to_csv(run_dir / "param_checks.csv", float_format="%.6g")
    return {"any_impossible": round(float(r.any_impossible.mean()), 3),
            "any_implausible": round(float(r.any_implausible.mean()), 3),
            "pegged_share": round(float((r.n_pegged > 0).mean()), 3),
            "catchments": int(len(r))}


def kge(s, o) -> float:
    s, o = np.asarray(s, float), np.asarray(o, float)
    ok = np.isfinite(s) & np.isfinite(o)
    s, o = s[ok], o[ok]
    if len(s) < 3 or o.std() == 0 or s.std() == 0 or o.mean() == 0:
        return float("nan")
    r = np.corrcoef(s, o)[0, 1]
    return float(1 - np.sqrt((r - 1) ** 2 + (s.std() / o.std() - 1) ** 2 + (s.mean() / o.mean() - 1) ** 2))


def nmae(s, o) -> float:
    """mean |sim - obs| / mean obs (D0.7): plain distance from the target, as a share of its mean flow."""
    s, o = np.asarray(s, float), np.asarray(o, float)
    ok = np.isfinite(s) & np.isfinite(o)
    s, o = s[ok], o[ok]
    if len(s) < 3 or o.mean() <= 0:
        return float("nan")
    return float(np.abs(s - o).mean() / o.mean())


def evaluate(run: Run):
    C = calib_lib(run.engine)
    p = run.method["period"]
    w = run.dir / "work"
    _, area = C.load_template(w)
    cats = list(area.index)
    windows = {"calib": (p["calib_start"], p["calib_end"]), "valid": (p["valid_start"], p["valid_end"])}
    # both windows, in either order (the C1o oracle calibrates on the later years)
    full = pd.date_range(min(p["calib_start"], p["valid_start"]), max(p["calib_end"], p["valid_end"]), freq="h")
    obs = pd.DataFrame(C.load_target(run.nwm_targets, cats, full), index=full, columns=cats)
    # scaled targets (--targets budget / k2): also score against plain NWM, for comparison with nwm runs
    raw = pd.DataFrame(C.load_target(run.nwm, cats, full), index=full, columns=cats) if run.nwm_targets != run.nwm else obs
    tc = pd.read_csv(run.nwm / "target_check.csv").set_index("divide_id")
    qa_ok = ~tc["flag"].reindex(cats).fillna(True).astype(bool)

    best = pd.read_csv(run.dir / "best_params.csv").set_index("cat_id").reindex(cats)
    # catchments left out of the bundle (no NWM target): the basin median, so the outlet sum stays whole
    best = best.fillna(best.median())
    names = [c.split(".", 1)[1] for c in best.columns if c.startswith("CFE.")]
    space = C.ParamSpace({"CFE": {n: run.method["calibrate"]["params"]["CFE"][n] for n in names}})
    values = best[[f"CFE.{n}" for n in names]].to_numpy()
    fixed = snow_fixed(run, cats)

    sims = {}
    for tag, kw in {"baseline": {}, "calibrated": dict(space=space, values=values, fixed=fixed)}.items():
        model_pass(run, f"eval_{tag}", ("Q_OUT",), f64=False, **kw)
        sims[tag] = pd.DataFrame(C.read_sim(w, cats, area, full, engine="bmi-driver"), index=full, columns=cats)
        ui.progress(f"evaluate: {tag} model run done")

    rows = []
    for tag, sim in sims.items():
        for win, (a, b) in windows.items():
            for c in cats:
                rows.append({"variant": tag, "window": win, "cat_id": c, "kge": kge(sim.loc[a:b, c], obs.loc[a:b, c]),
                             "nmae": nmae(sim.loc[a:b, c], obs.loc[a:b, c]),
                             "kge_nwm": kge(sim.loc[a:b, c], raw.loc[a:b, c]),
                             "volume_ratio": float(sim.loc[a:b, c].mean() / raw.loc[a:b, c].mean())})
    per = pd.DataFrame(rows)
    per.to_csv(run.dir / "eval_per_catchment.csv", index=False)
    ok = list(qa_ok[qa_ok].index)
    def med(v, win, col="kge"):
        sel = per[(per.variant == v) & (per.window == win) & per.cat_id.isin(ok)]
        return float(sel[col].median())

    # kernel scores (ET ratio; agreement check with the C model)
    cfg = run.dir / "stage2.toml"
    ks = {win: score(run, cfg, run.dir / "best_params.csv", a, b, run.dir / f"eval_kernel_{win}.csv").set_index("cat_id")
          for win, (a, b) in windows.items()}
    c_valid = per.query("variant == 'calibrated' and window == 'valid'").set_index("cat_id").kge
    agree = float(np.nanmedian(np.abs(ks["valid"]["kge"].reindex(cats) - c_valid.reindex(cats))))
    et_ratio = float(ks["valid"]["et_ratio_cfe"].reindex(ok).median())

    # basin totals (unrouted) vs NWM and USGS
    basin = {"nwm": obs.sum(1)} | {k: v.sum(1) for k, v in sims.items()}
    def med_nwm(v, win):
        sel = per[(per.variant == v) & (per.window == win) & per.cat_id.isin(ok)]
        return float(sel.kge_nwm.median())
    out = {"catchment_nmae_median": {f"{win}_{v}": round(med(v, win, "nmae"), 3) for v in sims for win in windows},
           "catchment_kge_median": {f"{win}_{v}": round(med(v, win), 3) for v in sims for win in windows},
           "catchment_kge_vs_plain_nwm_median": {f"{win}_{v}": round(med_nwm(v, win), 3) for v in sims for win in windows},
           "catchments_scored": len(ok), "catchments_excluded": len(cats) - len(ok),
           "et_ratio_valid_median": round(et_ratio, 3), "kernel_vs_model_kge_diff_median": round(agree, 5)}
    for win, (a, b) in windows.items():
        d = {k: v.loc[a:b].resample("D").mean() for k, v in basin.items()}
        out[f"basin_daily_kge_vs_nwm_{win}"] = {k: round(kge(d[k], d["nwm"]), 3) for k in sims}
        out[f"basin_daily_nmae_vs_nwm_{win}"] = {k: round(nmae(d[k], d["nwm"]), 3) for k in sims}
    usgs_f = run.ws.usgs_daily(run.gid)
    if usgs_f.exists():
        u = pd.read_csv(usgs_f, index_col=0, parse_dates=True)["q_cms"]
        for win, (a, b) in windows.items():
            uw = u.loc[a:b]
            d = {k: v.loc[a:b].resample("D").mean().reindex(uw.index) for k, v in basin.items()}
            out[f"usgs_daily_kge_{win}"] = {k: round(kge(d[k], uw), 3) for k in basin}
            mo = {k: v.resample("MS").mean() for k, v in d.items()}
            out[f"usgs_monthly_kge_{win}"] = {k: round(kge(mo[k], uw.resample("MS").mean()), 3) for k in basin}
            out[f"usgs_volume_ratio_{win}"] = {k: round(float(d[k][uw.notna()].mean() / uw.mean()), 3) for k in basin}
            out[f"usgs_coverage_{win}"] = round(float(uw.notna().sum() / len(pd.date_range(a, b, freq="D"))), 3)
    try:
        chk = physical_checks(run.dir)
    except Exception as e:  # a diagnostic must not fail the run
        chk = None
        ui.warn(f"physical checks skipped: {e}")
    if chk:
        out["param_checks"] = chk
    (run.dir / "eval.json").write_text(json.dumps(out, indent=1))
    if agree > 0.01:
        ui.warn(f"kernel and model disagree on held-out KGE by {agree:.3f} (median): check the bundle")
    cm, nm = out["catchment_kge_median"], out["catchment_nmae_median"]
    s = (f"held-out catchment nMAE vs NWM {nm['valid_baseline']:.2f} -> {nm['valid_calibrated']:.2f}, "
         f"KGE {cm['valid_baseline']:.2f} -> {cm['valid_calibrated']:.2f} "
         f"(calibration years KGE {cm['calib_baseline']:.2f} -> {cm['calib_calibrated']:.2f}); ET/NWM {et_ratio:.2f}")
    if "usgs_daily_kge_valid" in out:
        uv = out["usgs_daily_kge_valid"]
        s += f"; outlet vs USGS daily {uv['calibrated']:.2f} (NWM {uv['nwm']:.2f})"
    return "done", s, {"eval": out}
