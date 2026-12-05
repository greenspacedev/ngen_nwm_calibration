"""ngencal: calibrate NextGen (Noah-OWP-Modular + CFE) to NWM Retrospective v3.0.

    uv run ngencal basin 10154200            one basin, end to end
    uv run ngencal classify 10154200         what kind of basin is this? (prep + targets + qa only)
    uv run ngencal vpu 09                    every catchment of a VPU
    uv run ngencal status [RUN]              what a run has done
    uv run ngencal doctor                    check the machine
    uv run ngencal setup                     one-time setup (Rust kernel; engine check)
"""

import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Annotated, Optional

import typer

from . import method as M
from . import ui
from .engine import (DEFAULT_NATIVE, build_cfe_calib, cfe_calib, docker_image_ok, find_engine, native_ok,
                     prep_command)
from .paths import REPO, Workspace

app = typer.Typer(add_completion=False, no_args_is_help=True,
                  help="Calibrate NextGen (Noah-OWP-Modular + CFE) to NWM Retrospective v3.0, per catchment.")

STEP_NAMES = ["prep", "targets", "qa", "baseline", "snow", "bundle", "screen", "calibrate", "evaluate", "report"]
DATA_STEPS = ["prep", "targets", "qa"]

# option groups (shown as panels in --help)
G_WHERE, G_METHOD, G_STEPS = "Where and how", "Method overrides", "Steps"

Workspace_ = Annotated[Optional[Path], typer.Option("--workspace", "-w", help="data and runs folder [default: <repo>/workspace or $NGENCAL_WORKSPACE]", rich_help_panel=G_WHERE)]
Verbose = Annotated[bool, typer.Option("--verbose", "-v", help="more detail while running")]


def _steps():
    from .steps import data, evaluate, kernel, model, report
    return [("prep", data.prep), ("targets", data.targets), ("qa", data.qa), ("baseline", model.baseline),
            ("snow", model.snow), ("bundle", model.bundle), ("screen", kernel.screen), ("calibrate", kernel.calibrate),
            ("evaluate", evaluate.evaluate), ("report", report.report)]


def _csv(v: Optional[str]) -> list:
    return [x.strip() for x in v.split(",") if x.strip()] if v else []


