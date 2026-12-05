"""`ngencal vpu`: every catchment of a VPU, calibrated per catchment with the Rust kernel.

Steps (each resumable; a rerun of the same command picks up where it stopped):
    prep       ngiab-prep in forcing pieces (--piece-months, default 3) (its raw AORC cache for a whole VPU-year is too
               big), each with a hang watchdog and retries; then the realization, the pieces joined into
               one forcings.nc (scripts/concat_forcings.py), and the pieces deleted
    targets    NWM Retrospective v3.0 for the whole VPU, pulled once (scripts/fetch_nwm_vpu.py region,
               pull-flow, pull-land); per-block targets are cut from it during calibrate
    calibrate  rust/validation/vpu_blockwise.py: per block of catchments, targets -> Noah pass -> bundle
               -> cfe-calib (seeds) -> kernel scores for the calibration and held-out windows; finished
               blocks' bundles are deleted when the disk guard says so
    report     summary.md / summary.json: medians over catchments that pass target QA, by class

Workspace:
    vpus/vpu<id>_<label>/          NGIAB folder for the VPU (shared by every run of that VPU and period)
    vpus/.pieces/vpu<id>_<label>/  forcing pieces while prep runs (deleted after the join)
    data/nwm/vpu<id>_<label>/      fetch_nwm_vpu.py region folder (crosswalk, flow.zarr, land.zarr)
    runs/<name>/                   method.toml, state.json, run.log, stage2.toml, work/ (blocks, logs,
                                   bundles), blocks/, catchments.csv, best_params.csv,
                                   eval_per_catchment.csv, summary.md

T2 (--t2): each block's targets get orphan reaches and lake inflow, blocks keep upstream clusters whole,
and flagged catchments are fitted with `cfe-calib cluster` (D1.6 form m).

Differences from `ngencal basin` (planned to close): no stage 1 (Noah snow keeps its table values),
no Morris screening (every parameter in [calibrate.params.CFE] is calibrated), no USGS comparison.
With the native engine, the VPU folder's Noah namelists are pointed at the engine's tables in place
(calibrate.localize_work), so that folder is then native-only.
"""

import json
import os
import shutil
import signal
import subprocess
import time
from pathlib import Path

import pandas as pd

from .. import ui
from ..engine import calib_lib, cfe_calib, prep_command, python
from ..method import to_toml
from ..paths import REPO, SCRIPTS, wy_label
from ..pipeline import Run, sh

VPU_RUN = REPO / "rust" / "validation" / "vpu_run.py"
BLOCKWISE = REPO / "rust" / "validation" / "vpu_blockwise.py"


class VpuRun(Run):
    """A Run whose data folders are the VPU's (gid holds the VPU id, e.g. '09')."""
    KIND = "vpu"
    max_gb: float | None = None       # disk guard on the home folder (GB); None: off
    block: int = 2000
    prep_timeout: int = 1800          # seconds before a forcing piece counts as hung
    piece_months: int = 3             # forcing piece length (raw AORC cache: VPU 09 ~5.5 GB per week)

    @property
    def tag(self) -> str:
        return f"vpu{self.gid}_{self.label}"

    @property
    def basin(self) -> Path:
        return self.ws.root / "vpus" / self.tag

    @property
    def nwm(self) -> Path:
        return self.ws.root / "data" / "nwm" / self.tag

    @property
    def nwm_targets(self) -> Path:
        return self.nwm


def home_gb() -> float:
    out = subprocess.run(["du", "-sk", str(Path.home())], capture_output=True, text=True).stdout.split()
    return int(out[0]) / 1024 ** 2 if out else 0.0


def guard(run: VpuRun, before: str):
    if run.max_gb is not None and (gb := home_gb()) > run.max_gb:
        raise RuntimeError(f"disk guard: home folder at {gb:.0f} GB (> --max-gb {run.max_gb:.0f}) before {before}; "
                           "free space or raise --max-gb, then rerun to resume")


def pieces_of(start: str, end: str, months: int = 3) -> list:
    """[start, end) in pieces of `months`; each piece ends where the next starts (both endpoints are
    written by ngiab-prep; concat_forcings.py drops the repeated step)."""
    t, e, out = pd.Timestamp(start), pd.Timestamp(end), []
    while t < e:
        n = min(t + pd.DateOffset(months=months), e)
        out.append((t.strftime("%Y-%m-%d"), n.strftime("%Y-%m-%d")))
        t = n
    return out


