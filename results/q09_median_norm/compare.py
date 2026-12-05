"""Q0.9 check: median- vs mean-normalized errors on two bundles (uncalibrated, WY2020-21).

usage: compare.py <main checkout> <scratch dir>
Reads score_valid_<gage>.csv (from cfe-calib score) and, for an independent check, the NWM target
straight from the bundle's series.f64.
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

M, S = Path(sys.argv[1]), Path(sys.argv[2])
GAGES = {"02450250": "Sipsey AL (humid)", "10321590": "Susie Ck NV (arid)"}
K0, K1 = 26280, 43823  # 2019-10-01 00:00 .. 2021-09-30 23:00 from bundle start 2016-10-01 00:00
FLOOR = 0.01

rows = []
for g, name in GAGES.items():
    b = M / "runs" / "bundles" / f"stage2_{g}"
    meta = json.loads((b / "meta.json").read_text())
    n = meta["n_steps"]
    assert meta["start_time"] == "2016-10-01 00:00:00" and n == 43825
    ser = np.fromfile(b / "series.f64", dtype="<f8").reshape(len(meta["catchments"]), 3, n)
    sc = pd.read_csv(S / f"score_valid_{g}.csv").set_index("cat_id")
    for i, c in enumerate(meta["catchments"]):
        o = ser[i, 0, K0:K1 + 1]
        md, mn = float(np.median(o)), float(o.mean())
        r = sc.loc[c["id"]]
        rows.append({"gage": g, "basin": name, "cat_id": c["id"], "area_km2": c["area_km2"],
                     "obs_mean": mn, "obs_median": md, "mean_over_median": mn / md if md > 0 else np.inf,
                     "zero_hours": float((o <= 0).mean()),
                     "defined_py": bool(md > 0 and md >= FLOOR * mn),
                     **{k: r[k] for k in ("nmae", "nrmse", "nmae_med", "nrmse_med", "kge")}})
df = pd.DataFrame(rows)
df.to_csv(S / "per_catchment.csv", index=False)

# independent check: kernel NaN pattern == Python floor rule; where defined, nmae_med / nmae == mean / median
assert (df.nmae_med.notna() == df.defined_py).all(), "NaN pattern differs from the floor rule"
assert (df.nrmse_med.notna() == df.defined_py).all()
d = df[df.defined_py]
err1 = np.abs(d.nmae_med / d.nmae / d.mean_over_median - 1).max()
err2 = np.abs(d.nrmse_med / d.nrmse / d.mean_over_median - 1).max()
print(f"check: max rel. diff nmae_med/nmae vs mean/median {err1:.2e}; nrmse {err2:.2e}")

out = []
for g, name in GAGES.items():
    x = df[df.gage == g]
    y = x[x.defined_py]
    out.append({"basin": f"{name} {g}", "catchments": len(x), "undefined (NaN)": int((~x.defined_py).sum()),
                "median zero-flow share": x.zero_hours.median(),
                "median mean/median of NWM": x.mean_over_median.replace(np.inf, np.nan).median(),
                "nMAE": x.nmae.median(), "nMAE/med": y.nmae_med.median(),
                "nRMSE": x.nrmse.median(), "nRMSE/med": y.nrmse_med.median(),
                "nMAE (defined only)": y.nmae.median(),
                "share med > mean-norm": float((y.nmae_med > y.nmae).mean()) if len(y) else np.nan})
t = pd.DataFrame(out)
print(t.T.to_string())
t.to_csv(S / "basin_table.csv", index=False)

# ranking: does ordering by nMAE vs nMAE/med change, and is the change where the target is most skewed?
d = df[df.defined_py].copy()
d["rank_nmae"] = d.nmae.rank()
d["rank_med"] = d.nmae_med.rank()
d["rank_shift"] = d.rank_med - d.rank_nmae
rho = d[["nmae", "nmae_med"]].corr(method="spearman").iloc[0, 1]
rho_skew = d[["mean_over_median", "rank_shift"]].corr(method="spearman").iloc[0, 1]
print(f"pooled ({len(d)} defined catchments): Spearman(nMAE, nMAE/med) {rho:.3f}; "
      f"Spearman(mean/median, rank shift) {rho_skew:.3f}")
for g in GAGES:
    e = d[d.gage == g]
    if len(e) > 2:
        print(f"  {g}: Spearman(nMAE, nMAE/med) within basin {e[['nmae', 'nmae_med']].corr(method='spearman').iloc[0, 1]:.3f}")
print("mean/median range by basin:")
print(df.groupby("gage").mean_over_median.describe(percentiles=[.1, .5, .9]).to_string())
print("biggest rank movers:")
print(d.reindex(d.rank_shift.abs().sort_values(ascending=False).index)
      .head(8)[["gage", "cat_id", "mean_over_median", "zero_hours", "nmae", "nmae_med", "rank_nmae", "rank_med"]].to_string())
json.dump({"rho_nmae_vs_med": rho, "rho_skew_vs_rankshift": rho_skew, "n_defined": len(d), "max_rel_check": [err1, err2]},
          open(S / "ranks.json", "w"), indent=1, default=float)