@app.command()
def basin(
    gage: Annotated[str, typer.Argument(help="USGS gage ID, e.g. 10154200")],
    workspace: Workspace_ = None,
    name: Annotated[Optional[str], typer.Option(help="run name; rerunning a name resumes it [default: gage-<id>]", rich_help_panel=G_WHERE)] = None,
    engine: Annotated[str, typer.Option(help="auto, native or docker", rich_help_panel=G_WHERE)] = "auto",
    threads: Annotated[int, typer.Option(help="parallel threads [default: all cores]", rich_help_panel=G_WHERE)] = 0,
    method: Annotated[Optional[Path], typer.Option(help="method file; merged over the default (ngencal/method_default.toml)", rich_help_panel=G_METHOD)] = None,
    iterations: Annotated[Optional[int], typer.Option(help="DDS iterations for the CFE calibration", rich_help_panel=G_METHOD)] = None,
    seeds: Annotated[Optional[int], typer.Option(help="independent calibrations; per catchment the best is kept", rich_help_panel=G_METHOD)] = None,
    params: Annotated[Optional[str], typer.Option(help="calibrate these CFE parameters (comma list) instead of screening", rich_help_panel=G_METHOD)] = None,
    keep_frac: Annotated[Optional[float], typer.Option(help="screening: keep params with mu* >= this x the top one's", rich_help_panel=G_METHOD)] = None,
    keep_min: Annotated[Optional[int], typer.Option(help="screening: keep at least this many params", rich_help_panel=G_METHOD)] = None,
    screen: Annotated[Optional[bool], typer.Option("--screen/--no-screen", help="Morris screening of the CFE params", rich_help_panel=G_METHOD)] = None,
    snow: Annotated[Optional[bool], typer.Option("--snow/--no-snow", help="stage 1 (Noah snow vs NWM SWE) where gated in", rich_help_panel=G_METHOD)] = None,
    snow_iterations: Annotated[Optional[int], typer.Option(help="DDS iterations for stage 1", rich_help_panel=G_METHOD)] = None,
    targets: Annotated[str, typer.Option(help="nwm (per catchment), budget (budget-scaled), k2 (NWM map-area loss undone; experimental) or clusters (planned)", rich_help_panel=G_METHOD)] = "nwm",
    orphans: Annotated[bool, typer.Option("--orphans/--no-orphans", help="add orphan NWM reaches (in no NextGen flowpath) to the catchment whose divide holds them (D1.4; default once T2 is frozen)", rich_help_panel=G_METHOD)] = False,
    lakes: Annotated[bool, typer.Option("--lakes/--no-lakes", help="add each NWM lake's missing local inflow (outflow - inflow - lake-reach inflow) to the catchments holding its reaches (D1.7; default once T2 is frozen)", rich_help_panel=G_METHOD)] = False,
    surface: Annotated[str, typer.Option(help="catchment (every catchment fitted to its own target) or m (D1.6: flagged catchments fitted to bucket + cluster surface flow)", rich_help_panel=G_METHOD)] = "catchment",
    t2: Annotated[bool, typer.Option("--t2", help="target version T2: --orphans --lakes --surface m (D1.4, D1.7, D1.6; frozen 2026-12-04)", rich_help_panel=G_METHOD)] = False,
    route: Annotated[bool, typer.Option(help="also route with t-route and score the outlet hourly (planned; Docker)", rich_help_panel=G_METHOD)] = False,
    prep_from: Annotated[Optional[Path], typer.Option(help="copy an existing NGIAB folder instead of running ngiab-prep", rich_help_panel=G_STEPS)] = None,
    steps: Annotated[Optional[str], typer.Option(help=f"only these steps (comma list of {','.join(STEP_NAMES)})", rich_help_panel=G_STEPS)] = None,
    from_step: Annotated[Optional[str], typer.Option("--from", help="start at this step (earlier steps must be done)", rich_help_panel=G_STEPS)] = None,
    force: Annotated[Optional[str], typer.Option(help="redo these steps even if done (comma list)", rich_help_panel=G_STEPS)] = None,
    restart: Annotated[bool, typer.Option(help="start this run over (keeps the shared basin data)", rich_help_panel=G_STEPS)] = False,
    verbose: Verbose = False,
):
    """Calibrate one basin: prep, targets, qa, baseline, snow, bundle, screen, calibrate, evaluate, report."""
    m, overrides = _method(method, iterations, seeds, params, keep_frac, keep_min, screen, snow, snow_iterations)
    _run_basin(gage, workspace, name, engine, threads, m, targets, route, prep_from, steps, from_step, force,
               restart, verbose, STEP_NAMES, orphans=orphans or t2, lakes=lakes or t2,
               surface="m" if t2 else surface)


@app.command()
def classify(
    gage: Annotated[str, typer.Argument(help="USGS gage ID")],
    workspace: Workspace_ = None,
    method: Annotated[Optional[Path], typer.Option(help="method file (period and class thresholds)", rich_help_panel=G_METHOD)] = None,
    prep_from: Annotated[Optional[Path], typer.Option(help="copy an existing NGIAB folder instead of running ngiab-prep", rich_help_panel=G_STEPS)] = None,
    threads: Annotated[int, typer.Option(help="parallel threads [default: all cores]", rich_help_panel=G_WHERE)] = 0,
    verbose: Verbose = False,
):
    """What kind of basin is this? Runs prep, targets and qa (cached for a later `basin` run) and
    prints the class, target checks and warnings."""
    import json
    m, _ = _method(method)
    run = _run_basin(gage, workspace, f"classify-{gage}", "auto", threads, m, "nwm", False, prep_from, None, None,
                     None, False, verbose, DATA_STEPS, engine_needed=False, final=False)
    from .steps.classify import describe
    c = json.loads((run.dir / "classify.json").read_text())
    ui.info("")
    for line in describe(c):
        ui.info("  " + line)