def run_watched(cmd: list, log: Path, timeout: int) -> str:
    """Run cmd in its own process group with output to log; 'ok', 'failed' or 'hung' (killed)."""
    log.parent.mkdir(parents=True, exist_ok=True)
    with open(log, "w") as lf:
        p = subprocess.Popen(list(map(str, cmd)), stdout=lf, stderr=subprocess.STDOUT, stdin=subprocess.PIPE,
                             text=True, start_new_session=True)
        p.stdin.write("y\ny\ny\n")  # first use on a machine: output folder and hydrofabric download prompts
        p.stdin.close()
        try:
            return "ok" if p.wait(timeout=timeout) == 0 else "failed"
        except subprocess.TimeoutExpired:
            for sig in (signal.SIGTERM, signal.SIGKILL):
                try:
                    os.killpg(p.pid, sig)
                except ProcessLookupError:
                    break
                time.sleep(5)
            p.wait()
            return "hung"


# ---------------------------------------------------------------- prep
def prep(run: VpuRun):
    b, p = run.basin, run.method["period"]
    if (b / "config" / "realization.json").exists() and (b / "forcings" / "forcings.nc").exists():
        return "done", f"reused {b.name}", {}
    cli = prep_command(run.method["prep"]["ngiab_version"])
    src = run.method["prep"]["source"]
    pieces_root = run.ws.root / "vpus" / ".pieces" / run.tag
    logs = run.dir / "logs" / "prep"
    qs = pieces_of(p["start"], p["end"], run.piece_months)
    pieces = []
    for i, (q0, q1) in enumerate(qs):
        d = pieces_root / q0
        pieces.append(d / "forcings" / "forcings.nc")
        if (d / "piece.done").exists():
            continue
        guard(run, f"forcing piece {q0}")
        for attempt in range(1, 4):
            if d.exists():
                shutil.rmtree(d)
            ui.progress(f"prep: forcing piece {i + 1}/{len(qs)} ({q0} to {q1}), try {attempt}")
            t0 = time.time()
            st = run_watched(cli + ["--vpu", run.gid, "-s", "-f", "--source", src, "--start", q0, "--end", q1,
                                    "-o", str(d)], logs / f"{q0}.log", run.prep_timeout)
            if st == "ok" and pieces[-1].exists():
                break
            ui.warn(f"prep: piece {q0} {st} after {ui.fmt_s(time.time() - t0)} (try {attempt}); log {logs / f'{q0}.log'}")
        else:
            raise RuntimeError(f"forcing piece {q0} failed 3 times; see {logs / f'{q0}.log'}")
        raw = d / "forcings" / "raw_gridded_data.nc"
        if raw.exists():
            raw.unlink()  # the gridded AORC cut-out (tens of GB for a VPU); forcings.nc has what the models read
        (d / "piece.done").write_text(f"{time.strftime('%Y-%m-%d %H:%M')} {ui.fmt_s(time.time() - t0)}\n")
        ui.detail(f"prep: piece {q0} done in {ui.fmt_s(time.time() - t0)}")

    # realization (no forcing) in .partial/, then the joined forcing, then move into place
    tmp = b.parent / ".partial" / b.name
    if tmp.exists():
        shutil.rmtree(tmp)
    tmp.parent.mkdir(parents=True, exist_ok=True)
    guard(run, "the realization and the forcing join")
    ui.progress("prep: realization")
    st = run_watched(cli + ["--vpu", run.gid, "-s", "-r", "--start", p["start"], "--end", p["end"], "-o", str(tmp)],
                     logs / "realization.log", run.prep_timeout)
    if st != "ok" or not (tmp / "config" / "realization.json").exists():
        raise RuntimeError(f"ngiab-prep realization {st}; see {logs / 'realization.log'}")
    (tmp / "forcings").mkdir(exist_ok=True)
    ui.progress(f"prep: joining {len(pieces)} forcing pieces")
    sh(python() + [SCRIPTS / "concat_forcings.py", tmp / "forcings" / "forcings.tmp.nc"] + pieces,
       logs / "concat.log")
    (tmp / "forcings" / "forcings.tmp.nc").rename(tmp / "forcings" / "forcings.nc")
    if b.exists():
        shutil.rmtree(b)  # an incomplete folder (no realization or forcing)
    tmp.rename(b)
    shutil.rmtree(pieces_root)
    n = len(list((b / "config" / "cat_config" / "CFE").glob("*.ini")))
    gb = (b / "forcings" / "forcings.nc").stat().st_size / 1e9
    return "done", f"{n} catchments; {len(pieces)} forcing pieces joined ({gb:.1f} GB), {src} {p['start'][:4]}-{p['end'][:4]}", \
        {"catchments": n}


