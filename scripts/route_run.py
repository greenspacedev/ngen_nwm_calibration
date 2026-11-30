"""Route a scored run's catchment flow through t-route and save the outlet hydrograph (run 6,
basin-scale acceptance test). Works on any run folder eval_run3.py can score (config.toml +
best_params.csv, run3_/run4_/run5_ naming); lumped variants give members their group's set.

    python scripts/route_run.py --bundles runs/run5/bundles --work runs/run6/work <run> [...]

Per run: rerun the distributed C CFE (bmi-driver image, or native engine) over the basin's full
period, write each nexus's summed catchment inflow, run t-route (awiciroh/ngiab, the basin's
troute.yaml, same as scripts/route_nwm_inflow.py) and write <run>/outlet_routed.csv (hourly m3/s,
t-route's 1 h label offset removed as in evaluate.py).
"""
import argparse
import os
import shutil
import sqlite3
import subprocess
import sys
import tomllib
from pathlib import Path

import numpy as np
import pandas as pd
import xarray as xr

sys.path.insert(0, str(Path(__file__).resolve().parent))
import calibrate as C  # noqa: E402


def outlet_of(gage: str) -> str:
    import json
    return json.loads((C.ROOT / "results" / "basins" / f"{gage}.json").read_text())["outlet"]


def route(run: Path, bundles: Path, work_root: Path, procs: int):
    cfg = tomllib.loads((run / "config.toml").read_text())
    rc = cfg["run"]
    variant = run.name.split("_")[1]
    basin = C.ROOT / rc["basin"]
    gage = Path(rc["basin"]).name.split("-")[1].split("_")[0]
    template, area = C.load_template(basin)
    cats = list(area.index)
    space = C.ParamSpace(cfg["params"])
    cols = space.columns()
    bp = pd.read_csv(run / "best_params.csv").set_index("cat_id")
    groups = pd.read_csv(bundles / f"clusters_{gage}.csv").set_index("cat_id")["group"]
    src = (groups.reindex(cats).to_numpy() if variant == "clusters"
           else np.array([bp.index[0]] * len(cats)) if variant == "basin" else np.array(cats))
    values = bp.loc[src, cols].to_numpy(float)
    fixed = C.load_fixed(C.ROOT / rc["fixed_params"], cats, cols) if "fixed_params" in rc else None

    work = work_root / Path(rc["basin"]).name
    if not work.exists():
        shutil.copytree(basin, work, ignore=shutil.ignore_patterns("raw_gridded_data.nc", "outputs"))
        if C.NATIVE_ENGINE:
            C.localize_work(work)
    C.write_realization(template, cats, values, space, work / "config" / "realization.json",
                        output_variables=("Q_OUT",), fixed=fixed)
    C.run_bmi_driver(work, rc.get("engine_image", C.BMI_DRIVER_IMAGE), procs, run / "route_run.log")

    real = __import__("json").loads((basin / "config" / "realization.json").read_text())
    t0, t1 = pd.Timestamp(real["time"]["start_time"]), pd.Timestamp(real["time"]["end_time"])
    idx = pd.date_range(t0, t1, freq="h")
    q = pd.DataFrame(C.read_sim(work, cats, area, idx, engine="bmi-driver"), index=idx, columns=cats).fillna(0.0)

    gpkg = next((work / "config").glob("*_subset.gpkg"))
    con = sqlite3.connect(gpkg)
    to_nex = dict(con.execute("SELECT divide_id, toid FROM divides").fetchall())
    nexus_ids = [r[0] for r in con.execute("SELECT id FROM nexus").fetchall()]
    con.close()
    nex = q.T.groupby(pd.Series(to_nex).loc[cats].values).sum().T
    ng = work / "outputs" / "ngen"
    tr = work / "outputs" / "troute"
    for d in (ng, tr):
        if d.exists():
            shutil.rmtree(d)
        d.mkdir(parents=True)
    stamps = idx.strftime("%Y-%m-%d %H:%M:%S")
    for n in nexus_ids:
        v = nex[n].to_numpy() if n in nex else np.zeros(len(idx))
        pd.DataFrame({"i": np.arange(len(idx)), "t": stamps, "q": v}).to_csv(
            ng / f"{n}_output.csv", header=False, index=False, float_format="%.6f")
    cmd = ["docker", "run", "--rm", "--user", f"{os.getuid()}:{os.getgid()}", "-v", f"{work}:/ngen/ngen/data",
           "--entrypoint", "bash", "awiciroh/ngiab", "-c",
           "cd /ngen/ngen/data && python -m nwm_routing -V4 -f config/troute.yaml"]
    with open(run / "troute.log", "w") as lf:
        if subprocess.run(cmd, stdout=lf, stderr=subprocess.STDOUT).returncode != 0:
            raise SystemExit(f"{run.name}: t-route failed, see {run / 'troute.log'}")
    ds = xr.open_dataset(next(tr.glob("*.nc")))
    out = ds["flow"].sel(feature_id=int(outlet_of(gage).split("-")[1])).to_series()
    out.index = pd.to_datetime(ds.time.values) - pd.Timedelta(hours=1)
    ds.close()
    out.rename("q_cms").to_frame().to_csv(run / "outlet_routed.csv")
    print(f"{run.name}: routed, outlet mean {out.mean():.3f} m3/s", flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("runs", nargs="+", type=Path)
    ap.add_argument("--bundles", type=Path, required=True)
    ap.add_argument("--work", type=Path, required=True)
    ap.add_argument("--procs", type=int, default=12)
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    for r in a.runs:
        if (r / "outlet_routed.csv").exists() and not a.force:
            continue
        route(r.resolve(), a.bundles.resolve(), a.work.resolve(), a.procs)


if __name__ == "__main__":
    main()
