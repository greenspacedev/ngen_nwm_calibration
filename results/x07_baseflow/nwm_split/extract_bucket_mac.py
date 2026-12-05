# Run on benchmac with the ngencal env: per gage, NWM qBucket share of the T2 target per catchment and hour.
import json, sys, ast
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path.home() / "cal/ngencal-t2/scripts"))
from calibrate import load_target
RUNS = Path.home() / "cal/ngencal/workspace/runs"
OUT = Path.home() / "cal/nwmsplit"; OUT.mkdir(exist_ok=True)
for g in sys.argv[1:]:
    b = RUNS / f"t2m4-{g}" / "bundle"
    meta = json.loads((b / "meta.json").read_text())
    cats = meta["catchments"]; cats = ast.literal_eval(cats) if isinstance(cats, str) else cats
    ids = [c["id"] for c in cats]; n = int(meta["n_steps"])
    idx = pd.date_range(meta["start_time"], periods=n, freq="h")
    obs = np.fromfile(b / "series.f64", np.float64).reshape(len(ids), 3, n)[:, 0, :]
    nwm = Path(meta["nwm_dir"])
    bucket = load_target(nwm, ids, idx, ("qBucket",)).T
    both = load_target(nwm, ids, idx).T
    od = OUT / g; od.mkdir(exist_ok=True)
    np.save(od / "bucket.npy", bucket.astype(np.float32)); np.save(od / "obs.npy", obs.astype(np.float32))
    ok = np.isfinite(obs) & np.isfinite(both)
    rel = np.nanmedian(np.abs(both[ok] - obs[ok]) / np.maximum(obs[ok], 1e-9))
    print(g, len(ids), "median |sfc+bucket - target|/target", round(float(rel), 5), flush=True)