# ---------------------------------------------------------------- targets
def targets(run: VpuRun):
    r, p = run.nwm, run.method["period"]
    logs = run.dir / "logs"
    fetch = SCRIPTS / "fetch_nwm_vpu.py"
    if not (r / "region.json").exists():
        ui.progress("targets: region (crosswalk, land weights)")
        sh(python() + [fetch, "region", r, "--basin", run.basin, "--start", p["start"], "--end", p["end"]],
           logs / "targets_region.log", progress_prefix="targets: region")
    thr = str(min(32, max(4, run.threads)))
    for what in ("pull-flow", "pull-land"):  # resumable (progress/ markers)
        guard(run, what)
        sh(python() + [fetch, what, r, "--threads", thr], logs / f"targets_{what}.log", progress_prefix=f"targets: {what}")
    reg = json.loads((r / "region.json").read_text())
    gb = sum(f.stat().st_size for f in r.rglob("*") if f.is_file()) / 1e9
    n = reg.get("n_cats") or reg.get("catchments") or "?"
    return "done", f"NWM flow + land pulled for {n} catchments ({gb:.1f} GB)", {}


# ---------------------------------------------------------------- calibrate
def stage2_config(run: VpuRun) -> Path:
    """cfe-calib / vpu_run.py TOML; same keys as the basin pipeline's stage 2 (no nwm_dir: per block)."""
    p, cm = run.method["period"], run.method["calibrate"]
    params = dict(cm["params"]["CFE"])
    keep = run.method["screen"].get("params")
    if keep:
        params = {k: v for k, v in params.items() if k in keep}
    rc = {"basin": str(run.basin), "target": "flow", "score_start": p["calib_start"], "score_end": p["calib_end"],
          "iterations": int(cm["iterations"]), "seed": 1, "procs": run.threads, "engine": "bmi-driver",
          "image": run.method["engine"]["image"], "objective": cm["objective"], "et_weight": float(cm["et_weight"]),
          "et_tolerance": float(cm["et_tolerance"]), "dds_r": float(cm["dds_r"])}
    # flow-term variants (M3/M4: nMAE, volume band), as the basin pipeline passes them
    for k in ("flow_metric", "score_step_hours", "lowflow_transform", "lowflow_weight", "split_wy",
              "vol_weight", "vol_tolerance"):
        if k in cm:
            rc[k] = cm[k]
    path = run.dir / "stage2.toml"
    path.write_text("# generated by ngencal vpu: stage 2\n" + to_toml({"run": rc, "params": {"CFE": params}}))
    return path


def calibrate(run: VpuRun):
    x = cfe_calib()
    if not x:
        raise SystemExit("cfe-calib not found: run `ngencal setup` (needs cargo) or set NGENCAL_CFE_CALIB")
    if run.engine.kind == "native":
        calib_lib(run.engine).localize_work(run.basin)  # idempotent
    cfg = stage2_config(run)
    work = run.dir / "work"
    env = run.engine.script_env()
    env["NGENCAL_CFE_CALIB"] = str(x)
    if not (work / "vpu_run.json").exists():
        if work.exists():
            shutil.rmtree(work)  # an init that didn't finish
        t2 = (["--orphans"] if run.orphans else []) + (["--lakes"] if run.lakes else []) + ["--surface", run.surface]
        sh(python() + [VPU_RUN, "init", cfg, work, "--region", run.nwm, "--block", run.block, "--name", run.name,
                       "--run-dir", run.dir] + t2, run.dir / "logs" / "init.log", env=env)
    s = json.loads((work / "vpu_run.json").read_text())
    cm, p = run.method["calibrate"], run.method["period"]
    cmd = python() + [BLOCKWISE, work, "--seeds", int(cm["seeds"]), "--valid-start", p["valid_start"],
                      "--valid-end", p["valid_end"], "--procs", run.threads, "--threads", run.threads]
    if run.max_gb is not None:
        # finished blocks' bundles go once usage passes 80% of the cap; stop before a block above 95%
        cmd += ["--keep-bundles-below", round(run.max_gb * 0.8, 1), "--stop-above", round(run.max_gb * 0.95, 1)]
    ui.info(f"  calibrate: {s['n_cats']} catchments in {s['n_blocks']} blocks; {len(_params(cfg))} "
            f"CFE parameters, {cm['iterations']} iterations x {cm['seeds']} seeds")
    sh(cmd, run.dir / "logs" / "calibrate.log", env=env, progress_prefix="calibrate")
    shutil.rmtree(work / "bundles", ignore_errors=True)  # ~2 MB per catchment; rebuilt from the data if needed
    return "done", f"{s['n_cats']} catchments, {s['n_blocks']} blocks", {"n_cats": s["n_cats"]}


