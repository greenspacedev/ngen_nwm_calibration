"""Paired comparison of variant_sweep.py variants against a control, with a seed noise floor.

usage: summarize_improvement.py <variants folder> --control b1_control --replicates b6_seed2 b6_seed3
           --split-file split.csv --target-check target_check_all.csv --out <folder>

Basin level (summary.csv medians, as compare_variants.py):
  d_valid      median over basins of (variant - control) held-out median catchment KGE vs NWM
  better/worse basins with a change > +0.02 / < -0.02
  beyond_noise basins whose change exceeds 2 x the basin's seed SD (control + replicates, same
               budget), signed: +n / -n
Catchment level (score_valid.csv per basin, QA-passing catchments only):
  cat_d_bkge   median over catchments of the paired change in bounded KGE, KGE / (2 - KGE)
  cat_better   share of catchments with a change > +0.05 bKGE (minus share < -0.05)
The replicate rows (control at another seed) ARE the noise floor: a variant whose numbers don't
exceed theirs has not been shown to differ from the control.

Writes <out>/basin_level.csv, <out>/catchment_level.csv, <out>/noise_by_basin.csv.
"""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

ARID = {"arid (snowmelt)", "arid (rain-fed)", "arid-like"}


def bk(k):
    return k / (2 - k)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("--control", default="b1_control")
    ap.add_argument("--replicates", nargs="*", default=[])
    ap.add_argument("--split-file", required=True)
    ap.add_argument("--target-check", required=True)
    ap.add_argument("--variants", nargs="*", help="only these (default: all with a summary.csv)")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    root = Path(a.folder)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    split = pd.read_csv(a.split_file, dtype=str).set_index("gage")
    band = lambda g: "arid" if split.group.get(g) in ARID else "non-arid"  # noqa: E731
    tc = pd.read_csv(a.target_check, dtype={"gage": str})
    bad = set(zip(tc.gage, tc.divide_id.where(tc.flag)))

    names = a.variants or sorted(d.name for d in root.iterdir() if (d / "summary.csv").exists())
    for must in [a.control] + a.replicates:
        if must not in names:
            names.append(must)
    summ = {n: pd.read_csv(root / n / "summary.csv", dtype={"gage": str}).set_index("gage") for n in names
            if (root / n / "summary.csv").exists()}
    ctl = summ[a.control]

    # noise per basin: SD of held-out median KGE over control + replicates
    reps = [summ[n].kge_valid.rename(n) for n in [a.control] + a.replicates if n in summ]
    noise = pd.concat(reps, axis=1)
    noise["sd"] = noise.std(axis=1, ddof=1)
    noise["band"] = noise.index.map(band)
    noise.round(4).to_csv(out / "noise_by_basin.csv")

    rows = []
    for n, v in summ.items():
        if n == a.control:
            continue
        j = v[["kge_valid", "kge_calib", "et_ratio_valid"]].join(
            ctl[["kge_valid", "kge_calib", "et_ratio_valid"]].add_suffix("_c"), how="inner")
        j["d"] = j.kge_valid - j.kge_valid_c
        j["dc"] = j.kge_calib - j.kge_calib_c
        j["sd"] = noise.sd.reindex(j.index)
        j["band"] = j.index.map(band)
        for label, g in [("all", j)] + list(j.groupby("band")):
            rows.append({"variant": n, "band": label, "basins": len(g),
                         "valid": round(g.kge_valid.median(), 3), "d_valid": round(g.d.median(), 3),
                         "mean_d_valid_bkge": round((bk(g.kge_valid) - bk(g.kge_valid_c)).mean(), 3),
                         "better": int((g.d > 0.02).sum()), "worse": int((g.d < -0.02).sum()),
                         "beyond_noise": f"+{int((g.d > 2 * g.sd).sum())}/-{int((g.d < -2 * g.sd).sum())}",
                         "d_calib": round(g.dc.median(), 3),
                         "d_et": round((g.et_ratio_valid - g.et_ratio_valid_c).median(), 3)})
    bl = pd.DataFrame(rows)
    bl.to_csv(out / "basin_level.csv", index=False)

    # catchment level
    def cat_scores(n):
        fr = []
        for f in (root / n).glob("*/score_valid.csv"):
            g = f.parent.name
            s = pd.read_csv(f)[["cat_id", "kge"]]
            s["gage"] = g
            fr.append(s)
        s = pd.concat(fr) if fr else pd.DataFrame(columns=["cat_id", "kge", "gage"])
        s = s[[(g, c) not in bad for g, c in zip(s.gage, s.cat_id)]]
        return s.set_index(["gage", "cat_id"]).kge

    c0 = cat_scores(a.control)
    crow = []
    for n in summ:
        if n == a.control:
            continue
        cv = cat_scores(n)
        j = pd.concat([cv.rename("v"), c0.rename("c")], axis=1, join="inner").dropna()
        j["d"] = bk(j.v) - bk(j.c)
        j["band"] = [band(g) for g in j.index.get_level_values(0)]
        for label, g in [("all", j)] + list(j.groupby("band")):
            crow.append({"variant": n, "band": label, "catchments": len(g),
                         "cat_d_bkge": round(g.d.median(), 4), "mean_d_bkge": round(g.d.mean(), 4),
                         "share_better": round((g.d > 0.05).mean(), 3), "share_worse": round((g.d < -0.05).mean(), 3)})
    cl = pd.DataFrame(crow)
    cl.to_csv(out / "catchment_level.csv", index=False)

    pd.set_option("display.width", 220)
    for b in ("all", "non-arid", "arid"):
        print(f"\n== {b}: basin level")
        print(bl[bl.band == b].drop(columns="band").to_string(index=False))
        print(f"== {b}: catchment level (QA-passing)")
        print(cl[cl.band == b].drop(columns="band").to_string(index=False))


if __name__ == "__main__":
    main()
