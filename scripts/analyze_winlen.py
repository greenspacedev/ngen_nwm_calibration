"""Calibration-window length (year_configs.py --configs y1819 y1920 y2021 y1820 y1921): does a third
calibration year help the year left out?

Pairs on the same blind year (bounded KGE, KGE / (2 - KGE), per basin median over QA catchments as
year_configs.py reports):
  WY2021 blind: 3 yr (y1820) vs 2 yr adjacent (y1920) and 2 yr further (y1819)
  WY2018 blind: 3 yr (y1921) vs 2 yr adjacent (y1920) and 2 yr further (y2021)

usage: analyze_winlen.py results.csv --split-file split.csv --out folder
"""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

ARID = {"arid (snowmelt)", "arid (rain-fed)", "arid-like"}
PAIRS = [  # (blind year, 3-yr config, 2-yr config, label)
    (2021, "y1820", "y1920", "3 yr vs 2 yr adjacent"),
    (2021, "y1820", "y1819", "3 yr vs 2 yr one year back"),
    (2018, "y1921", "y1920", "3 yr vs 2 yr adjacent"),
    (2018, "y1921", "y2021", "3 yr vs 2 yr one year on"),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("results")
    ap.add_argument("--split-file", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    r = pd.read_csv(a.results, dtype={"gage": str})
    sp = pd.read_csv(a.split_file, dtype=str).set_index("gage")
    r["band"] = np.where(r.gage.map(sp.group).isin(ARID), "arid", "non-arid")
    r["b"] = r.kge / (2 - r.kge)
    rows, per = [], []
    for y, c3, c2, label in PAIRS:
        x = r[(r.wy == y) & (r.config == c3)].set_index("gage")
        z = r[(r.wy == y) & (r.config == c2)].set_index("gage")
        j = x[["b", "band", "wet_rank"]].join(z[["b"]], rsuffix="_2", how="inner")
        j["d"] = j.b - j.b_2
        for g, row in j.iterrows():
            per.append({"gage": g, "blind_wy": y, "pair": f"{c3} vs {c2}", "band": row.band,
                        "blind_wet_rank": row.wet_rank, "bkge_3yr": round(row.b, 3), "bkge_2yr": round(row.b_2, 3),
                        "d": round(row.d, 3)})
        for band, g in [("all", j)] + list(j.groupby("band")):
            rows.append({"blind_wy": y, "pair": f"{c3} vs {c2}", "label": label, "band": band, "basins": len(g),
                         "median_d_bkge": round(g.d.median(), 3), "mean_d_bkge": round(g.d.mean(), 3),
                         "better": int((g.d > 0.05).sum()), "worse": int((g.d < -0.05).sum())})
    t = pd.DataFrame(rows)
    t.to_csv(out / "window_length.csv", index=False)
    pd.DataFrame(per).to_csv(out / "window_length_per_basin.csv", index=False)
    # held-out skill by calibration length, all configs, years blind to the config
    bl = r[~r.apply(lambda q: str(q.wy) in q.cal_years, axis=1)].copy()
    bl["n_years"] = bl.cal_years.str.count(r"\+") + 1
    s = bl.groupby(["band", "n_years"]).b.agg(["size", "median"]).round(3)
    s.to_csv(out / "blind_by_length.csv")
    pd.set_option("display.width", 200)
    print(t.to_string(index=False))
    print(s)


if __name__ == "__main__":
    main()