def _params(cfg: Path) -> dict:
    import tomllib
    return tomllib.loads(cfg.read_text())["params"]["CFE"]


# ---------------------------------------------------------------- report
def report(run: VpuRun):
    d = run.dir
    cc = pd.read_csv(d / "catchments.csv", dtype={"cat_id": str}).set_index("cat_id")
    per = pd.read_csv(d / "eval_per_catchment.csv", dtype={"cat_id": str})
    ok = cc.index[~cc["flag"].astype(bool)]
    k = per.pivot_table(index="cat_id", columns=["variant", "window"], values="kge")
    k.columns = [f"{v}_{w}" for v, w in k.columns]
    k = k.join(cc[["class", "flag", "area_km2"]])
    q = k.loc[k.index.isin(ok)]
    def iqr(s):
        return f"{s.median():.2f} ({s.quantile(.25):.2f} to {s.quantile(.75):.2f})"
    cm = run.method["calibrate"]
    p = run.method["period"]
    s = {"vpu": run.gid, "catchments": len(k), "qa_pass": len(q),
         "median": {c: round(float(q[c].median()), 3) for c in ("baseline_cfe_calib", "calibrated_calib",
                                                                 "baseline_cfe_valid", "calibrated_valid")},
         "share_valid_ge_0.5": round(float((q["calibrated_valid"] >= 0.5).mean()), 3),
         "share_valid_below_mean_flow": round(float((q["calibrated_valid"] < -0.41).mean()), 3),
         "classes_qa_pass": q["class"].value_counts().to_dict(),
         "classes_flagged": k.loc[~k.index.isin(ok), "class"].value_counts().to_dict()}
    (d / "summary.json").write_text(json.dumps(s, indent=1))
    by = q.groupby("class").agg(n=("calibrated_valid", "size"), template=("baseline_cfe_valid", "median"),
                                calibrated=("calibrated_valid", "median"),
                                ge05=("calibrated_valid", lambda x: (x >= 0.5).mean()))
    lines = [f"# VPU {run.gid}: ngencal vpu run `{run.name}`", "",
             f"{len(k):,} catchments; {len(q):,} pass target QA (medians below are over these). "
             f"KGE of catchment inflow vs NWM Retrospective v3.0 (`qSfcLatRunoff + qBucket`), scored by the "
             f"Rust CFE kernel. {len(_params(d / 'stage2.toml'))} CFE parameters, {cm['iterations']} iterations x "
             f"{cm['seeds']} seeds (best per catchment); no stage 1 snow, no screening.", "",
             f"| | Calibration {wy_label(p['calib_start'], p['calib_end'])} | Held-out "
             f"{wy_label(p['valid_start'], p['valid_end'])} |", "|---|---|---|",
             f"| Template CFE | {iqr(q['baseline_cfe_calib'])} | {iqr(q['baseline_cfe_valid'])} |",
             f"| Calibrated | {iqr(q['calibrated_calib'])} | **{iqr(q['calibrated_valid'])}** |", "",
             f"Held-out KGE >= 0.5: {s['share_valid_ge_0.5']:.0%}; below the mean-flow benchmark (-0.41): "
             f"{s['share_valid_below_mean_flow']:.1%}.", "", "## By class (QA-passing catchments, held-out)", "",
             "| Class | Catchments | Template | Calibrated | KGE >= 0.5 |", "|---|---|---|---|---|"]
    for c, r in by.sort_values("n", ascending=False).iterrows():
        lines.append(f"| {c} | {int(r.n):,} | {r.template:.2f} | {r.calibrated:.2f} | {r.ge05:.0%} |")
    lines += ["", f"Flagged by target QA (not in the medians): {len(k) - len(q):,}; their class labels "
              f"{s['classes_flagged']}. Class labels of flagged catchments come from NWM targets that failed QA "
              "and are not reliable.", ""]
    nt = d / "work" / "no_target.csv"
    if nt.exists():
        n_nt = len(pd.read_csv(nt))
        s["no_target"] = n_nt
        (d / "summary.json").write_text(json.dumps(s, indent=1))
        lines += [f"Left out, no NWM target (no NWM reach, e.g. non-contributing divides): {n_nt:,} "
                  f"(listed in `work/no_target.csv`).", ""]
    (d / "summary.md").write_text("\n".join(lines))
    m = s["median"]
    return "done", (f"held-out median KGE {m['baseline_cfe_valid']:.2f} -> {m['calibrated_valid']:.2f} over "
                    f"{len(q):,} QA-passing catchments; {d / 'summary.md'}"), {}


STEPS = [("prep", prep), ("targets", targets), ("calibrate", calibrate), ("report", report)]
