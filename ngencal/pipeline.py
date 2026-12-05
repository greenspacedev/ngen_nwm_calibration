"""Run context and step runner: each step records its status and time in runs/<name>/state.json,
so rerunning the same --name resumes after the last finished step."""

import json
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path

from . import ui
from .engine import Engine
from . import manifest
from .method import fingerprint, to_toml
from .paths import Workspace, wy_label


@dataclass
class Run:
    KIND = "basin"            # manifest kind (class attribute, not a field)
    gid: str
    name: str
    ws: Workspace
    method: dict
    engine: Engine
    threads: int
    targets: str = "nwm"      # nwm | budget | k2 | clusters
    orphans: bool = False     # add orphan NWM reaches to their home catchments (scripts/orphan_targets.py)
    lakes: bool = False       # add each NWM lake's missing local inflow to its catchments (scripts/lake_targets.py)
    surface: str = "catchment"  # catchment | m: D1.6 form m, flagged catchments calibrated to bucket + cluster surface
    route: bool = False
    prep_from: Path | None = None
    state: dict = field(default_factory=dict)

    # ---- paths
    @property
    def label(self) -> str:
        p = self.method["period"]
        return wy_label(p["start"], p["end"])

    @property
    def basin(self) -> Path:
        return self.ws.basin(self.gid, self.label)

    @property
    def nwm_fetched(self) -> Path:
        """NWM folder as fetched (crosswalk from the hydrofabric's ids only)."""
        return self.ws.nwm(self.gid, self.label)

    @property
    def nwm(self) -> Path:
        """NWM folder of this run's crosswalk: the fetched one, or its _orph / _lake copies with
        --orphans / --lakes (lakes are added after orphans)."""
        f = self.nwm_fetched
        if self.orphans:
            f = f.with_name(f"{f.name}_orph")
        return f.with_name(f"{f.name}_lake") if self.lakes else f

    @property
    def nwm_targets(self) -> Path:
        """NWM folder the calibration scores against (scaled copy for --targets budget / k2)."""
        return self.nwm.with_name(f"{self.nwm.name}_{self.targets}") if self.targets in ("budget", "k2") else self.nwm

    @property
    def dir(self) -> Path:
        return self.ws.run(self.name)

    # ---- state
    def load_state(self, force_new_method: bool):
        f = self.dir / "state.json"
        fp = fingerprint({"method": self.method, "targets": self.targets} | ({"orphans": True} if self.orphans else {})
                         | ({"lakes": True} if self.lakes else {}) | ({"surface": self.surface} if self.surface != "catchment" else {}))
        if f.exists():
            self.state = json.loads(f.read_text())
            if self.state.get("fingerprint") != fp and not force_new_method:
                raise SystemExit(f"run {self.name} exists with a different method, targets, orphans, lakes or surface setting; use another --name, "
                                 "or --restart to start it over")
        if not f.exists() or self.state.get("fingerprint") != fp:
            self.state = {"gage": self.gid, "fingerprint": fp, "steps": {}}
        self.dir.mkdir(parents=True, exist_ok=True)
        (self.dir / "method.toml").write_text(f"# method used by run {self.name}\n" + to_toml(self.method))
        self.save()
        man = manifest.write(self, self.KIND)
        ui.info(f"run {self.name} {man['tag']}  code {man['code'].get('short') or 'unknown'}"
                + (" (uncommitted changes)" if man["code"].get("dirty") else ""))

    def save(self):
        (self.dir / "state.json").write_text(json.dumps(self.state, indent=1))

    def step_done(self, name: str) -> bool:
        return self.state["steps"].get(name, {}).get("status") in ("done", "skipped")

    def record(self, name: str, status: str, seconds: float, **info):
        self.state["steps"][name] = {"status": status, "seconds": round(seconds, 1), **info}
        self.save()

    def info(self, name: str) -> dict:
        return self.state["steps"].get(name, {})


def run_steps(run: Run, steps: list, selected: list, force: set) -> dict:
    """steps: [(name, function)]; a function returns (status, one-line summary, info dict)."""
    times = {}
    for name, fn in steps:
        if name not in selected:
            continue
        if run.step_done(name) and name not in force:
            st = run.info(name)
            ui.info(f"  {name:<10} (done earlier) {st.get('summary', '')}")
            times[name] = st.get("seconds", 0.0)
            continue
        ui.detail(f"{name}: starting")
        ui.progress_reset()
        ui.progress(f"{name}: starting")
        t0 = time.time()
        try:
            status, summary, info = fn(run)
        except BaseException as e:
            run.record(name, "failed", time.time() - t0, summary=f"{type(e).__name__}: {e}"[:300])
            ui.info(f"  {name:<10} FAILED after {ui.fmt_s(time.time() - t0)}")
            raise
        dt = time.time() - t0
        run.record(name, status, dt, summary=summary, **info)
        times[name] = dt
        tag = "" if status == "done" else f"({status}) "
        ui.info(f"  {name:<10} {ui.fmt_s(dt):>6}  {tag}{summary}")
    return times


def sh(args: list, log: Path, env: dict | None = None, cwd: Path | None = None, stdin: str | None = None,
       progress_prefix: str | None = None) -> float:
    """Run a command, output to log (and streamed with -v). Raises with the log path on failure."""
    t0 = time.time()
    log.parent.mkdir(parents=True, exist_ok=True)
    ui.detail("$ " + " ".join(map(str, args)))
    with open(log, "w") as lf:
        p = subprocess.Popen(list(map(str, args)), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env, cwd=cwd,
                             stdin=subprocess.PIPE if stdin is not None else subprocess.DEVNULL, text=True, bufsize=1)
        if stdin is not None:
            p.stdin.write(stdin)
            p.stdin.close()
        for line in p.stdout:
            lf.write(line)
            line = line.rstrip()
            if ui.VERBOSE:
                print("      " + line, flush=True)
            elif progress_prefix and line:
                ui.progress(f"{progress_prefix}: {line[:80]}")
        rc = p.wait()
    if rc != 0:
        tail = "\n".join(log.read_text().splitlines()[-5:])
        raise RuntimeError(f"command failed (exit {rc}); log {log}\n{tail}")
    return time.time() - t0
