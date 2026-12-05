"""Q0.9: how skewed is the hourly NWM target, and how often would the 1% median floor trigger?

usage: survey.py <main checkout> <scratch dir>
For every standard stage-2 bundle in runs/bundles (stage2_<gage>; the run7_* bundles carry other
target variants and the _10yr / stage2b-d bundles repeat the same catchments): per catchment, mean/median of the target over the last 17544 hours
(two water years; WY2020-21 for the 5-yr bundles), share of zero hours, Richards-Baker flashiness
index (sum |dQ| / sum Q). Read-only.
"""
import json
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

M, S = Path(sys.argv[1]), Path(sys.argv[2])
W = 17544
rows = []
for b in sorted((M / "runs" / "bundles").iterdir()):
    if not re.fullmatch(r"stage2_\d{8}", b.name):
        continue
    mf = b / "meta.json"
    if not mf.exists() or not (b / "series.f64").exists():
        continue
    meta = json.loads(mf.read_text())
    n, cats = meta["n_steps"], meta["catchments"]
    if not isinstance(cats, list) or n < W:
        continue
    ser = np.memmap(b / "series.f64", dtype="<f8", mode="r")
    if ser.size != len(cats) * 3 * n:
        continue
    ser = ser.reshape(len(cats), 3, n)
    for i, c in enumerate(cats):
        o = np.asarray(ser[i, 0, n - W:])
        md, mn = float(np.median(o)), float(o.mean())
        rows.append({"bundle": b.name, "cat_id": c["id"], "mean": mn, "median": md,
                     "median_over_mean": md / mn if mn > 0 else np.nan, "zero_hours": float((o <= 0).mean()),
                     "rb_flashiness": float(np.abs(np.diff(o)).sum() / o.sum()) if o.sum() > 0 else np.nan})
df = pd.DataFrame(rows)
df.to_csv(S / "survey_bundles.csv", index=False)
df["below_floor"] = ~(df["median"] > 0) | (df["median"] < 0.01 * df["mean"])
print(f"{df.bundle.nunique()} bundles, {len(df)} catchment rows")
print(f"below the 1% floor: {int(df.below_floor.sum())}; median exactly 0: {int((df['median'] <= 0).sum())}")
print(f"median/mean: min {df.median_over_mean.min():.4f}, 1% {df.median_over_mean.quantile(.01):.4f}, "
      f"median {df.median_over_mean.median():.3f}")
print(f"zero-hour share: max {df.zero_hours.max():.3f}")
print("per bundle (median over catchments):")
print(df.groupby("bundle")[["median_over_mean", "zero_hours", "rb_flashiness"]].median().round(3).to_string())
u = df.drop_duplicates("cat_id")
print(f"unique catchments: {len(u)}; below floor {int(u.below_floor.sum())}; "
      f"median/mean < 0.05: {int((u.median_over_mean < 0.05).sum())}; < 0.10: {int((u.median_over_mean < 0.10).sum())}")
print(u[u.median_over_mean < 0.05][["bundle", "cat_id", "mean", "median", "median_over_mean", "zero_hours", "rb_flashiness"]].to_string())
rk = lambda s: s.rank()
print(f"Spearman(RB flashiness, mean/median) over unique catchments: {rk(u.rb_flashiness).corr(rk(1 / u.median_over_mean)):.3f}")
