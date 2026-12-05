#!/usr/bin/env python3
"""X0.8: M4 plus a flashiness band (Q0.14) vs M4, kernel only, cluster path with surface form m.

Arms (each t2m4 run's stage2.toml, 500 iterations):
  M4r  M4 (X3.17's reference arm; X2.10's M4r runs on benchmac are reused for the comparison)
  F1   M4 + flash_weight 1, flash_tolerance 0.2   (rust/cfe-calib/src/flowmetric.rs)
  F3   M4 + flash_weight 3, flash_tolerance 0.2

The band penalizes |std(diff sim) / std(diff NWM) - 1| beyond the tolerance on the total-flow term, like the
volume band. Wraps scripts/experiments/X3.17/pingpong.py; commands as in X2.10's run.py.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "X3.17"))
import pingpong as p  # noqa: E402

ARMS = {"F1": {"flash_weight": 1.0, "flash_tolerance": 0.2}, "F3": {"flash_weight": 3.0, "flash_tolerance": 0.2}}
for t in (p.ITERS, p.FREE, p.MASK):
    for k in ("PP", "PPc"):
        t.pop(k, None)
for a in ARMS:
    p.ITERS[a], p.FREE[a], p.MASK[a] = [500], [None], [None]

_prep = p.prep


def prep(a):
    _prep(a)
    for gage in a.gages.split(","):
        for arm, keys in ARMS.items():
            cfg = Path(a.work) / gage / f"config_{arm}_p1.toml"
            text = cfg.read_text()
            if "flash_weight" not in text:
                extra = "".join(f"{k} = {v!r}\n" for k, v in keys.items())
                cfg.write_text(text.replace("\n[params.CFE]", extra + "\n[params.CFE]", 1))


p.prep = prep
if __name__ == "__main__":
    sys.exit(p.main())
