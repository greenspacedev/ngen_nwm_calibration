"""Run 7: copy a Rust bundle with a different calibration window (arrays symlinked; meta.json gets
the new score_start/score_end, k0/k1 and window sums, as make_variant_bundles.py's swap variant).

    python scripts/rewindow_bundle.py <src bundle> <out bundle> <start> <end>
"""
import json, shutil, sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent))
from make_variant_bundles import load, window_sums  # noqa: E402

src, out, a, b = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], sys.argv[4]
m, noah, ser = load(src)
t0 = pd.Timestamp(m["start_time"])
m2 = json.loads(json.dumps(m))
m2.update(score_start=str(pd.Timestamp(a)), score_end=str(pd.Timestamp(b)),
          k0=int((pd.Timestamp(a) - t0) / pd.Timedelta("1h")), k1=int((pd.Timestamp(b) - t0) / pd.Timedelta("1h")))
if m2["k0"] < 0 or m2["k1"] >= m["n_steps"] or np.isnan(ser[:, 0, m2["k0"]:m2["k1"] + 1]).any():
    sys.exit("window not covered by the bundle")
window_sums(m2, ser)
if out.exists():
    shutil.rmtree(out)
out.mkdir(parents=True)
for f in ("noah.f64", "series.f64"):
    (out / f).symlink_to((src / f).resolve())
(out / "meta.json").write_text(json.dumps(m2, indent=1))
print(out, m2["score_start"], "..", m2["score_end"], f"steps {m2['k0']}..{m2['k1']}")
