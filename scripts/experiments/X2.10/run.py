#!/usr/bin/env python3
"""X2.10: calibrated GIUH time scale (`giuh_scale`, rust/cfe-core/src/giuh.rs) vs M4, kernel only.

Arms (both M4's objective and ranges from each t2m4 run's stage2.toml, surface form m, 500 iterations):
  M4r  the 13 CFE parameters (X3.17's reference arm)
  G    the 13 + giuh_scale in [0.25, 4] (log): GIUH time axis stretched, volume kept; 1.0 = C CFE

Wraps scripts/experiments/X3.17/pingpong.py (prep / run / pick); only the arm table changes, and prep appends
giuh_scale to arm G's [params.CFE].

    run.py prep --src '<runs>/t2m4-{gage}' --gages <list> --comp-from '<runs>/t2m4-{gage}/surface' --work <dir>
    run.py run  --work <dir> --kernel <cfe-calib with giuh_scale> --arms M4r,G --seeds 1,2,3 --threads 14
    run.py run  --work <dir> --kernel ... --arms M4r --seeds 4,5,6          (seed noise)
    run.py pick --work <dir> --arms M4r,G --seeds 1,2,3 ; run.py pick ... --arms M4r --seeds 4,5,6 --name M4rb
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "X3.17"))
import pingpong as p  # noqa: E402

GIUH = 'giuh_scale = [0.25, 4.0, "log"]'
for t in (p.ITERS, p.FREE, p.MASK):
    for k in ("PP", "PPc"):
        t.pop(k, None)
p.ITERS["G"], p.FREE["G"], p.MASK["G"] = [500], [None], [None]

_prep = p.prep


def prep(a):
    _prep(a)
    for gage in a.gages.split(","):
        cfg = Path(a.work) / gage / "config_G_p1.toml"
        text = cfg.read_text()
        if "giuh_scale" not in text:
            cfg.write_text(text.rstrip("\n") + "\n" + GIUH + "\n")


p.prep = prep
if __name__ == "__main__":
    sys.exit(p.main())
