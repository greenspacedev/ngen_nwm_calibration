import os
import sys
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[2] / "scripts/experiments/X3.17"))
import pingpong as p
for arm in ("V05", "V3"):
    p.ITERS[arm] = [500]; p.FREE[arm] = [None]; p.MASK[arm] = [None]
sys.exit(p.main())
