"""Exact NWM base-flow mask (baseflow-mask-1): an hour is base-flow dominant when NWM's qBucket is at least
THRESH of the T2 target (qSfcLatRunoff + qBucket) for that catchment. Headers copied from the Eckhardt masks
(same bundle, catchment order, windows); method/source/share/basin fields replaced."""
import json, sys
from pathlib import Path
import numpy as np
RAW, ECK, OUT, THRESH = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]), float(sys.argv[4])
def longest(m, k0, k1):
    best, s = (0, None, None), None
    for k in range(k0, k1 + 2):
        on = k <= k1 and m[k] == 1
        if on and s is None: s = k
        if not on and s is not None:
            if k - s > best[0]: best = (k - s, s, k - 1)
            s = None
    return best
for gd in sorted(RAW.iterdir()):
    g = gd.name; h = json.loads((ECK / g / "baseflow_mask.json").read_text())
    obs = np.load(gd / "obs.npy").astype(float); bk = np.load(gd / "bucket.npy").astype(float)
    assert obs.shape == (len(h["catchments"]), h["n_steps"])
    def mk(o, b):
        m = np.where(b >= THRESH * o, 1, 0).astype(np.uint8)
        m[~(np.isfinite(o) & (o > 0))] = 255
        return m
    M = mk(obs, bk); B = mk(obs.sum(0), bk.sum(0))
    od = OUT / g; od.mkdir(parents=True, exist_ok=True)
    M.tofile(od / "baseflow_mask.u8"); B.tofile(od / "basin_mask.u8")
    h["source"] = "nwm_split"; h["method"] = {"definition": "NWM qBucket / (qSfcLatRunoff + qBucket) >= threshold", "threshold": THRESH}
    for k in ("a", "a_segments", "bfi"): h.pop(k, None)
    h["share_flagged"] = {w: [round(float((M[i, k0:k1+1] == 1).mean()), 4) for i in range(len(M))] for w, (k0, k1) in h["windows"].items()}
    basin = {"longest": {}}
    for w, (k0, k1) in h["windows"].items():
        n, s, e = longest(B, k0, k1)
        basin["longest"][w] = {"start": s, "end": e, "hours": n}
    h["basin"] = basin
    (od / "baseflow_mask.json").write_text(json.dumps(h))
    print(g, "share base-flow (valid, median catchment):", np.median(h["share_flagged"]["valid"]))
