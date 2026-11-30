"""Run many calibrate.py configs in parallel, longest first, then score each with eval_native.py.

    CAL_NATIVE_ENGINE=$HOME/cal/engine python scripts/run_queue.py --slots 16 --prefix run1_ config/run1/*.toml

Each config runs as runs/<prefix><config stem> with its log in runs/<prefix>logs/. Restartable:
a run with eval_native.csv is skipped, a run folder with state.npz is resumed. Cost order is
iterations x catchments (CFE .ini files in the basin). Progress: runs/<prefix>logs/queue.log.
"""
import argparse
import subprocess
import sys
import time
import tomllib
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def cost(cfg: Path) -> int:
    rc = tomllib.loads(cfg.read_text())["run"]
    n_cat = len(list((ROOT / rc["basin"] / "config" / "cat_config" / "CFE").glob("*.ini"))) or 1
    return rc["iterations"] * n_cat


def job(cfg: Path, prefix: str, logs: Path, say):
    name = prefix + cfg.stem
    run = ROOT / "runs" / name
    if (run / "eval_native.csv").exists():
        say(f"skip {name} (done)")
        return name, 0
    t0 = time.time()
    with open(logs / f"{cfg.stem}.log", "a") as lf:
        if not (run / "best_params.csv").exists():
            cmd = [sys.executable, "scripts/calibrate.py", str(cfg), "--name", name]
            if (run / "state.npz").exists():
                cmd.append("--resume")
            rc = subprocess.run(cmd, cwd=ROOT, stdout=lf, stderr=subprocess.STDOUT).returncode
            if rc != 0:
                say(f"FAIL {name} calibrate exit {rc}")
                return name, rc
        rc = subprocess.run([sys.executable, "scripts/eval_native.py", str(run)], cwd=ROOT,
                            stdout=lf, stderr=subprocess.STDOUT).returncode
    say(f"{'done' if rc == 0 else 'FAIL eval'} {name} in {(time.time() - t0) / 60:.1f} min")
    return name, rc


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("configs", nargs="+", type=Path)
    ap.add_argument("--slots", type=int, default=16)
    ap.add_argument("--prefix", default="")
    a = ap.parse_args()
    logs = ROOT / "runs" / f"{a.prefix}logs"
    logs.mkdir(parents=True, exist_ok=True)
    qlog = open(logs / "queue.log", "a")

    def say(s):
        line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {s}"
        print(line, flush=True)
        qlog.write(line + "\n")
        qlog.flush()

    cfgs = sorted((c.resolve() for c in a.configs), key=cost, reverse=True)
    say(f"queue: {len(cfgs)} configs, {a.slots} slots, total cost {sum(map(cost, cfgs)):,} catchment-iterations")
    fails = 0
    with ThreadPoolExecutor(a.slots) as ex:
        for f in as_completed([ex.submit(job, c, a.prefix, logs, say) for c in cfgs]):
            fails += f.result()[1] != 0
    say(f"queue finished: {len(cfgs) - fails} ok, {fails} failed")


if __name__ == "__main__":
    main()
