"""X3.17 independent check of the masked objective and of parameter locking.

For one gage / arm / seed of pingpong.py's work dir: score phase 1's best (GW only, rest template) and phase 2's
merged best (phase 1 GW + phase 2 surface) with `cfe-calib score --catchment-series` over the calibration
window, recompute the phase objective in numpy from the hourly series and the mask (nMAE on the selected
hours over their mean, volume band w 1 tol 0.1, ET band w 1 tol 0.1 on the whole window), and compare it with
the `kge` column the kernel wrote. Only catchments whose cluster has no form m terms (lambda 0) are compared
(their kge column is exactly f_i).
    check_masked_objective.py <work> <gage> <kernel> <scratch out> [--arm PP] [--seed 1]
"""
import argparse
import json
import subprocess
from pathlib import Path

import numpy as np
import pandas as pd

ap = argparse.ArgumentParser()
ap.add_argument("work")
ap.add_argument("gage")
ap.add_argument("kernel")
ap.add_argument("out")
ap.add_argument("--arm", default="PP")
ap.add_argument("--seed", type=int, default=1)
a = ap.parse_args()
d = Path(a.work) / a.gage
out = Path(a.out)
out.mkdir(parents=True, exist_ok=True)
run = d / "runs" / f"{a.arm}_seed{a.seed}"
meta = json.loads((d / "bundle" / "meta.json").read_text())
mm = pd.read_csv(d / "inputs" / "member_m.csv").set_index("cat_id")["lambda"]
groups = pd.read_csv(d / "inputs" / "groups.csv").set_index("cat_id")["group"]
grouped = set(groups[groups.isin(groups[mm.reindex(groups.index).fillna(0) > 0])].index)


def band(x, ratio, w=1.0, tol=0.1):
    e = np.maximum(0.0, np.abs(ratio - 1.0) - tol)
    return 1.0 - np.sqrt((1.0 - x) ** 2 + (w * e) ** 2)


def check(phase: int, params: Path, select: str | None):
    tag = f"p{phase}"
    cmd = [a.kernel, "score", "--bundle", d / "bundle", "--config", run / tag / "config.toml", "--params", params,
           "--start", "2017-10-01", "--end", "2019-09-30 23:00", "--out", out / f"{tag}_score.csv",
           "--catchment-series", out / f"{tag}_series"]
    subprocess.run(list(map(str, cmd)), check=True, capture_output=True)
    sc = pd.read_csv(out / f"{tag}_score.csv").set_index("cat_id")
    h = json.loads((out / f"{tag}_series" / "series.json").read_text())
    ser = np.fromfile(out / f"{tag}_series" / "series.f32", "<f4").astype(float).reshape(len(h["catchments"]), 2, h["n_steps"])
    k0, k1 = h["k0"], h["k1"]
    cfg =(run / tag / "config.toml").read_text()
    mdir = [l.split("=", 1)[1].strip().strip('"') for l in cfg.splitlines() if l.startswith("hour_mask")]
    mask = None
    if mdir:
        mh = json.loads((Path(mdir[0]) / "baseflow_mask.json").read_text())
        mask = np.fromfile(Path(mdir[0]) / "baseflow_mask.u8", np.uint8).reshape(len(mh["catchments"]), mh["n_steps"])
        mrow = {c: i for i, c in enumerate(mh["catchments"])}
    flag = {"baseflow": 1, "event": 0}.get(select)
    kern = pd.read_csv(run / tag / "best_params.csv").set_index("cat_id")["kge"]
    rows = []
    for i, c in enumerate(h["catchments"]):
        if c in grouped:
            continue
        o, s = ser[i, 0], ser[i, 1]
        floor = 0.01 * o.mean()
        if mask is not None:
            sel = mask[mrow[c], k0:k1 + 1] == flag
            if sel.sum() < 200:
                sel[:] = True
            o, s = o[sel], s[sel]
        d_ = max(o.mean(), floor)
        f = 1.0 - np.abs(s - o).mean() / d_
        f = band(f, s.mean() / max(d_, o.mean()))
        f = band(f, sc.loc[c, "et_ratio_cfe"])
        rows.append((c, f, kern[c]))
    r = pd.DataFrame(rows, columns=["cat_id", "numpy", "kernel"])
    diff = (r.numpy - r.kernel).abs()
    print(f"{a.gage} {a.arm} seed {a.seed} {tag} ({select or 'all hours'}): {len(r)} catchments, max |numpy - kernel| = {diff.max():.2e}, "
          f"median kernel objective {r.kernel.median():.4f}")
    return diff.max()


p1 = run / "p1" / "best_params.csv"
check(1, p1, "baseflow" if a.arm == "PP" else None)
merged = d / "init" / f"{a.arm}_seed{a.seed}_p3.csv"
check(2, merged, "event" if a.arm == "PP" else None)
# the same phase 2 objective with GW at the template values instead of phase 1's (shows the lock matters)
bp2 = pd.read_csv(run / "p2" / "best_params.csv")
bp2[["cat_id"] + [c for c in bp2.columns if c.startswith("CFE.")]].to_csv(out / "p2_only.csv", index=False, float_format="%.17g")
print("  (control) phase 2 surface params with GW at the template instead of phase 1's best:")
check(2, out / "p2_only.csv", "event" if a.arm == "PP" else None)