VPU_STEPS = ["prep", "targets", "calibrate", "report"]


@app.command()
def vpu(
    vpu_id: Annotated[str, typer.Argument(help="VPU ID as the hydrofabric writes it, e.g. 06, 09, 03W, 10U")],
    workspace: Workspace_ = None,
    name: Annotated[Optional[str], typer.Option(help="run name; rerunning a name resumes it [default: vpu-<id>]", rich_help_panel=G_WHERE)] = None,
    engine: Annotated[str, typer.Option(help="auto, native or docker", rich_help_panel=G_WHERE)] = "auto",
    threads: Annotated[int, typer.Option(help="parallel threads [default: all cores]", rich_help_panel=G_WHERE)] = 0,
    max_gb: Annotated[Optional[float], typer.Option(help="disk guard: stop (resumably) when the home folder passes this many GB; finished blocks' bundles are deleted from 80% of it", rich_help_panel=G_WHERE)] = None,
    block: Annotated[int, typer.Option(help="catchments per calibration block (disk: ~2 MB of bundle per catchment)", rich_help_panel=G_WHERE)] = 2000,
    prep_timeout: Annotated[int, typer.Option(help="seconds before a forcing piece counts as hung and is retried", rich_help_panel=G_WHERE)] = 1800,
    piece_months: Annotated[int, typer.Option(help="forcing prep piece length; each piece's raw AORC cache is on disk while it runs (per month: VPU 06 ~7 GB, VPU 09 ~24 GB)", rich_help_panel=G_WHERE)] = 3,
    method: Annotated[Optional[Path], typer.Option(help="method file; merged over the default (ngencal/method_default.toml)", rich_help_panel=G_METHOD)] = None,
    iterations: Annotated[Optional[int], typer.Option(help="DDS iterations per catchment", rich_help_panel=G_METHOD)] = None,
    seeds: Annotated[Optional[int], typer.Option(help="independent calibrations; per catchment the best is kept", rich_help_panel=G_METHOD)] = None,
    params: Annotated[Optional[str], typer.Option(help="calibrate only these CFE parameters (comma list) [default: all in the method]", rich_help_panel=G_METHOD)] = None,
    orphans: Annotated[bool, typer.Option("--orphans/--no-orphans", help="add orphan NWM reaches to each block's targets (D1.4)", rich_help_panel=G_METHOD)] = False,
    lakes: Annotated[bool, typer.Option("--lakes/--no-lakes", help="add NWM lakes' missing local inflow to each block's targets (D1.7)", rich_help_panel=G_METHOD)] = False,
    surface: Annotated[str, typer.Option(help="catchment or m (D1.6; blocks keep upstream clusters whole)", rich_help_panel=G_METHOD)] = "catchment",
    t2: Annotated[bool, typer.Option("--t2", help="target version T2: --orphans --lakes --surface m", rich_help_panel=G_METHOD)] = False,
    steps: Annotated[Optional[str], typer.Option(help=f"only these steps (comma list of {','.join(VPU_STEPS)})", rich_help_panel=G_STEPS)] = None,
    from_step: Annotated[Optional[str], typer.Option("--from", help="start at this step (earlier steps must be done)", rich_help_panel=G_STEPS)] = None,
    force: Annotated[Optional[str], typer.Option(help="redo these steps even if done (comma list)", rich_help_panel=G_STEPS)] = None,
    verbose: Verbose = False,
):
    """Calibrate every catchment of a VPU: prep (forcing in pieces of a few months), targets (NWM for the
    whole VPU), calibrate (blocks of catchments on the Rust kernel), report.

    Not yet in VPU mode: stage 1 snow, Morris screening (every method parameter is calibrated), USGS."""
    from .engine import find_engine
    from .pipeline import run_steps
    from .steps import vpu as V
    ui.VERBOSE = verbose
    m, _ = _method(method, iterations, seeds, params)
    ws = Workspace.resolve(workspace)
    eng = find_engine(engine, m["engine"]["bmi_driver_image"])
    if surface not in ("catchment", "m"):
        raise SystemExit("--surface must be catchment or m")
    run = V.VpuRun(gid=vpu_id, name=name or f"vpu-{vpu_id}", ws=ws, method=m, engine=eng,
                   threads=threads or os.cpu_count() or 4, orphans=orphans or t2, lakes=lakes or t2,
                   surface="m" if t2 else surface)
    run.max_gb, run.block, run.prep_timeout, run.piece_months = max_gb, block, prep_timeout, piece_months
    run.load_state(force_new_method=False)
    run.state["kind"] = "vpu"
    run.save()
    ui.set_log(run.dir / "run.log")
    selected = [s for s in VPU_STEPS if not steps or s in _csv(steps)]
    if from_step:
        if from_step not in VPU_STEPS:
            raise SystemExit(f"--from: unknown step {from_step}")
        selected = [s for s in selected if VPU_STEPS.index(s) >= VPU_STEPS.index(from_step)]
    bad = [s for s in _csv(steps) + _csv(force) if s not in VPU_STEPS]
    if bad:
        raise SystemExit(f"unknown step(s): {', '.join(bad)}; steps are {', '.join(VPU_STEPS)}")
    ui.info(f"VPU {vpu_id}: run {run.name} | {eng.describe()} | {run.threads} threads | workspace {ws.root}"
            + (f" | disk guard {max_gb:.0f} GB" if max_gb else ""))
    ui.warn("VPU mode: no stage 1 snow and no screening yet (see `ngencal vpu --help`)")
    t0 = time.time()
    try:
        run_steps(run, V.STEPS, selected, set(_csv(force)))
    except (KeyboardInterrupt, SystemExit):
        raise
    except Exception as e:  # noqa: BLE001
        import traceback
        ui.detail(traceback.format_exc())
        ui.info(f"\nfailed: {type(e).__name__}: {str(e).splitlines()[0] if str(e) else ''}")
        ui.info(f"  full error in {run.dir / 'run.log'}; fix and rerun the same command to resume")
        ui.set_log(None)
        raise typer.Exit(1)
    ui.info(f"\nVPU {vpu_id} done in {ui.fmt_s(time.time() - t0)}; results in {run.dir}")
    ui.set_log(None)


