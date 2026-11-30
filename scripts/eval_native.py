"""Score a finished calibrate.py run (engine = "bmi-driver") on the calibration and held-out windows,
without Docker or ngen: reruns best_realization.json over the basin's full period with the engine
calibrate.py uses (native when CAL_NATIVE_ENGINE is set, else the bmi-driver image).

    CAL_NATIVE_ENGINE=$HOME/cal/engine python scripts/eval_native.py runs/<run> [runs/<run> ...]

Writes runs/<run>/eval_native.csv: one row per catchment and window (calibration = the run's
score window, validation = from the day after score_end to the end of the basin's period), with
every flow metric (hourly KGE, logkge, monthly_kge, fdc_kge, volume ratio) vs the unscaled NWM
target, ET ratio vs NWM (CFE ACTUAL_ET), the run's own objective (its flow_metric and target
scaling), and the target QA flags from data/nwm/<basin>/target_check.csv.
Also runs/<run>/eval_native_basin.csv: basin-total catchment inflow (unrouted) vs NWM and vs the
USGS outlet gauge (data/usgs/usgs_<gage>_hourly_cms.csv), daily and monthly KGE and volume ratio.
The work folder's realization.json and outputs are overwritten; the calibration history is untouched.
"""
import json
import sys
import tomllib
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import calibrate as C  # noqa: E402


def evaluate(run_dir: Path):
    rc = tomllib.loads((run_dir / "config.toml").read_text())["run"]
    if rc.get("engine") != "bmi-driver" or rc.get("et_scope", "cfe") != "cfe" or rc.get("target", "flow") != "flow":
        sys.exit(f"{run_dir}: eval_native handles flow target, bmi-driver, et_scope cfe only")
    basin, nwm = C.ROOT / rc["basin"], C.ROOT / rc["nwm_dir"]
    template, area = C.load_template(basin)
    real = json.loads((run_dir / "best_realization.json").read_text())
    real["time"] = template["time"]  # calibrate.py stops at score_end; run the whole period
    cats = list(real["catchments"])
    work = run_dir / "ngiab"
    (work / "config" / "realization.json").write_text(json.dumps(real, indent=1))
    t = C.run_bmi_driver(work, rc.get("engine_image", C.BMI_DRIVER_IMAGE), rc["procs"], run_dir / "eval_native.log")

    end = pd.Timestamp(template["time"]["end_time"])
    if end == end.normalize():  # e.g. 2021-10-01 00:00: stop at 23:00 so no 1-hour month/day at the end
        end -= pd.Timedelta("1h")
    windows = {"calibration": (pd.Timestamp(rc["score_start"]), pd.Timestamp(rc["score_end"])),
               "validation": (pd.Timestamp(rc["score_end"]).normalize() + pd.Timedelta("1D"), end)}
    land = C.load_land(nwm, cats)
    qa = pd.read_csv(nwm / "target_check.csv", index_col=0).reindex(cats)  # index: divide_id
    metric = rc.get("flow_metric", "kge")
    # the run's own target scaling (calibrate.py's target_scale_usgs), fixed from the calibration window
    a0, b0 = windows["calibration"]
    idx0 = pd.date_range(a0, b0, freq="h")
    factor = (C.usgs_volume_factor(C.ROOT / rc["target_scale_usgs"], C.load_target(nwm, cats, idx0), idx0)
              if "target_scale_usgs" in rc else 1.0)
    gage = Path(rc["basin"]).name.split("-")[1].split("_")[0]
    usgs_csv = C.ROOT / "data" / "usgs" / f"usgs_{gage}_hourly_cms.csv"
    usgs = pd.read_csv(usgs_csv, index_col=0, parse_dates=True).iloc[:, 0] if usgs_csv.exists() else None
    rows, basin_rows = [], []
    for name, (a, b) in windows.items():
        idx = pd.date_range(a, b, freq="h")
        sim = C.read_sim(work, cats, area, idx, engine="bmi-driver")
        obs = C.load_target(nwm, cats, idx)
        et_sim = C.read_var(work, cats, "ACTUAL_ET", idx[1:], "bmi-driver").sum(0) * 1000.0
        et_obs = land["ET_3h"].sel(time=slice(idx[0] + pd.Timedelta("1s"), idx[-1])).sum("time").values
        ratio = et_sim / et_obs
        # objective exactly as calibrate.py scores it (metric, scaled target, ET term)
        obj = C.flow_score(sim, obs * factor, idx, metric)
        if rc.get("objective", "kge") == "kge_et":
            obj = C.kge_et(obj, ratio, float(rc.get("et_weight", 1.0)), float(rc.get("et_tolerance", 0.0)))
        df = pd.DataFrame({"cat_id": cats, "window": name, "start": a, "end": b,
                           # every metric vs the unscaled NWM target, so runs compare like for like
                           "flow_kge": C.kge_matrix(sim, obs),
                           **{m: C.flow_score(sim, obs, idx, m) for m in C.FLOW_METRICS if m != "kge"},
                           "vol_ratio": sim.sum(0) / obs.sum(0),
                           "et_ratio": ratio, "objective": obj})
        for col in ("flag", "flag_budget"):
            if col in qa:
                df[col] = qa[col].to_numpy()
        rows.append(df)
        # basin totals (catchment inflow summed, unrouted) vs NWM and the USGS outlet gauge: daily and
        # monthly means hide the few hours of routing lag
        tot = pd.DataFrame({"sim": sim.sum(1), "nwm": obs.sum(1)}, index=idx)
        if usgs is not None:
            tot["usgs"] = usgs.reindex(idx).to_numpy()
        for step, rule in (("daily", "D"), ("monthly", "MS")):
            agg = tot.resample(rule).mean()
            for x, y in (("sim", "nwm"), ("sim", "usgs"), ("nwm", "usgs")):
                if y not in agg:
                    continue
                p = agg[[x, y]].dropna()
                basin_rows.append({"window": name, "step": step, "pair": f"{x}_vs_{y}", "n": len(p),
                                   "kge": float(C.kge_matrix(p[[x]].to_numpy(), p[[y]].to_numpy())[0]),
                                   "vol_ratio": float(p[x].sum() / p[y].sum())})
    out = pd.concat(rows, ignore_index=True)
    out.to_csv(run_dir / "eval_native.csv", index=False)
    pd.DataFrame(basin_rows).to_csv(run_dir / "eval_native_basin.csv", index=False)
    v = out[out.window == "validation"]
    print(f"{run_dir.name}: model {t:.1f}s; validation flow KGE median {v.flow_kge.median():.3f}, "
          f"ET ratio median {v.et_ratio.median():.2f}", flush=True)


if __name__ == "__main__":
    for d in sys.argv[1:]:
        evaluate(Path(d).resolve())
