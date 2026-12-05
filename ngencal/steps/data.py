"""Basin data steps, shared by every run of a basin and period (cached in the workspace):
prep (ngiab-prep), targets (NWM CHRTOUT + LDASOUT, USGS daily), qa (target checks + class)."""

import json
import shutil
import time

import pandas as pd

from .. import ui
from ..engine import prep_command, python
from ..paths import SCRIPTS
from ..pipeline import Run, sh
from . import classify as cls


def prep(run: Run):
    b = run.basin
    if (b / "config" / "realization.json").exists() and (b / "forcings" / "forcings.nc").exists():
        return "done", f"reused {b.name}", {}
    # ngiab-prep builds in basins/.partial/<name> (same folder name, so its file names are right);
    # the folder moves into place only when complete. Leftovers of an interrupted prep are removed.
    tmp = b.parent / ".partial" / b.name
    for stale in (tmp, b):
        if stale.exists():
            ui.info(f"  prep: removing an incomplete basin folder from an interrupted prep: {stale}")
            shutil.rmtree(stale)
    tmp.parent.mkdir(exist_ok=True)
    if run.prep_from:
        src = run.prep_from.expanduser().resolve()
        if not (src / "config" / "realization.json").exists():
            raise SystemExit(f"--prep-from {src}: not an NGIAB folder (no config/realization.json)")
        shutil.copytree(src, tmp, ignore=shutil.ignore_patterns("raw_gridded_data.nc"))
        tmp.rename(b)
        return "done", f"copied from {src}", {}
    p = run.method["period"]
    cmd = prep_command(run.method["prep"]["ngiab_version"]) + [
        "-i", f"gage-{run.gid}", "-s", "-f", "-r", "--source", run.method["prep"]["source"],
        "--start", p["start"], "--end", p["end"], "-o", str(tmp)]
    # first use on a machine asks where outputs go and whether to download the hydrofabric: yes to both
    sh(cmd, run.dir / "logs" / "prep.log", stdin="y\ny\ny\n", progress_prefix="prep")
    if not (tmp / "forcings" / "forcings.nc").exists() or not (tmp / "config" / "realization.json").exists():
        raise RuntimeError(f"ngiab-prep finished without forcings or realization; see {run.dir / 'logs' / 'prep.log'}")
    raw = tmp / "forcings" / "raw_gridded_data.nc"
    if raw.exists():
        raw.unlink()  # the gridded AORC cut-out (GBs); forcings.nc has what the models read
    tmp.rename(b)
    n = len(list((b / "config" / "cat_config" / "CFE").glob("*.ini")))
    return "done", f"{n} catchments, {run.method['prep']['source']} {p['start'][:4]}-{p['end'][:4]}", {"catchments": n}


def targets(run: Run):
    n, p = run.nwm_fetched, run.method["period"]
    logs = run.dir / "logs"
    did = []
    if not (n / "target_check.csv").exists() or not list(n.glob("nwm_chrtout_*.nc")):
        sh(python() + [SCRIPTS / "fetch_nwm.py", run.basin, p["start"], p["end"], n], logs / "fetch_nwm.log",
           progress_prefix="NWM CHRTOUT")
        did.append("CHRTOUT")
    if not list(n.glob("nwm_ldasout_*.nc")) or not (n / "land_check.csv").exists():  # land_check.csv is written last
        sh(python() + [SCRIPTS / "fetch_nwm_land.py", run.basin, p["start"], p["end"], n,
                       "--threads", str(min(32, max(4, run.threads * 2)))], logs / "fetch_nwm_land.log",
           progress_prefix="NWM LDASOUT")
        did.append("LDASOUT")
    usgs = run.ws.usgs_daily(run.gid)
    if not usgs.exists():
        ok = fetch_usgs_daily(run.gid, p["start"], p["end"], usgs)
        did.append("USGS" if ok else "USGS unavailable")
    info = {}
    orph = n.with_name(f"{n.name}_orph")
    if run.orphans:
        if not (orph / "target_check.csv").exists():
            sh(python() + [SCRIPTS / "orphan_targets.py", n, run.basin, p["start"], p["end"]],
               logs / "orphan_targets.log", progress_prefix="orphan reaches")
            did.append("orphan reaches")
        xw = pd.read_csv(orph / "crosswalk.csv")
        info["orphan_reaches"] = int(xw.orphan.sum())
    if run.lakes:
        src = orph if run.orphans else n
        if not (run.nwm / "target_check.csv").exists():
            sh(python() + [SCRIPTS / "lake_targets.py", src, run.basin, p["start"], p["end"]],
               logs / "lake_targets.log", progress_prefix="lake inflow")
            did.append("lake inflow")
        fl = run.nwm / "lake_flags.csv"
        info["lake_catchments"] = int((pd.read_csv(fl).get("added_m3s", pd.Series(dtype=float)) > 0).sum()) if fl.exists() else 0
    xw_all = pd.read_csv(run.nwm / "crosswalk.csv")
    reaches = int((~xw_all["lake"].astype(bool)).sum()) if "lake" in xw_all else len(xw_all)
    what = ("fetched " + ", ".join(did)) if did else "reused"
    orph = f" ({info['orphan_reaches']} orphans added)" if run.orphans else ""
    orph += f" (lake inflow added to {info['lake_catchments']} catchments)" if run.lakes else ""
    return "done", f"{what}; {reaches} NWM reaches{orph}", {"nwm_reaches": reaches} | info


