#!/usr/bin/env python3
"""X3.22 (Q3.14): calibration-window length on long bundles (method M4L: model from WY2011, held-out WY2020-21).

All arms share the bundle, spin-up and held-out years; only the calibration window changes:
  A2  WY2018-19   (production length and years; seeds 4-6 too: the seed noise)
  L4  WY2016-19   (4 years)
  L8  WY2012-19   (8 years; M4L's own window, bundle header unchanged)
Held-out WY2020-21 (scorecard's valid window), and WY2021 alone with analyze.py --from 2020-10-01.
X3.23 arms (B2 WY2019-20, C3 WY2018-20, L5 WY2016-20, L9 WY2012-20) overlap WY2020: evaluate them on WY2021 only.

Same mechanics as X3.21 (`scripts/experiments/X3.21/run.py`, whose header rewrite this reuses): arm from X322_ARM,
one work folder per arm.
"""
import json
import os
import sys
from datetime import datetime
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "X3.17"))
import pingpong as p  # noqa: E402

WINDOWS = {"A2": ("2017-10-01 00:00:00", "2019-09-30 23:00:00"), "L4": ("2015-10-01 00:00:00", "2019-09-30 23:00:00"),
           "L8": ("2011-10-01 00:00:00", "2019-09-30 23:00:00"),
           # X3.23 (WY2021 held out; evaluate with analyze.py --from 2020-10-01)
           "B2": ("2018-10-01 00:00:00", "2020-09-30 23:00:00"), "C3": ("2017-10-01 00:00:00", "2020-09-30 23:00:00"),
           "L5": ("2015-10-01 00:00:00", "2020-09-30 23:00:00"), "L9": ("2011-10-01 00:00:00", "2020-09-30 23:00:00")}
KEEP = "L8"  # the bundle's own window: header left as built
ARM = os.environ.get("X322_ARM", "A2")
assert ARM in WINDOWS, ARM
for t in (p.ITERS, p.FREE, p.MASK):
    t.clear()
p.ITERS[ARM], p.FREE[ARM], p.MASK[ARM] = [500], [None], [None]

_prep = p.prep


def step(meta: dict, t: str) -> int:
    t0 = datetime.fromisoformat(meta["start_time"])
    return int((datetime.fromisoformat(t) - t0).total_seconds() // 3600)


def prep(a):
    _prep(a)
    if ARM == KEEP:
        return
    s, e = WINDOWS[ARM]
    for gage in a.gages.split(","):
        d = Path(a.work) / gage
        mp = d / "bundle" / "meta.json"
        meta = json.loads(mp.read_text())
        n, cats = meta["n_steps"], meta["catchments"]
        k0, k1 = step(meta, s), step(meta, e)
        assert 0 < k0 < k1 < n, (k0, k1, n)
        ser = np.fromfile(d / "bundle" / "series.f64", "<f8").reshape(len(cats), 3, n)
        for i, c in enumerate(cats):
            c["et_obs_mm"] = repr(float(ser[i, 1, k0 + 1:k1 + 1].sum()))
            if "p_win_mm" in c:
                c["p_win_mm"] = repr(float(ser[i, 2, k0:k1 + 1].sum()))
        meta.update(score_start=s, score_end=e, k0=k0, k1=k1)
        mp.write_text(json.dumps(meta, indent=1))
        for cfg in d.glob(f"config_{ARM}_p*.toml"):
            lines = [f'score_start = "{s[:16]}"' if ln.startswith("score_start =") else
                     f'score_end = "{e[:16]}"' if ln.startswith("score_end =") else ln
                     for ln in cfg.read_text().split("\n")]
            cfg.write_text("\n".join(lines))
        print(f"{gage}: window {ARM} {s} .. {e} (k {k0}..{k1})")


p.prep = prep
if __name__ == "__main__":
    sys.exit(p.main())
