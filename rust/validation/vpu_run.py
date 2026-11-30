"""Stage 2 (CFE) over a VPU with the Rust kernel, one catchment block at a time
(docs/cfe_rust_plan.md, phase 4).

Per block: NWM targets cut from the VPU pull -> Noah-only bmi-driver pass -> input bundle ->
cfe-calib calibrate. Then the blocks' best_params.csv are merged into one run folder that
evaluate.py and the summary scripts read. Every step skips blocks it has already finished, so
`all` can be rerun after an interruption; cfe-calib itself resumes mid-block (--resume).

Results don't depend on the block size: DDS runs per catchment with a stream seeded from the run
seed and the catchment id (rust/DECISIONS.md #9), and a block's bundle holds the same bits as a
whole-basin bundle. Checked on Provo: merged best_params.csv is byte-identical to a one-bundle run.

Inputs:
    config     a calibrate.py stage-2 TOML; [run].basin is the NGIAB folder for the whole VPU (or
               basin): config/realization.json, config/*_subset.gpkg, config/cat_config, forcings/.
               fixed_params (stage-1 best_params.csv) is what the Noah pass runs with.
    region     a fetch_nwm_vpu.py region folder covering those catchments, pulled (pull-flow,
               pull-land). Or --nwm-dir: one existing target folder for all blocks (per-basin runs).

Work folder (<work>/): vpu_run.json (settings), blocks/block_NNN.csv, nwm/block_NNN/ (targets),
noah/block_NNN/ (Noah series), bundles/block_NNN/. Disk for a 5-year window: ~1 MB per catchment
of Noah series and ~2 MB of bundle, so ~110 GB for VPU 16 (34,401 catchments), plus the targets;
--clean-noah deletes each block's Noah series once its bundle is written (~70 GB).
Run folder (runs/<name>/): blocks/block_NNN/ (cfe-calib run folders), and after merge
best_params.csv, config.toml, blocks.csv. `score` writes score_<start>_<end>.csv: per catchment
flow KGE vs the NWM target, CFE ET / NWM ET and the objective over any window (held-out years),
from the bundles, plus the target check's flag. evaluate.py (ngen + t-route to one outlet) still
works on the merged run folder for a basin; for a whole VPU, `score` is the per-catchment check.

Usage (repo root; the targets step needs fetch_nwm_vpu.py's packages):
    PKGS="xarray,zarr>=3,s3fs,dask,netcdf4,pandas,geopandas,pyogrio,pyproj,scipy"
    uv run --no-project --with "$PKGS" python rust/validation/vpu_run.py init <config> <work> \
        (--region <region_dir> | --nwm-dir <target folder>) [--block 2000] [--name <run name>]
    ... vpu_run.py all <work> [--procs 24] [--threads 24] [--clean-noah]
    ... vpu_run.py targets|noah|bundle|calibrate|merge|status <work>
    ... vpu_run.py score <work> --start 2019-10-01 --end "2021-09-30 23:00"
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
import tomllib
from pathlib import Path

import pandas as pd

REPO = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(REPO / "scripts"))
from calibrate import load_template  # noqa: E402

CFE_CALIB = REPO / "rust" / "target" / "release" / "cfe-calib"
STEPS = ["targets", "noah", "bundle", "calibrate"]


def log(msg):
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def run(cmd, logfile: Path):
    logfile.parent.mkdir(parents=True, exist_ok=True)
    with open(logfile, "a") as lf:
        lf.write(f"$ {' '.join(map(str, cmd))}\n")
        lf.flush()
        rc = subprocess.run([str(c) for c in cmd], cwd=REPO, stdout=lf, stderr=subprocess.STDOUT).returncode
    if rc != 0:
        sys.exit(f"failed (exit {rc}): {' '.join(map(str, cmd))}\n  see {logfile}")


def rel(p: Path) -> str:
    p = Path(os.path.abspath(p))  # not resolve(): runs/ may be a symlink
    try:
        return str(p.relative_to(REPO))
    except ValueError:
        return str(p)


def load(work: Path) -> dict:
    s = json.loads((work / "vpu_run.json").read_text())
    s["blocks"] = sorted(p.stem for p in (work / "blocks").glob("block_*.csv"))
    return s


def cmd_init(a):
    work = Path(a.work).resolve()
    if (work / "vpu_run.json").exists():
        sys.exit(f"{work} is already set up")
    rc = tomllib.loads((REPO / a.config).read_text())["run"]
    if "select_metrics" in rc:
        sys.exit("stage-1 (select_query) configs run on bmi-driver, not the kernel")
    _, area = load_template(REPO / rc["basin"])
    cats = list(area.index)  # sorted
    (work / "blocks").mkdir(parents=True)
    nb = (len(cats) + a.block - 1) // a.block
    for k in range(nb):
        pd.DataFrame({"cat_id": cats[k * a.block:(k + 1) * a.block]}).to_csv(work / "blocks" / f"block_{k:03d}.csv", index=False)
    name = a.name or f"{Path(a.config).parent.name if Path(a.config).name == 'config.toml' else Path(a.config).stem}_rust_vpu"
    s = {"config": rel(REPO / a.config), "basin": rc["basin"], "fixed_params": rc.get("fixed_params"),
         "region": rel(REPO / a.region) if a.region else None, "nwm_dir": rel(REPO / a.nwm_dir) if a.nwm_dir else None,
         "block": a.block, "n_cats": len(cats), "n_blocks": nb, "name": name,
         "created": time.strftime("%Y-%m-%d %H:%M")}
    (work / "vpu_run.json").write_text(json.dumps(s, indent=1))
    log(f"{work}: {len(cats)} catchments in {nb} blocks of <= {a.block}; run folder runs/{name}")


def nwm_dir(s, work, b) -> Path:
    return REPO / s["nwm_dir"] if s["nwm_dir"] else work / "nwm" / b


def done(s, work, b, step) -> bool:
    if step == "targets":
        return s["nwm_dir"] is not None or (work / "nwm" / b / "land_check.csv").exists()
    if step == "noah":
        return (work / "noah" / b / "noah_pass.json").exists() or done(s, work, b, "bundle")
    if step == "bundle":
        return (work / "bundles" / b / "meta.json").exists()
    if step == "calibrate":
        return (REPO / "runs" / s["name"] / "blocks" / b / "best_params.csv").exists()


def step_targets(s, work, b, a):
    out = work / "nwm" / b
    if out.exists():
        shutil.rmtree(out)  # an interrupted extract; it is cheap to redo
    forc = REPO / s["basin"] / "forcings" / "forcings.nc"
    run([sys.executable, REPO / "scripts" / "fetch_nwm_vpu.py", "extract", REPO / s["region"], out,
         "--cats", work / "blocks" / f"{b}.csv", "--forcings", forc], work / "logs" / f"{b}.log")


def step_noah(s, work, b, a):
    out = work / "noah" / b
    if out.exists():
        shutil.rmtree(out)  # a Noah pass that didn't finish
    run([sys.executable, HERE / "noah_pass.py", s["config"], out, "--cats", work / "blocks" / f"{b}.csv",
         "--procs", a.procs], work / "logs" / f"{b}.log")


def step_bundle(s, work, b, a):
    out = work / "bundles" / b
    if out.exists():
        shutil.rmtree(out)
    run([sys.executable, HERE / "make_bundle.py", s["config"], work / "noah" / b, out,
         "--cats", work / "blocks" / f"{b}.csv", "--nwm-dir", nwm_dir(s, work, b)], work / "logs" / f"{b}.log")
    if a.clean_noah:
        shutil.rmtree(work / "noah" / b)


def step_calibrate(s, work, b, a):
    root = REPO / "runs" / s["name"] / "blocks"
    cmd = [CFE_CALIB, "calibrate", s["config"], "--bundle", work / "bundles" / b, "--name", b,
           "--out-root", root, "--threads", a.threads]
    if a.fix_gw_init:
        cmd.append("--fix-gw-init")
    if (root / b / "checkpoint").exists():
        cmd.append("--resume")
    run(cmd, work / "logs" / f"{b}.log")


def cmd_steps(a, steps):
    work = Path(a.work).resolve()
    s = load(work)
    if "calibrate" in steps and not CFE_CALIB.exists():
        sys.exit(f"{CFE_CALIB} not built: cargo build --release -p cfe-calib (rust/README.md)")
    fns = {"targets": step_targets, "noah": step_noah, "bundle": step_bundle, "calibrate": step_calibrate}
    t_all = time.time()
    for b in s["blocks"]:
        for st in steps:
            if done(s, work, b, st):
                continue
            t0 = time.time()
            fns[st](s, work, b, a)
            log(f"{b} {st}: {time.time() - t0:.0f} s")
    log(f"{', '.join(steps)}: {len(s['blocks'])} blocks, {time.time() - t_all:.0f} s")
    if steps == STEPS:
        cmd_merge(a)


def cmd_merge(a):
    work = Path(a.work).resolve()
    s = load(work)
    run_dir = REPO / "runs" / s["name"]
    missing = [b for b in s["blocks"] if not done(s, work, b, "calibrate")]
    if missing:
        sys.exit(f"{len(missing)} blocks not calibrated yet, e.g. {missing[0]}")
    bp = [pd.read_csv(run_dir / "blocks" / b / "best_params.csv", dtype={"cat_id": str}) for b in s["blocks"]]
    cols = list(bp[0].columns)
    if any(list(t.columns) != cols for t in bp):
        sys.exit("blocks have different best_params.csv columns")
    # concatenate the files' own text so values keep their exact digits
    lines = [(run_dir / "blocks" / s["blocks"][0] / "best_params.csv").read_text().splitlines()[0]]
    rows = []
    for b in s["blocks"]:
        rows += (run_dir / "blocks" / b / "best_params.csv").read_text().splitlines()[1:]
    rows.sort(key=lambda r: r.split(",", 1)[0])
    (run_dir / "best_params.csv").write_text("\n".join(lines + rows) + "\n")
    shutil.copy(REPO / s["config"], run_dir / "config.toml")
    pd.DataFrame([(b, len(t)) for b, t in zip(s["blocks"], bp)], columns=["block", "n_cats"]).to_csv(run_dir / "blocks.csv", index=False)
    n = sum(len(t) for t in bp)
    if n != s["n_cats"]:
        sys.exit(f"merged {n} catchments, expected {s['n_cats']}")
    log(f"merged {len(s['blocks'])} blocks, {n} catchments -> {rel(run_dir / 'best_params.csv')}")


def cmd_score(a):
    work = Path(a.work).resolve()
    s = load(work)
    run_dir = REPO / "runs" / s["name"]
    tag = f"{a.start}_{a.end}".replace(" ", "T").replace(":", "")
    parts = []
    for b in s["blocks"]:
        out = run_dir / "blocks" / b / f"score_{tag}.csv"
        if not out.exists():
            cmd = [CFE_CALIB, "score", "--bundle", work / "bundles" / b, "--config", s["config"],
                   "--params", run_dir / "blocks" / b / "best_params.csv", "--start", a.start, "--end", a.end,
                   "--out", out]
            if a.fix_gw_init:
                cmd.append("--fix-gw-init")
            run(cmd, work / "logs" / f"{b}.log")
        t = pd.read_csv(out, dtype={"cat_id": str})
        chk = nwm_dir(s, work, b) / "target_check.csv"
        if chk.exists():
            f = pd.read_csv(chk, dtype={"divide_id": str}).set_index("divide_id")["flag"]
            t["flag"] = t["cat_id"].map(f).fillna(False).astype(bool)
        t.insert(1, "block", b)
        parts.append(t)
    t = pd.concat(parts).sort_values("cat_id")
    t.to_csv(run_dir / f"score_{tag}.csv", index=False)
    ok = t[~t["flag"]] if "flag" in t else t
    log(f"{len(t)} catchments scored {a.start} .. {a.end}; median over {len(ok)} unflagged: "
        f"flow KGE {ok['kge'].median():.3f}, CFE ET / NWM ET {ok['et_ratio_cfe'].median():.3f} "
        f"-> {rel(run_dir / f'score_{tag}.csv')}")


def cmd_status(a):
    work = Path(a.work).resolve()
    s = load(work)
    print(f"{rel(work)}: {s['n_cats']} catchments, {len(s['blocks'])} blocks, run folder runs/{s['name']}")
    for st in STEPS:
        n = sum(done(s, work, b, st) for b in s["blocks"])
        print(f"  {st:10s} {n}/{len(s['blocks'])}")
    print(f"  merged     {(REPO / 'runs' / s['name'] / 'best_params.csv').exists()}")


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    i = sub.add_parser("init")
    i.add_argument("config")
    i.add_argument("work")
    g = i.add_mutually_exclusive_group(required=True)
    g.add_argument("--region", help="fetch_nwm_vpu.py region folder (pulled)")
    g.add_argument("--nwm-dir", help="one target folder for all blocks")
    i.add_argument("--block", type=int, default=2000, help="catchments per block")
    i.add_argument("--name", help="run folder under runs/ (default: <config folder or stem>_rust_vpu)")
    sc = sub.add_parser("score")
    sc.add_argument("work")
    sc.add_argument("--start", required=True)
    sc.add_argument("--end", required=True)
    sc.add_argument("--fix-gw-init", action="store_true")
    for name in STEPS + ["all", "merge", "status"]:
        p = sub.add_parser(name)
        p.add_argument("work")
        p.add_argument("--procs", type=int, default=os.cpu_count(), help="Noah pass processes")
        p.add_argument("--threads", type=int, default=0, help="cfe-calib threads (0: all)")
        p.add_argument("--fix-gw-init", action="store_true")
        p.add_argument("--clean-noah", action="store_true", help="delete each block's Noah series once bundled")
    a = ap.parse_args()
    if a.cmd == "init":
        cmd_init(a)
    elif a.cmd == "merge":
        cmd_merge(a)
    elif a.cmd == "status":
        cmd_status(a)
    elif a.cmd == "score":
        cmd_score(a)
    elif a.cmd == "all":
        cmd_steps(a, STEPS)
    else:
        cmd_steps(a, [a.cmd])


if __name__ == "__main__":
    main()