def fetch_usgs_daily(gid: str, start: str, end: str, out) -> bool:
    """USGS daily mean discharge (m3/s), for evaluation only. New Water Data API first
    (nwis.get_dv is removed after 2027-05), the legacy service as a fallback."""
    last = (pd.Timestamp(end) - pd.Timedelta("1D")).strftime("%Y-%m-%d")
    for attempt in range(3):
        try:
            from dataretrieval import waterdata
            df, _ = waterdata.get_daily(monitoring_location_id=f"USGS-{gid}", parameter_code="00060",
                                        statistic_id="00003", time=f"{start}/{last}", skip_geometry=True)
            if len(df):
                s = pd.Series(pd.to_numeric(df["value"], errors="coerce").to_numpy() * 0.0283168,
                              index=pd.to_datetime(df["time"]).dt.tz_localize(None), name="q_cms").sort_index()
                s[~s.index.duplicated()].to_csv(out)
                return True
            return False
        except Exception as e:  # service hiccups are common
            ui.detail(f"USGS attempt {attempt + 1}: {type(e).__name__}: {e}")
            time.sleep(10)
    ui.warn(f"USGS daily data for {gid} unavailable; evaluation will skip the gauge comparison")
    return False


def qa(run: Run):
    n = run.nwm
    tol = run.method["qa"]["budget_tol"]
    tc = pd.read_csv(n / "target_check.csv")
    if "flag_budget" not in tc or json.loads((n / "qa.json").read_text() if (n / "qa.json").exists() else "{}").get("tol") != tol:
        sh(python() + [SCRIPTS / "check_budget.py", run.basin, n, "--tol", str(tol)], run.dir / "logs" / "check_budget.log")
        (n / "qa.json").write_text(json.dumps({"tol": tol}))
        tc = pd.read_csv(n / "target_check.csv")
    if run.targets == "budget" and not (run.nwm_targets / "target_scale.csv").exists():
        sh(python() + [SCRIPTS / "scale_targets.py", n], run.dir / "logs" / "scale_targets.log")
    if run.targets == "k2" and not (run.nwm_targets / "target_scale.csv").exists():
        sh(python() + [SCRIPTS / "k2_targets.py", n], run.dir / "logs" / "k2_targets.log")
    c = cls.classify(run.basin, n, run.ws.usgs_daily(run.gid), run.method)
    (run.dir / "classify.json").write_text(json.dumps(c, indent=1))
    for w in c["warnings"]:
        ui.warn(w)
    for s in c["suggestions"]:
        ui.warn(s)
    summary = (f"class {c['class']}; {c['flagged_targets']} flagged targets, "
               f"{c['budget_fail_frac']:.0%} fail the budget check")
    return "done", summary, {"class": c["class"]}
