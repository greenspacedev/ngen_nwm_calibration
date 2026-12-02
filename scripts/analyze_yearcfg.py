"""Analyze year_configs.py output: does calibrating on dry, wet or both kinds of years change skill in
the years a basin never saw?

usage: analyze_yearcfg.py results.csv --sweep sweep_basins_results.csv --out <folder>

Single-year KGE explodes in near-zero-flow years (Los Gatos WY2020: -138), so medians and paired
comparisons use bounded KGE, bKGE = KGE / (2 - KGE), in (-1, 1] (same as screening's ranking).
Comparisons between two configurations use only the years that are blind to both.

Writes:
  pairwise.csv   per pair of configurations and band: basins, median paired bKGE change on common
                 blind years, basins better / worse by > 0.05 bKGE
  direction.csv  blind-year bKGE by whether the blind year is drier than, wetter than or between the
                 calibration years (NWM volume rank), by band
  per_basin.csv  per basin and configuration: median bKGE over its blind years and over the two
                 middle-ranked years (blind to both dry and wet)
"""

import argparse
import itertools
from pathlib import Path

import pandas as pd

ARID = {"arid (snowmelt)", "arid (rain-fed)", "arid-like"}


def bkge(k):
    return k / (2 - k)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("results")
    ap.add_argument("--sweep", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    r = pd.read_csv(a.results, dtype={"gage": str})
    s = pd.read_csv(a.sweep, dtype={"gage": str}).set_index("gage")
    r["group"] = r.gage.map(s.group)
    r["band"] = r.group.map(lambda g: "arid" if g in ARID else "non-arid")
    r["bad_subset"] = r.gage.map(s.bad_subset).fillna(False).astype(bool)
    r["b"] = bkge(r.kge)

    # mixed resolves to WY2018-19 (= std) in most basins: keep it only where it differs
    cal = r.drop_duplicates(["gage", "config"]).set_index(["gage", "config"]).cal_years
    same = [g for g in r.gage.unique() if ("mixed" in cal[g]) and cal[g]["mixed"] == cal[g]["std"]]
    r = r[~((r.config == "mixed") & r.gage.isin(same))]

    rows = []
    for sub_name, sub in [("all basins", r), ("valid subsets", r[~r.bad_subset])]:
        for c1, c2 in itertools.combinations(["dry", "wet", "mixed", "std"], 2):
            per = []
            for g, d in sub.groupby("gage"):
                x = d[(d.config == c1) & (d.role == "blind")].set_index("wy").b
                y = d[(d.config == c2) & (d.role == "blind")].set_index("wy").b
                yrs = x.index.intersection(y.index)
                if len(yrs) == 0:
                    continue
                per.append({"gage": g, "band": d.band.iloc[0], "n_years": len(yrs),
                            "delta": float((x[yrs] - y[yrs]).median())})
            if not per:
                continue
            p = pd.DataFrame(per)
            for band, q in [("all", p)] + list(p.groupby("band")):
                rows.append({"subset": sub_name, "variant": c1, "vs": c2, "band": band, "basins": len(q),
                             "years_per_basin": round(q.n_years.mean(), 1),
                             "median_delta_bkge": round(q.delta.median(), 3),
                             "better": int((q.delta > 0.05).sum()), "worse": int((q.delta < -0.05).sum())})
    pw = pd.DataFrame(rows)
    pw.to_csv(out / "pairwise.csv", index=False)

    # direction of transfer
    cr = r.groupby(["gage", "config"]).apply(
        lambda d: (d[d.role == "calib"].wet_rank.min(), d[d.role == "calib"].wet_rank.max()), include_groups=False)
    def direction(row):
        lo, hi = cr[(row.gage, row.config)]
        return "drier" if row.wet_rank < lo else "wetter" if row.wet_rank > hi else "between"
    bl = r[r.role == "blind"].copy()
    bl["direction"] = bl.apply(direction, axis=1)
    dr = (bl.groupby(["band", "direction"])
          .agg(cases=("b", "size"), median_bkge=("b", "median"), median_kge=("kge", "median"))
          .round(3).reset_index())
    dr.to_csv(out / "direction.csv", index=False)

    # per basin
    pb = []
    for (g, c), d in r.groupby(["gage", "config"]):
        mid = d[d.wet_rank.isin([2, 3])]
        pb.append({"gage": g, "basin": s.basin.get(g), "band": d.band.iloc[0], "bad_subset": d.bad_subset.iloc[0],
                   "config": c, "cal_years": d.cal_years.iloc[0],
                   "calib_bkge": round(d[d.role == "calib"].b.median(), 3),
                   "blind_bkge": round(d[d.role == "blind"].b.median(), 3),
                   "middle_years_bkge": round(mid.b.median(), 3) if (mid.role == "blind").all() else None})
    pb = pd.DataFrame(pb)
    pb.to_csv(out / "per_basin.csv", index=False)

    pd.set_option("display.width", 200)
    print(pw.to_string(index=False))
    print(dr.to_string(index=False))
    print(pb.pivot(index=["gage", "basin", "band"], columns="config", values="blind_bkge").to_string())


if __name__ == "__main__":
    main()
