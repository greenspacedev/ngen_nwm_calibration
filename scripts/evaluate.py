"""Evaluate a calibration run against NWM: uncalibrated baseline vs calibrated parameters.

Runs the full model (all catchments in one ngen-serial process, then t-route) once with each
parameter set, then scores:
  1. per-catchment inflow vs NWM (qSfcLatRunoff + qBucket), calibration and validation periods
  2. basin-total inflow and water balance (runoff depth)
  3. outlet streamflow vs NWM streamflow and USGS, with t-route's 1 h label offset corrected
  4. monthly mean outlet flow

Usage (from the repo root):
    uv run --no-project --with "pandas,numpy,xarray,netcdf4" python scripts/evaluate.py \
        runs/<calibration_run> --valid-start 2019-10-01 --valid-end "2021-09-30 23:00" \
        --usgs data/usgs/usgs_10154200_hourly_cms.csv --outlet wb-2863631 [--skip-run]

Writes runs/<calibration_run>/eval/: baseline/ and calibrated/ model runs,
per_catchment.csv, summary.txt.
"""

import argparse
import shutil
import subprocess
import sys
import time
import tomllib
from pathlib import Path

import numpy as np
import pandas as pd
import xarray as xr

sys.path.insert(0, str(Path(__file__).resolve().parent))
from calibrate import (ROOT, ParamSpace, initial_values, load_fixed, load_target, load_template,  # noqa: E402
                       read_sim, write_realization)


def kge_parts(sim, obs):
    ok = np.isfinite(sim) & np.isfinite(obs)
    s, o = np.asarray(sim)[ok], np.asarray(obs)[ok]
    r = np.corrcoef(s, o)[0, 1]
    alpha, beta = s.std() / o.std(), s.mean() / o.mean()
    kge = 1 - np.sqrt((r - 1) ** 2 + (alpha - 1) ** 2 + (beta - 1) ** 2)
    nse = 1 - ((s - o) ** 2).sum() / ((o - o.mean()) ** 2).sum()
    return dict(KGE=kge, NSE=nse, PBIAS=100 * (s.sum() - o.sum()) / o.sum(), r=r, alpha=alpha, beta=beta)