@app.command()
def conus():
    """Calibrate CONUS (planned)."""
    raise SystemExit("ngencal conus: planned, after `ngencal vpu`; see docs/cli_plan.md.")


@app.command()
def status(run: Annotated[Optional[str], typer.Argument(help="run name; omit to list runs")] = None,
           workspace: Workspace_ = None):
    """What a run has done (or a list of runs)."""
    import json
    ws = Workspace.resolve(workspace)
    if not run:
        for d in sorted((ws.root / "runs").iterdir()):
            f = d / "state.json"
            if f.exists():
                full = json.loads(f.read_text())
                st, names = full["steps"], VPU_STEPS if full.get("kind") == "vpu" else STEP_NAMES
                done = [k for k in names if st.get(k, {}).get("status") in ("done", "skipped")]
                failed = [k for k, v in st.items() if v.get("status") == "failed"]
                tag = f"failed at {failed[0]}" if failed else ("complete" if "report" in done else f"{len(done)}/{len(names)} steps")
                ui.info(f"{d.name:<28} {tag}")
        return
    f = ws.run(run) / "state.json"
    if not f.exists():
        raise SystemExit(f"no run {run} in {ws.root / 'runs'}")
    full = json.loads(f.read_text())
    st = full["steps"]
    for k in VPU_STEPS if full.get("kind") == "vpu" else STEP_NAMES:
        v = st.get(k)
        if v:
            ui.info(f"  {k:<10} {v['status']:<8} {ui.fmt_s(v['seconds']):>6}  {v.get('summary', '')}")
        else:
            ui.info(f"  {k:<10} -")


