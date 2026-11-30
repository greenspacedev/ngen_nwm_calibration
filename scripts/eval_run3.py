"""Score run 3 (Rust cfe-calib runs of scripts/make_variant_bundles.py variants) with the real,
distributed C CFE: rerun each run's best parameters per catchment over the basin's full period
(native engine when CAL_NATIVE_ENGINE is set, else the bmi-driver image), then score every
variant the same way at three scales:

    catchment   per catchment vs the unscaled NWM target (and, for budget, vs its scaled target)
    cluster     member sums per upstream cluster (bundles/clusters_<gage>.csv) vs summed NWM
    basin       basin-total inflow (unrouted) vs NWM and the USGS outlet gauge, daily and monthly

Lumped runs (clusters, basin) have one parameter set per pseudo-catchment "grp-..."; every member
catchment gets its cluster's set, so these scores measure grouped calibration, not the lumped model.

    python scripts/eval_run3.py --bundles ~/cal/cfe-rust/bundles --work ~/cal/cfe-rust/eval_work \
        ~/cal/cfe-rust/runs/run3_<variant>_s<seed>_<gage> [...]

Each run folder needs config.toml and best_params.csv (cfe-calib writes both). Writes
<run>/eval_run3.csv, eval_run3_group.csv, eval_run3_basin.csv. Windows: WY2018-19 and WY2020-21;
calibration = the config's window, validation = the other one.
"""
import argparse
import json
import shutil
import sys
import tomllib
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import calibrate as C  # noqa: E402

WINDOWS = [("2017-10-01 00:00", "2019-09-30 23:00"), ("2019-10-01 00:00", "2021-09-30 23:00")]


def kge(sim, obs):
    return C.kge_matrix(sim, obs)