def run_full(work: Path, image: str, log: Path) -> float:
    gpkg = next((work / "config").glob("*_subset.gpkg")).relative_to(work)
    t0 = time.time()
    cmd = ["docker", "run", "--rm", "--user", f"{__import__('os').getuid()}:{__import__('os').getgid()}",
           "-v", f"{work}:/ngen/ngen/data", "--entrypoint", "bash", image, "-c",
           f"cd /ngen/ngen/data && /dmod/bin/ngen-serial {gpkg} all {gpkg} all config/realization.json"]
    with open(log, "w") as lf:
        rc = subprocess.run(cmd, stdout=lf, stderr=subprocess.STDOUT).returncode
    if rc != 0 or not list((work / "outputs" / "troute").glob("*.nc")):
        raise RuntimeError(f"full run failed (exit {rc}); see {log}")
    return time.time() - t0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run_dir")
    ap.add_argument("--valid-start", required=True)
    ap.add_argument("--valid-end", required=True)
    ap.add_argument("--usgs")
    ap.add_argument("--outlet", required=True, help="flowpath id at the outlet, e.g. wb-2863631")
    ap.add_argument("--skip-run", action="store_true", help="reuse eval/*/outputs from a previous run")
    args = ap.parse_args()

    run_dir = Path(args.run_dir).resolve()
    cfg = tomllib.loads((run_dir / "config.toml").read_text())
    rc = cfg["run"]
    basin = ROOT / rc["basin"]
    space = ParamSpace(cfg["params"])
    template, area = load_template(basin)
    cats = list(area.index)

    sets = {
        "baseline": initial_values(template, space, basin, cats, rc["image"]),
        "calibrated": pd.read_csv(run_dir / "best_params.csv", index_col="cat_id").loc[cats, space.columns()].to_numpy(),
    }
    # earlier-stage values that the run held fixed (stored in its best_params.csv); baseline stays
    # the fully uncalibrated model
    fixed = {"baseline": None, "calibrated": load_fixed(run_dir / "best_params.csv", cats, space.columns())}
    ev = run_dir / "eval"
    for name, vals in sets.items():
        work = ev / name
        if args.skip_run:
            continue
        if work.exists():
            shutil.rmtree(work)
        shutil.copytree(basin, work, ignore=shutil.ignore_patterns("raw_gridded_data.nc"))
        for sub in ("ngen", "troute"):
            d = work / "outputs" / sub
            d.mkdir(parents=True, exist_ok=True)
            for f in d.iterdir():
                f.unlink()
        write_realization(template, cats, vals, space, work / "config" / "realization.json", routing=True,
                          fixed=fixed[name])
        print(f"{name}: full run {run_full(work, rc['image'], ev / f'{name}.log'):.0f}s", flush=True)

    # ---- data
    full_idx = pd.date_range(rc["score_start"], args.valid_end, freq="h")
    periods = {"calibration": (rc["score_start"], rc["score_end"]), "validation": (args.valid_start, args.valid_end)}
    obs_lat = pd.DataFrame(load_target(ROOT / rc["nwm_dir"], cats, full_idx), index=full_idx, columns=cats)
    lat = {n: pd.DataFrame(read_sim(ev / n / "ngiab" if (ev / n / "ngiab").exists() else ev / n, cats, area, full_idx),
                           index=full_idx, columns=cats) for n in sets}

    nwm = xr.open_dataset(next((ROOT / rc["nwm_dir"]).glob("nwm_chrtout_*.nc")))
    # files fetched before reach ids were de-duplicated can list a reach twice
    nwm = nwm.isel(feature_id=np.sort(np.unique(nwm.feature_id.values, return_index=True)[1]))
    xw = pd.read_csv(ROOT / rc["nwm_dir"] / "crosswalk.csv")
    out_fid = int(xw[(xw.wb_id == args.outlet) & xw.is_wb_outlet].nwm_feature_id.iloc[0])
    nwm_q = nwm["streamflow"].sel(feature_id=out_fid).to_series()
    usgs = pd.read_csv(args.usgs, index_col=0, parse_dates=True)["q_cms"] if args.usgs else None
    route = {}
    for n in sets:
        ds = xr.open_dataset(next((ev / n / "outputs" / "troute").glob("*.nc")))
        s = ds["flow"].sel(feature_id=int(args.outlet.split("-")[1])).to_series()
        s.index = pd.to_datetime(ds.time.values) - pd.Timedelta(hours=1)  # t-route labels end of step: 1 h late vs NWM
        route[n] = s

    lines = []
    say = lambda s="": (print(s), lines.append(s))

    # ---- 1. per catchment
    rows = []
    for per, (a, b) in periods.items():
        for n in sets:
            for c in cats:
                d = kge_parts(lat[n].loc[a:b, c].to_numpy(), obs_lat.loc[a:b, c].to_numpy())
                rows.append(dict(period=per, params=n, cat_id=c, **d))
    pc = pd.DataFrame(rows)
    pc.to_csv(ev / "per_catchment.csv", index=False)
    say("== 1. Per-catchment inflow vs NWM (qSfcLatRunoff + qBucket), median over 53 catchments")
    t = pc.groupby(["period", "params"])[["KGE", "NSE", "PBIAS", "r", "alpha", "beta"]].median()
    say(t.round(3).to_string())
    tc_path = ROOT / rc["nwm_dir"] / "target_check.csv"
    flagged = set(pd.read_csv(tc_path, index_col=0).query("flag").index) if tc_path.exists() else set()
    for per in periods:
        w = pc[pc.period == per].pivot(index="cat_id", columns="params", values="KGE")
        say(f"  {per}: KGE improved in {(w.calibrated > w.baseline).sum()}/{len(w)} catchments; "
            f"KGE quartiles baseline {w.baseline.quantile([.25, .5, .75]).round(2).tolist()} -> "
            f"calibrated {w.calibrated.quantile([.25, .5, .75]).round(2).tolist()}")
    if flagged:
        say(f"  excluding {len(flagged)} catchment(s) with implausible NWM targets ({', '.join(sorted(flagged))}):")
        keep = pc[~pc.cat_id.isin(flagged)]
        say(keep.groupby(["period", "params"])[["KGE", "NSE", "PBIAS"]].median().round(3).to_string())
        for per in periods:
            w = keep[keep.period == per].pivot(index="cat_id", columns="params", values="KGE")
            say(f"  {per}: min KGE baseline {w.baseline.min():.2f} -> calibrated {w.calibrated.min():.2f}; "
                f"catchments with KGE > 0.7: {(w.baseline > 0.7).sum()} -> {(w.calibrated > 0.7).sum()} of {len(w)}")

    # ---- 2. basin total + water balance
    say("\n== 2. Basin-total inflow vs NWM")
    km2 = area.sum()
    for per, (a, b) in periods.items():
        o = obs_lat.loc[a:b].sum(axis=1)
        parts = []
        for n in sets:
            s = lat[n].loc[a:b].sum(axis=1)
            d = kge_parts(s.to_numpy(), o.to_numpy())
            parts.append(f"{n} KGE {d['KGE']:.3f} PBIAS {d['PBIAS']:+.1f}% runoff {s.mean() * 3.15576e7 / (km2 * 1e3):.0f} mm/yr")
        say(f"  {per}: NWM runoff {o.mean() * 3.15576e7 / (km2 * 1e3):.0f} mm/yr | " + " | ".join(parts))

    # ---- 3. outlet streamflow
    say(f"\n== 3. Outlet streamflow ({args.outlet} = NWM {out_fid}), t-route shifted -1 h")
    rows = []
    for per, (a, b) in periods.items():
        o = nwm_q.loc[a:b]
        for n in sets:
            s = route[n].reindex(o.index)
            rows.append(dict(period=per, compare=f"{n} vs NWM", **kge_parts(s.to_numpy(), o.to_numpy())))
            if usgs is not None:
                u = usgs.loc[a:b]
                rows.append(dict(period=per, compare=f"{n} vs USGS", **kge_parts(route[n].reindex(u.index).to_numpy(), u.to_numpy())))
        if usgs is not None:
            u = usgs.loc[a:b]
            rows.append(dict(period=per, compare="NWM vs USGS", **kge_parts(nwm_q.reindex(u.index).to_numpy(), u.to_numpy())))
    say(pd.DataFrame(rows).set_index(["period", "compare"])[["KGE", "NSE", "PBIAS", "r", "alpha", "beta"]].round(3).to_string())

    # ---- 4. monthly means at the outlet, validation period
    a, b = periods["validation"]
    mo = lambda s: s.loc[a:b].groupby(s.loc[a:b].index.month).mean()
    tab = pd.DataFrame({"baseline": mo(route["baseline"]), "calibrated": mo(route["calibrated"]), "NWM": mo(nwm_q)})
    if usgs is not None:
        tab["USGS"] = mo(usgs)
    say("\n== 4. Mean outlet flow by calendar month, validation period (m3/s)")
    say(tab.round(2).T.to_string())

    (ev / "summary.txt").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
