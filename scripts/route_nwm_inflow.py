"""Routing check: route NWM's own per-catchment inflow through t-route on the NextGen hydrofabric.

If t-route can't reproduce NWM's outlet streamflow even from NWM's exact inflows, any remaining
outlet mismatch after calibration comes from routing (channel network and parameters), not from
the catchment models.

Usage (from the repo root):
    uv run --no-project --with "pandas,numpy,xarray,netcdf4" python scripts/route_nwm_inflow.py \
        <gage> <outlet wb id> [--valid-start 2019-10-01]
Writes runs/route_nwm_<gage>/ and prints KGE of routed-NWM-inflow vs NWM streamflow at the outlet.
"""

import argparse
import os
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import xarray as xr

sys.path.insert(0, str(Path(__file__).resolve().parent))
from calibrate import ROOT, load_target  # noqa: E402
from evaluate import kge_parts  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("gage")
    ap.add_argument("outlet")
    ap.add_argument("--valid-start", default="2019-10-01")
    args = ap.parse_args()
    basin = ROOT / "basins" / f"gage-{args.gage}_5yr"
    nwm_dir = ROOT / "data" / "nwm" / f"gage-{args.gage}"
    work = ROOT / "runs" / f"route_nwm_{args.gage}"
    if work.exists():
        shutil.rmtree(work)
    shutil.copytree(basin, work, ignore=shutil.ignore_patterns("raw_gridded_data.nc", "outputs"))
    (work / "outputs" / "ngen").mkdir(parents=True)
    (work / "outputs" / "troute").mkdir(parents=True)

    gpkg = next((work / "config").glob("*_subset.gpkg"))
    con = sqlite3.connect(gpkg)
    to_nex = dict(con.execute("SELECT divide_id, toid FROM divides").fetchall())
    nexus_ids = [r[0] for r in con.execute("SELECT id FROM nexus").fetchall()]
    con.close()
    cats = sorted(to_nex)
    idx = pd.date_range("2016-10-01", "2021-10-01", freq="h")
    q = pd.DataFrame(load_target(nwm_dir, cats, idx), index=idx, columns=cats).fillna(0.0)
    nex = q.T.groupby(pd.Series(to_nex).loc[cats].values).sum().T
    stamps = idx.strftime("%Y-%m-%d %H:%M:%S")
    for n in nexus_ids:
        v = nex[n].to_numpy() if n in nex else np.zeros(len(idx))
        pd.DataFrame({"i": np.arange(len(idx)), "t": stamps, "q": v}).to_csv(
            work / "outputs" / "ngen" / f"{n}_output.csv", header=False, index=False, sep=",", float_format="%.6f")

    cmd = ["docker", "run", "--rm", "--user", f"{os.getuid()}:{os.getgid()}", "-v", f"{work}:/ngen/ngen/data",
           "--entrypoint", "bash", "awiciroh/ngiab", "-c",
           "cd /ngen/ngen/data && python -m nwm_routing -V4 -f config/troute.yaml"]
    with open(work / "troute.log", "w") as lf:
        rc = subprocess.run(cmd, stdout=lf, stderr=subprocess.STDOUT).returncode
    if rc != 0:
        sys.exit(f"t-route failed ({rc}); see {work / 'troute.log'}")

    ds = xr.open_dataset(next((work / "outputs" / "troute").glob("*.nc")))
    routed = ds["flow"].sel(feature_id=int(args.outlet.split("-")[1])).to_series()
    routed.index = pd.to_datetime(ds.time.values) - pd.Timedelta(hours=1)  # same shift as evaluate.py
    xw = pd.read_csv(nwm_dir / "crosswalk.csv")
    fid = int(xw[(xw.wb_id == args.outlet) & xw.is_wb_outlet].nwm_feature_id.iloc[0])
    nwm_ds = xr.open_dataset(next(nwm_dir.glob("nwm_chrtout_*.nc")))
    nwm_ds = nwm_ds.isel(feature_id=np.sort(np.unique(nwm_ds.feature_id.values, return_index=True)[1]))
    nwm_q = nwm_ds["streamflow"].sel(feature_id=fid).to_series()
    print(f"gage {args.gage}: NWM inflow routed by t-route vs NWM streamflow at {args.outlet}")
    for per, (a, b) in {"calibration": ("2017-10-01", "2019-09-30 23:00"),
                        "validation": (args.valid_start, "2021-09-30 23:00")}.items():
        o = nwm_q.loc[a:b]
        d = kge_parts(routed.reindex(o.index).to_numpy(), o.to_numpy())
        print(f"  {per}: KGE {d['KGE']:.3f}  NSE {d['NSE']:.3f}  r {d['r']:.3f}  alpha {d['alpha']:.3f}  beta {d['beta']:.3f}")
        best = max(range(-6, 7), key=lambda L: routed.reindex(o.index).shift(L).diff().corr(o.diff()))
        print(f"             best lag on hourly changes: {best:+d} h")


if __name__ == "__main__":
    main()