@app.command()
def doctor(workspace: Workspace_ = None):
    """Check that this machine can run ngencal, and say what's missing."""
    m, _ = _method(None)
    ok = True

    def line(good, what, detail=""):
        nonlocal ok
        ok &= bool(good) or good is None
        mark = "ok  " if good else ("--  " if good is None else "MISS")
        ui.info(f"  {mark} {what}" + (f"  ({detail})" if detail else ""))

    line(sys.version_info >= (3, 11), "Python >= 3.11", sys.version.split()[0])
    nat = Path(os.environ.get("NGENCAL_ENGINE", DEFAULT_NATIVE)).expanduser()
    nat_missing = native_ok(nat) if nat.exists() else [str(nat)]
    img = m["engine"]["bmi_driver_image"]
    dock = docker_image_ok(img)
    line(not nat_missing or dock, "model engine",
         f"native {nat}" if not nat_missing else (f"docker {img}" if dock else
         f"no native engine at {nat} and no Docker image {img}; build one with engine/build_native.sh"))
    x = cfe_calib()
    line(bool(x), "Rust kernel (cfe-calib)", str(x) if x else "run `ngencal setup`")
    try:
        prep = prep_command(m["prep"]["ngiab_version"])
        line(True, "ngiab-prep", " ".join(prep[:1] + prep[-3:]))
    except SystemExit as e:
        line(False, "ngiab-prep", str(e))
    hf = Path("~/.ngiab/hydrofabric/v2.2/conus_nextgen.gpkg").expanduser()
    line(True if hf.exists() else None, "hydrofabric", str(hf) if hf.exists() else "ngiab-prep downloads it on first use (~5 GB)")
    try:
        import s3fs
        s3fs.S3FileSystem(anon=True).ls("noaa-nwm-retrospective-3-0-pds/CONUS/zarr")
        line(True, "NWM Retrospective v3.0 (S3)")
    except Exception as e:  # noqa: BLE001
        line(False, "NWM Retrospective v3.0 (S3)", f"{type(e).__name__}")
    ws = Workspace.resolve(workspace)
    free = shutil.disk_usage(ws.root).free / 1e9
    line(free > 20, "workspace", f"{ws.root}, {free:.0f} GB free")
    if sys.platform == "darwin":
        batt = subprocess.run(["pmset", "-g", "batt"], capture_output=True, text=True).stdout
        line(True if "AC Power" in batt else None, "power", "AC" if "AC Power" in batt else "on battery: timings will be slow")
    ui.info("ready" if ok else "not ready: fix the MISS lines")
    raise typer.Exit(0 if ok else 1)


@app.command()
def setup(engine_from: Annotated[Optional[Path], typer.Option(help="link an existing native engine folder to ~/.ngencal/engine")] = None):
    """One-time setup: build the Rust kernel; link or check the model engine."""
    Path("~/.ngencal").expanduser().mkdir(exist_ok=True)
    if engine_from:
        src = engine_from.expanduser().resolve()
        miss = native_ok(src)
        if miss:
            raise SystemExit(f"{src} is not a complete engine: missing {', '.join(miss)}")
        if DEFAULT_NATIVE.is_symlink() or not DEFAULT_NATIVE.exists():
            if DEFAULT_NATIVE.is_symlink():
                DEFAULT_NATIVE.unlink()  # an older link (a link only; the engine it pointed to stays)
            DEFAULT_NATIVE.symlink_to(src)
            ui.info(f"engine: {DEFAULT_NATIVE} -> {src}")
        else:
            raise SystemExit(f"{DEFAULT_NATIVE} exists and is not a link; move it away first")
    if cfe_calib():
        ui.info(f"Rust kernel: {cfe_calib()}")
    else:
        ui.info("Rust kernel: building (cargo build --release -p cfe-calib) ...")
        ui.info(f"Rust kernel: {build_cfe_calib(Path('~/.ngencal/cfe-calib-build.log').expanduser())}")
    ui.info("now run `ngencal doctor`")


