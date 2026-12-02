"""Summarise the bucket/surface split (qc_components.py output) across the sweep basins and relate
it to held-out KGE of the calibrated runs.

Usage: python scripts/qc_sweep_summary.py <components_dir> <results_variant_dir> <out_dir>
   components_dir: <basin>_WY2017-2021.components.csv per basin
   results_variant_dir: sweep-<gage>/eval_per_catchment.csv per basin (variant, window, cat_id, kge)
Writes per_catchment.csv (all basins) and per_basin.csv; prints the headline numbers.
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import spearmanr


def main():
    comp_dir, res_dir, out = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    for f in sorted(comp_dir.glob("*.components.csv")):
        gage = f.name.split("_")[0].removeprefix("gage-")
        c = pd.read_csv(f)
        c["basin"] = gage
        ev = res_dir / f"sweep-{gage}" / "eval_per_catchment.csv"
        if ev.exists():
            e = pd.read_csv(ev)
            e = e[e.window == "valid"]
            k = e.pivot_table(index="cat_id", columns="variant", values="kge")
            cal = [v for v in k.columns if not v.startswith("baseline")]
            if cal:
                c = c.merge(k[cal[0]].rename("kge_valid"), left_on="cat_id", right_index=True, how="left")
        rows.append(c)
    a = pd.concat(rows, ignore_index=True)
    a["sfc_share"] = a.sfc_mm / (a.sfc_mm + a.bkt_mm)
    a["sfc_vs_basin"] = a.sfc_mm / a.groupby("basin").sfc_mm.transform("median")
    a["bucket_off"] = (a.bucket_ratio < 0.5) | (a.bucket_ratio > 2)
    a.to_csv(out / "per_catchment.csv", index=False)

    def basin(g):
        w = g.area_km2
        return pd.Series({
            "cats": len(g),
            "bucket_ratio_med": g.bucket_ratio.median(),
            "bucket_ratio_basin": (g.bkt_mm * w).sum() / (g.ugdrnoff_mm_yr * w).sum(),
            "bucket_off_frac": g.bucket_off.mean(),
            "sfc_share_basin": (g.sfc_mm * w).sum() / ((g.sfc_mm + g.bkt_mm) * w).sum(),
            "sfc_cv": g.sfc_mm.std() / g.sfc_mm.mean() if g.sfc_mm.mean() > 0 else np.nan,
            "bkt_cv": g.bkt_mm.std() / g.bkt_mm.mean() if g.bkt_mm.mean() > 0 else np.nan,
            "sfc_near_zero_frac": (g.sfc_vs_basin < 0.1).mean(),
            "flag_frac": g.flag.mean(),
            "flag_budget_frac": g.flag_budget.mean(),
            "kge_valid_med": g.kge_valid.median() if "kge_valid" in g else np.nan,
        })
    b = a.groupby("basin").apply(basin)
    b.round(3).to_csv(out / "per_basin.csv")

    print(f"{len(b)} basins, {len(a)} catchments")
    print("bucket/grid ratio, basin medians: median %.2f, range %.2f-%.2f" %
          (b.bucket_ratio_med.median(), b.bucket_ratio_med.min(), b.bucket_ratio_med.max()))
    print("catchments with bucket ratio outside 0.5-2: %.1f%%" % (100 * a.bucket_off.mean()))
    print("surface CV median %.2f vs bucket CV median %.2f" % (b.sfc_cv.median(), b.bkt_cv.median()))
    print("surface share of target, basin median %.2f (range %.2f-%.2f)" %
          (b.sfc_share_basin.median(), b.sfc_share_basin.min(), b.sfc_share_basin.max()))
    for col in ["sfc_share_basin", "sfc_cv", "bucket_off_frac"]:
        for tgt in ["flag_budget_frac", "flag_frac", "kge_valid_med"]:
            m = b[[col, tgt]].dropna()
            r, p = spearmanr(m[col], m[tgt])
            print(f"  basins: {col} vs {tgt}: Spearman {r:+.2f} (p {p:.3f}, n {len(m)})")
    if "kge_valid" in a:
        m = a.dropna(subset=["kge_valid", "sfc_vs_basin", "bucket_ratio"])
        for col in ["sfc_share", "sfc_vs_basin", "bucket_ratio"]:
            r, p = spearmanr(m[col], m.kge_valid)
            print(f"  catchments: {col} vs held-out KGE: Spearman {r:+.2f} (n {len(m)})")
        q = pd.qcut(m.sfc_share, 4, labels=["sfc share Q1", "Q2", "Q3", "Q4"])
        print(m.groupby(q, observed=True).kge_valid.median().round(2).to_string())


if __name__ == "__main__":
    main()
