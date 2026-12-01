"""Tables for the brief, from synced sweep runs (collect.py).

<out>_basins.csv/.md   one row per basin (T1)
<out>_classes.csv/.md  one row per basin group (page-1 summary)

KGE: held-out WY2020-21, median over QA-passing catchments, vs NWM inflow. USGS columns: daily KGE at
the gage of the unrouted basin sum (NWM inflow, and the calibrated model). Ephemeral basins (gage dry
>= 90% of days) are listed but left out of class medians.

usage: make_tables.py <results folder> --sweep-csv <basin list> --out results/brief/tables
"""

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from collect import CLASS_SHORT, basins  # noqa: E402

# Mean-flow benchmark (Knoben et al. 2019): a model that predicts the observed mean every step scores
# KGE = 1 - sqrt(2) = -0.41. The only principled fixed reference point for KGE; the goal vs NWM is 1.
MEAN_FLOW_KGE = 1 - 2 ** 0.5


def f2(x):
    return "" if x is None or (isinstance(x, float) and np.isnan(x)) else f"{x:.2f}"


def kge_txt(x):
    if x is None or (isinstance(x, float) and np.isnan(x)):
        return "n/a"
    return "< -10" if x < -10 else f"{x:.2f}"


def md(df: pd.DataFrame) -> str:
    cols = list(df.columns)
    lines = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    lines += ["| " + " | ".join(str(v) for v in r) + " |" for r in df.itertuples(index=False)]
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("root")
    ap.add_argument("--sweep-csv")
    ap.add_argument("--exclude", nargs="*", default=[])
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    b = basins(Path(a.root), a.sweep_csv, set(a.exclude))
    b.to_csv(a.out + "_basins_raw.csv", index=False)

    t = pd.DataFrame({
        "Group": b.group.map(lambda g: CLASS_SHORT.get(g, g)),
        "Basin": b.basin + " (" + b.gage + ")",
        "Catch. (scored)": b.catchments.astype(str) + " (" + b.scored.astype(str) + ")",
        "NWM runoff / P": b.runoff_ratio.map(lambda x: f"{x:.0%}"),
        "KGE vs NWM held-out, before -> after": [f"{kge_txt(x)} -> {kge_txt(y)}"
                                                 for x, y in zip(b.kge_valid_before, b.kge_valid_after)],
        "Calib. years after": b.kge_calib_after.map(kge_txt),
        "USGS daily: NWM": b.usgs_valid_nwm.map(kge_txt),
        "USGS daily: calibrated": b.usgs_valid_after.map(kge_txt),
        "USGS hourly: NWM": b.usgs_hourly_valid_nwm.map(kge_txt),
        "USGS hourly: calibrated": b.usgs_hourly_valid_after.map(kge_txt),
        "Subset / USGS area": b.area_ratio.map(lambda x: "" if np.isnan(x) else f"{x:.2f}"),
        "Note": np.where(b.ephemeral, "ephemeral gage: KGE undefined",
                         np.where(b.bad_subset, "subset area mismatch: no USGS comparison",
                                  np.where(b.group != b["class"], "classifier: " + b["class"], ""))),
    })
    t.to_csv(a.out + "_basins.csv", index=False)
    Path(a.out + "_basins.md").write_text(md(t))

    ok = b[~b.excluded]
    rows = []
    for g, grp in ok.groupby("group", sort=False):
        rows.append({
            "Group": CLASS_SHORT.get(g, g), "Basins": len(grp), "Catchments": int(grp.scored.sum()),
            "KGE vs NWM, median (range)":
                (f"{grp.kge_valid_after.median():.2f} ({grp.kge_valid_after.min():.2f} to {grp.kge_valid_after.max():.2f})" if len(grp) > 1 else f"{grp.kge_valid_after.median():.2f}"),
            "Beat benchmark": f"{(grp.kge_valid_after > MEAN_FLOW_KGE).sum()}/{len(grp)}",
            "NWM vs USGS hourly": kge_txt(grp.usgs_hourly_valid_nwm.median()),
            "Calibrated vs USGS hourly": kge_txt(grp.usgs_hourly_valid_after.median()),
        })
    c = pd.DataFrame(rows)
    eph = b[b.excluded]
    c.to_csv(a.out + "_classes.csv", index=False)
    note = ("" if eph.empty else "\nNot in medians (ephemeral gage): " +
            ", ".join(eph.basin) + "\n")
    Path(a.out + "_classes.md").write_text(md(c) + note)
    print(md(c) + note)


if __name__ == "__main__":
    main()
