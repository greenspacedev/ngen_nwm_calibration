"""Compare classify_v2 with ngencal's current classifier.

sweep mode: per basin, old class (classify.json), brief group, CAMELS proxy class, new group + modifiers +
confidence; and how well each grouping explains held-out catchment KGE vs NWM (share of KGE variance between
groups, eta^2, and the Kruskal-Wallis H statistic; QA-passing catchments, rank-based so outliers don't dominate).
vpu mode: catchment counts old vs new (cross-table), and where old "arid" catchments went.

usage:
  python scripts/classify_v2_compare.py sweep --v2 <dir>/sweep --results <results_variant> --sweep-csv <csv> --out <md>
  python scripts/classify_v2_compare.py vpu --v2 <dir>/vpu06 --old <runs/vpu06_mac/catchments.csv> --eval <eval_per_catchment.csv> --out <md>
"""

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent / "brief"))


def eta2(y, g):
    d = pd.DataFrame({"y": y, "g": g}).dropna()
    r = d.y.rank()
    tot = ((r - r.mean()) ** 2).sum()
    between = d.assign(r=r).groupby("g").r.agg(["size", "mean"])
    return float((between["size"] * (between["mean"] - r.mean()) ** 2).sum() / tot), d.g.nunique()


def sweep(a):
    from collect import basins, catchments
    old = basins(Path(a.results), a.sweep_csv).set_index("gage")
    s = pd.read_csv(a.sweep_csv, dtype={"gauge_id": str}).set_index("gauge_id")
    new = pd.read_csv(Path(a.v2) / "basins_v2.csv", dtype={"gage": str}).set_index("gage")
    t = old[["basin", "class", "group", "kge_valid_after", "excluded", "bad_subset"]].join(
        s[["camels_class"]]).join(new[["group", "modifiers", "zone", "snow", "seas", "ai", "fs", "nwm_rr",
                                       "bucket_share", "nwm_vs_climate", "agreement", "confidence",
                                       "margin_axis", "catchment_groups"]], rsuffix="_v2")
    t = t.rename(columns={"class": "old_class", "group": "brief_group", "group_v2": "v2_group"})
    t["changed"] = t.old_class != t.v2_group
    lines = ["# classify_v2 vs current classifier: sweep basins\n",
             f"{len(t)} basins; changed group: {int(t.changed.sum())}\n",
             t[["basin", "old_class", "brief_group", "camels_class", "v2_group", "modifiers", "confidence",
                "agreement", "zone", "ai", "fs", "nwm_rr", "bucket_share", "kge_valid_after"]]
             .round(2).to_markdown(), ""]
    # predictive power at catchment level (QA-passing, held-out, calibrated)
    c = catchments(Path(a.results))
    c = c[(c.window == "valid") & (c.variant != "baseline") & ~c.flag]
    cat = pd.read_csv(Path(a.v2) / "catchments_v2.csv", dtype={"gage": str}).set_index("divide_id")
    c["v2_cat_group"] = c.cat_id.map(cat.group)
    c["v2_basin_group"] = c.gage.map(new.group)
    c["v2_bucket_hi"] = c.cat_id.map(cat.bucket_share) > 0.6
    keep = ~c.gage.map(old.excluded).fillna(False)
    c = c[keep]
    lines += ["## How much of held-out KGE (vs NWM) each grouping explains\n",
              "eta^2 on ranks = share of the variance of KGE ranks that lies between groups (Kruskal-Wallis "
              "effect size). Catchment level, QA-passing, held-out WY2020-21, calibrated.\n",
              "| grouping | groups | eta^2 |", "|---|---|---|"]
    for name, g in (("current classifier, basin label", c["class"]), ("brief group (manual override)", c["group"]),
                    ("v2, basin label", c.v2_basin_group), ("v2, catchment label", c.v2_cat_group)):
        e, k = eta2(c.kge, g)
        lines.append(f"| {name} | {k} | {e:.3f} |")
    lines += ["", "Held-out KGE by v2 catchment group:\n",
              c.groupby("v2_cat_group").kge.agg(["size", "median"]).round(3).to_markdown(), ""]
    Path(a.out).write_text("\n".join(lines))
    t.to_csv(Path(a.out).with_suffix(".csv"))
    print("\n".join(lines))


def vpu(a):
    new = pd.read_csv(Path(a.v2) / "catchments_v2.csv").set_index("divide_id")
    old = pd.read_csv(a.old).set_index(a.old_id)
    j = new.join(old[[a.old_class]].rename(columns={a.old_class: "old_class"}), how="inner")
    x = pd.crosstab(j.old_class, j.group, margins=True)
    lines = ["# classify_v2 vs current classifier: VPU 06 catchments\n", f"{len(j)} catchments\n",
             x.to_markdown(), ""]
    ar = j[j.old_class.astype(str).str.startswith("arid")]
    lines += [f"## The {len(ar)} catchments the current classifier called arid\n",
              ar.groupby("group").agg(n=("ai", "size"), ai=("ai", "median"), nwm_rr=("nwm_rr", "median"),
                                      fu_rr=("fu_rr", "median")).round(2).to_markdown(), ""]
    if a.eval:
        e = pd.read_csv(a.eval).set_index(a.old_id)
        j = j.join(e[[a.eval_col]], how="left")
        lines += ["## Held-out KGE (vs NWM) by v2 group\n",
                  j.groupby("group")[a.eval_col].agg(["size", "median"]).round(3).to_markdown(), ""]
        for name, g in (("current", j.old_class), ("v2", j.group)):
            e2, k = eta2(j[a.eval_col], g)
            lines.append(f"- eta^2 {name}: {e2:.3f} ({k} groups)")
    lines += ["", "Modifiers (share of catchments):\n"]
    mods = j.modifiers.fillna("").str.split(",").explode()
    lines.append((mods[mods != ""].value_counts() / len(j)).round(3).to_markdown())
    Path(a.out).write_text("\n".join(lines))
    print("\n".join(lines))


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    s = sp.add_parser("sweep")
    s.add_argument("--v2", required=True)
    s.add_argument("--results", required=True)
    s.add_argument("--sweep-csv", required=True)
    s.add_argument("--out", required=True)
    v = sp.add_parser("vpu")
    v.add_argument("--v2", required=True)
    v.add_argument("--old", required=True)
    v.add_argument("--old-id", default="cat_id")
    v.add_argument("--old-class", default="class")
    v.add_argument("--eval")
    v.add_argument("--eval-col", default="kge_valid")
    v.add_argument("--out", required=True)
    a = ap.parse_args()
    {"sweep": sweep, "vpu": vpu}[a.cmd](a)


if __name__ == "__main__":
    main()
