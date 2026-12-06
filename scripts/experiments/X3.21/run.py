#!/usr/bin/env python3
"""X3.21: does a calibration window that reaches into the drier held-out era transfer better? (arid transfer)

Same held-out year for every arm (WY2021), contiguous calibration windows, M4, surface form m, 500 iterations:
  A   WY2018-19   (production window, bundle header unchanged; seeds 4-6 too: the seed noise)
  B   WY2019-20   (shifted one year into the drier era)
  C   WY2018-20   (three years)
No hour masks: with a mask, the ET band and form m's surface term would still see the held-out years.

`cfe-calib cluster` takes its calibration window from the bundle header (meta.json k0 / k1), so each arm has
its own work folder; `prep` rewrites the header there: score_start / score_end, k0 / k1, and per catchment
et_obs_mm (NWM ET over steps k0+1..k1) and p_win_mm (precipitation over k0..k1), as make_bundle.py and
make_variant_bundles.py do (et_obs_mm checked against the stored production value: equal to float32 precision).
Arm A keeps the header as is.

Wraps scripts/experiments/X3.17/pingpong.py. The arm (= window) comes from X321_ARM:
    X321_ARM=B run.py prep --src '<runs>/t2m4-{gage}' --gages ... --masks <any> --comp-from ... --work <root>/B
    X321_ARM=B run.py run  --work <root>/B --kernel ... --arms B --seeds 1,2,3 --threads 14
    X321_ARM=B run.py pick --work <root>/B --arms B --seeds 1,2,3
Score with scorecard `score --series --bundle-from <runs>/t2m4-{gage}` (fixed windows: series_valid = WY2020-21)
and evaluate WY2021 with analyze.py.
"""
import json
import os
import sys
from datetime import datetime
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "X3.17"))
import pingpong as p  # noqa: E402

WINDOWS = {"A": ("2017-10-01 00:00:00", "2019-09-30 23:00:00"), "B": ("2018-10-01 00:00:00", "2020-09-30 23:00:00"),
           "C": ("2017-10-01 00:00:00", "2020-09-30 23:00:00")}
ARM = os.environ.get("X321_ARM", "A")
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
    if ARM == "A":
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