# ---------------------------------------------------------------- shared
def _method(path, iterations=None, seeds=None, params=None, keep_frac=None, keep_min=None, screen=None, snow=None,
            snow_iterations=None):
    m, _ = M.load(path)
    over = {}
    for sect, key, v in (("calibrate", "iterations", iterations), ("calibrate", "seeds", seeds),
                         ("screen", "keep_frac", keep_frac), ("screen", "keep_min", keep_min),
                         ("screen", "enabled", screen), ("snow", "enabled", snow), ("snow", "iterations", snow_iterations)):
        if v is not None:
            m[sect][key] = v
            over[f"{sect}.{key}"] = v
    if params:
        m["screen"]["params"] = _csv(params)
        over["screen.params"] = m["screen"]["params"]
    return m, over


def _run_basin(gage, workspace, name, engine, threads, m, targets, route, prep_from, steps, from_step, force,
               restart, verbose, allowed, engine_needed=True, final=True, orphans=False, lakes=False,
               surface="catchment"):
    from .engine import Engine
    from .pipeline import Run, run_steps
    from .steps.report import final_lines
    ui.VERBOSE = verbose
    if targets not in ("nwm", "budget", "k2", "clusters"):
        raise SystemExit("--targets must be nwm, budget, k2 or clusters")
    if surface not in ("catchment", "m"):
        raise SystemExit("--surface must be catchment or m")
    if targets == "clusters":
        raise SystemExit("--targets clusters: planned (true grouped calibration, option (a)); use nwm, budget or k2 for now")
    ws = Workspace.resolve(workspace)
    eng = find_engine(engine, m["engine"]["bmi_driver_image"]) if engine_needed else Engine("none")
    run = Run(gid=gage, name=name or f"gage-{gage}", ws=ws, method=m, engine=eng,
              threads=threads or os.cpu_count() or 4, targets=targets, route=route, prep_from=prep_from,
              orphans=orphans, lakes=lakes, surface=surface)
    if restart and run.dir.exists():
        shutil.rmtree(run.dir)  # --restart: this run's own folder only; basins/ and data/ are kept
    run.load_state(force_new_method=False)
    ui.set_log(run.dir / "run.log")
    selected = [s for s in allowed if not steps or s in _csv(steps)]
    if from_step:
        if from_step not in allowed:
            raise SystemExit(f"--from: unknown step {from_step}")
        selected = [s for s in selected if allowed.index(s) >= allowed.index(from_step)]
    bad = [s for s in _csv(steps) + _csv(force) if s not in allowed]
    if bad:
        raise SystemExit(f"unknown step(s): {', '.join(bad)}; steps are {', '.join(allowed)}")
    ui.info(f"{gage}: run {run.name} | {eng.describe() if engine_needed else 'data steps only'} | "
            f"{run.threads} threads | workspace {ws.root}")
    if route:
        ui.warn("--route is planned for v1 (t-route through Docker); this run scores the summed inflow only")
    t0 = time.time()
    try:
        times = run_steps(run, [s for s in _steps() if s[0] in allowed], selected, set(_csv(force)))
    except (KeyboardInterrupt, SystemExit):
        raise
    except Exception as e:  # noqa: BLE001
        import traceback
        ui.detail(traceback.format_exc())
        ui.info(f"\nfailed: {type(e).__name__}: {str(e).splitlines()[0] if str(e) else ''}")
        ui.info(f"  full error in {run.dir / 'run.log'}; fix and rerun the same command to resume")
        ui.set_log(None)
        raise typer.Exit(1)
    if final:
        ui.info("")
        for line in final_lines(run, times, time.time() - t0):
            ui.info(line)
    ui.set_log(None)
    return run


def main():
    app()


if __name__ == "__main__":
    main()