def evaluate(run: Path, bundles: Path, work_root: Path, procs: int, windows=WINDOWS):
    cfg = tomllib.loads((run / "config.toml").read_text())
    rc = cfg["run"]
    prefix, variant = run.name.split("_")[:2]
    basin, nwm = C.ROOT / rc["basin"], C.ROOT / rc["nwm_dir"]
    gage = Path(rc["basin"]).name.split("-")[1].split("_")[0]
    template, area = C.load_template(basin)
    cats = list(area.index)

    space = C.ParamSpace(cfg["params"])
    cols = space.columns()
    bp = pd.read_csv(run / "best_params.csv").set_index("cat_id")
    groups = pd.read_csv(bundles / f"clusters_{gage}.csv").set_index("cat_id")["group"]
    if variant == "clusters":
        src = groups.reindex(cats).to_numpy()
    elif variant == "basin":
        src = np.array([bp.index[0]] * len(cats))
    else:
        src = np.array(cats)
    values = bp.loc[src, cols].to_numpy(float)
    fixed = C.load_fixed(C.ROOT / rc["fixed_params"], cats, cols) if "fixed_params" in rc else None

    work = work_root / Path(rc["basin"]).name
    if not work.exists():
        shutil.copytree(basin, work, ignore=shutil.ignore_patterns("raw_gridded_data.nc", "outputs"))
        if C.NATIVE_ENGINE:
            C.localize_work(work)
    C.write_realization(template, cats, values, space, work / "config" / "realization.json",
                        output_variables=("Q_OUT", "ACTUAL_ET"), fixed=fixed)
    t = C.run_bmi_driver(work, rc.get("engine_image", C.BMI_DRIVER_IMAGE), procs, run / "eval_run3.log")

    cal = (pd.Timestamp(rc["score_start"]), pd.Timestamp(rc["score_end"]))
    land = C.load_land(nwm, cats)
    k = np.ones(len(cats))
    if variant == "budget":
        f = json.loads((bundles / f"{prefix}_budget_{gage}" / "meta.json").read_text())["budget_factors"]
        k = np.array([f[c] for c in cats])
    usgs_csv = C.ROOT / "data" / "usgs" / f"usgs_{gage}_hourly_cms.csv"
    usgs = pd.read_csv(usgs_csv, index_col=0, parse_dates=True).iloc[:, 0] if usgs_csv.exists() else None
    gsum = pd.get_dummies(groups.reindex(cats)).astype(float)  # cats x groups
    rows, grows, brows = [], [], []
    if cal[0] not in [pd.Timestamp(w[0]) for w in windows]:
        raise SystemExit(f"{run.name}: config window {cal} is not one of {windows}")
    for a, b in windows:
        a, b = pd.Timestamp(a), pd.Timestamp(b)
        name = "calibration" if a == cal[0] else "validation"
        idx = pd.date_range(a, b, freq="h")
        sim = C.read_sim(work, cats, area, idx, engine="bmi-driver")
        obs = C.load_target(nwm, cats, idx)
        et_sim = C.read_var(work, cats, "ACTUAL_ET", idx[1:], "bmi-driver").sum(0) * 1000.0
        et_obs = land["ET_3h"].sel(time=slice(idx[0] + pd.Timedelta("1s"), idx[-1])).sum("time").values
        df = pd.DataFrame({"cat_id": cats, "group": groups.reindex(cats).to_numpy(), "window": name,
                           "start": a, "end": b, "flow_kge": kge(sim, obs),
                           "logkge": C.flow_score(sim, obs, idx, "logkge"),
                           "vol_ratio": sim.sum(0) / obs.sum(0), "et_ratio": et_sim / et_obs})
        if variant == "budget":
            df["flow_kge_own"] = kge(sim, obs * k)
        rows.append(df)
        gs, go = sim @ gsum.to_numpy(), obs @ gsum.to_numpy()
        gd = lambda x: pd.DataFrame(x, index=idx).resample("D").mean().to_numpy()  # noqa: E731
        grows.append(pd.DataFrame({"group": gsum.columns, "window": name, "n_cat": gsum.sum(axis=0).astype(int).to_numpy(),
                                   "flow_kge": kge(gs, go), "flow_kge_daily": kge(gd(gs), gd(go)),
                                   "vol_ratio": gs.sum(0) / go.sum(0)}))
        tot = pd.DataFrame({"sim": sim.sum(1), "nwm": obs.sum(1)}, index=idx)
        if usgs is not None:
            tot["usgs"] = usgs.reindex(idx).to_numpy()
        for step, rule in (("hourly", None), ("daily", "D"), ("monthly", "MS")):
            agg = tot if rule is None else tot.resample(rule).mean()
            for x, y in (("sim", "nwm"), ("sim", "usgs"), ("nwm", "usgs")):
                if y not in agg:
                    continue
                p = agg[[x, y]].dropna()
                brows.append({"window": name, "step": step, "pair": f"{x}_vs_{y}", "n": len(p),
                              "kge": float(kge(p[[x]].to_numpy(), p[[y]].to_numpy())[0]),
                              "vol_ratio": float(p[x].sum() / p[y].sum())})
    out = pd.concat(rows, ignore_index=True)
    out.to_csv(run / "eval_run3.csv", index=False)
    pd.concat(grows, ignore_index=True).to_csv(run / "eval_run3_group.csv", index=False)
    pd.DataFrame(brows).to_csv(run / "eval_run3_basin.csv", index=False)
    v = out[out.window == "validation"]
    print(f"{run.name}: model {t:.1f}s; held-out catchment flow KGE median {v.flow_kge.median():.3f}", flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("runs", nargs="+", type=Path)
    ap.add_argument("--bundles", type=Path, required=True)
    ap.add_argument("--work", type=Path, required=True)
    ap.add_argument("--procs", type=int, default=16)
    ap.add_argument("--force", action="store_true", help="re-score runs that already have eval_run3.csv")
    ap.add_argument("--windows", default=None, help='"start,end;start,end" (default WY2018-19;WY2020-21)')
    a = ap.parse_args()
    win = [tuple(w.split(",")) for w in a.windows.split(";")] if a.windows else WINDOWS
    for r in sorted(a.runs, key=lambda p: p.name.split("_")[-1]):
        if (r / "eval_run3.csv").exists() and not a.force:
            continue
        evaluate(r.resolve(), a.bundles.resolve(), a.work.resolve(), a.procs, win)


if __name__ == "__main__":
    main()
