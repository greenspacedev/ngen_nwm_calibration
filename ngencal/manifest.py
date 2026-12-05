"""Run manifest: runs/<name>/manifest.json records what produced a run (docs/methodology.md §2):
code (git commit, uncommitted changes), method version (M1, M2, ... or custom), target version (T1, ...),
the benchmark sets the gage or VPU belongs to, the period, and the machine. Each invocation of the same
run is appended, so a run resumed on different code says so ("mixed_code")."""

import json
import platform
import socket
import subprocess
import sys
import tomllib
from datetime import datetime
from pathlib import Path

from .method import fingerprint, merge, DEFAULT

PKG = Path(__file__).resolve().parent
REPO = PKG.parent
METHODS = PKG / "methods"
BENCH = PKG / "benchmarks" / "sets.toml"


def git_info() -> dict:
    """Commit of the ngencal code being run, and whether tracked files differ from it."""
    def g(*a):
        return subprocess.run(["git", "-C", str(REPO), *a], capture_output=True, text=True, check=True).stdout.strip()
    try:
        commit = g("rev-parse", "HEAD")
    except (subprocess.CalledProcessError, FileNotFoundError):
        return {"commit": None, "note": "no git checkout (e.g. a git archive copy): code version unknown"}
    dirty = g("status", "--porcelain", "--untracked-files=no")
    info = {"commit": commit, "short": commit[:7], "branch": g("rev-parse", "--abbrev-ref", "HEAD"),
            "dirty": bool(dirty)}
    if dirty:
        info["dirty_files"] = [ln[3:] for ln in dirty.splitlines()][:50]
    try:
        info["pushed"] = bool(g("branch", "-r", "--contains", commit))
    except subprocess.CalledProcessError:
        info["pushed"] = False
    return info


def effective_method(method: dict, kind: str) -> dict:
    """The method as the run applies it: VPU mode has no stage 1 and no screening."""
    m = json.loads(json.dumps(method))
    if kind == "vpu":
        m.setdefault("snow", {})["enabled"] = False
        m.setdefault("screen", {})["enabled"] = False
    return m


def method_version(method: dict, kind: str) -> str:
    """Name of the methods/M*.toml whose merged method equals this run's effective method, else 'custom'.
    A VPU run matching a version except for stage 1 is named '<M> (no stage 1)'."""
    eff = effective_method(method, kind)
    base = tomllib.loads(DEFAULT.read_text())
    strip = lambda d: {k: v for k, v in d.items() if k != "snow"}
    for f in sorted(METHODS.glob("M*.toml")):
        v = merge(base, tomllib.loads(f.read_text()))
        if fingerprint(v) == fingerprint(eff):
            return f.stem
        # VPU mode can't screen, so only versions without screening can match; it never runs stage 1
        if kind == "vpu" and not v.get("screen", {}).get("enabled", True):
            if fingerprint(strip(v)) == fingerprint(strip(eff)):
                return f"{f.stem} (no stage 1)"
    return "custom"


def target_version(targets: str, orphans: bool = False, lakes: bool = False, surface: str = "catchment") -> str:
    """T1 = NWM qSfcLatRunoff + qBucket by COMID (docs/layers/L1_target.md); variants are named by what
    they add. T2 = T1 + orphans (D1.4) + lakes (D1.7) + surface form m (D1.6); D1.3 keeps plain NWM flow."""
    t = {"nwm": "T1", "k2": "T1+k2", "budget": "T1-budget-scaled", "clusters": "T1-clusters"}.get(targets, targets)
    if orphans and lakes and surface == "m" and t in ("T1", "T1+k2"):
        return t.replace("T1", "T2")  # T2 = T1 + D1.4 orphans + D1.7 lakes + D1.6 form m (frozen 2026-12-04)
    return t + ("+orphans" if orphans else "") + ("+lakes" if lakes else "") + ("+m" if surface == "m" else "")


def bench_sets(gid: str, kind: str) -> list[str]:
    if not BENCH.exists():
        return []
    sets = tomllib.loads(BENCH.read_text())
    key = "vpus" if kind == "vpu" else "gages"
    return [name for name, s in sets.items() if str(gid) in [str(x) for x in s.get(key, [])]]


def period_label(method: dict) -> str:
    p = method.get("period", {})
    wy = lambda d: int(d[:4]) + (1 if int(d[5:7]) >= 10 else 0)
    try:
        return (f"spin-up from {p['start'][:10]}, calibrate WY{wy(p['calib_start'])}-{wy(p['calib_end'])}, "
                f"held-out WY{wy(p['valid_start'])}-{wy(p['valid_end'])}")
    except (KeyError, ValueError):
        return "unknown"


def write(run, kind: str = "basin") -> dict:
    """Create or extend runs/<name>/manifest.json for this invocation; returns the manifest."""
    f = run.dir / "manifest.json"
    old = json.loads(f.read_text()) if f.exists() else {}
    code = git_info()
    T = target_version(getattr(run, "targets", "nwm"), getattr(run, "orphans", False), getattr(run, "lakes", False),
                       getattr(run, "surface", "catchment"))
    M = method_version(run.method, kind)
    B = bench_sets(run.gid, kind)
    inv = {"time": datetime.now().isoformat(timespec="seconds"), "code": code, "argv": sys.argv[1:],
           "host": socket.gethostname(), "platform": f"{platform.system()} {platform.machine()}",
           "python": platform.python_version(), "engine": getattr(run.engine, "kind", str(run.engine)),
           "threads": run.threads}
    invocations = old.get("invocations", []) + [inv]
    commits = {i["code"].get("commit") for i in invocations}
    man = {
        "run": run.name, "kind": kind, "id": str(run.gid),
        "tag": f"[{T} · {M} · {'/'.join(B) if B else 'no set'}]",
        "target": T, "method": M, "method_fingerprint": fingerprint(run.method), "bench": B,
        "period": period_label(run.method),
        "code": code,
        "mixed_code": len(commits) > 1 or any(i["code"].get("dirty") for i in invocations),
        "created": old.get("created", inv["time"]), "invocations": invocations,
    }
    f.write_text(json.dumps(man, indent=1) + "\n")
    return man
