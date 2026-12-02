"""Compare variant_sweep.py variants with a control, basin by basin (paired), by basin group.

usage: compare_variants.py <variants folder> --control b1_control --split-file split.csv [--out table.csv]

Per variant and group: basins, median held-out KGE vs NWM (variant), median paired change vs the
control, basins improved / worse by more than 0.02, median CFE ET / NWM ET and its change. ET is
the guard: a flow gain that moves ET far from NWM is reported, not hidden.
"""

import argparse
from pathlib import Path

import pandas as pd

ARID = {"arid (snowmelt)", "arid (rain-fed)", "arid-like"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("--control", default="b1_control")
    ap.add_argument("--split-file", required=True)
    ap.add_argument("--out")
    a = ap.parse_args()
    root = Path(a.folder)
    split = pd.read_csv(a.split_file, dtype=str).set_index("gage")
    runs = {d.name: pd.read_csv(d / "summary.csv", dtype={"gage": str}).set_index("gage")
            for d in sorted(root.iterdir()) if (d / "summary.csv").exists()}
    ctl = runs[a.control]
    rows = []
    for name, v in runs.items():
        j = v.join(ctl, rsuffix="_c", how="inner").join(split[["group"]], how="left")
        j["band"] = j.group.map(lambda g: "arid" if g in ARID else "non-arid")
        j["d_valid"] = j.kge_valid - j.kge_valid_c
        j["d_calib"] = j.kge_calib - j.kge_calib_c
        j["d_et"] = j.et_ratio_valid - j.et_ratio_valid_c
        for label, g in [("all", j)] + list(j.groupby("band")) + list(j.groupby("group")):
            rows.append({"variant": name, "group": label, "basins": len(g),
                         "valid": round(g.kge_valid.median(), 3), "d_valid": round(g.d_valid.median(), 3),
                         "better": int((g.d_valid > 0.02).sum()), "worse": int((g.d_valid < -0.02).sum()),
                         "d_calib": round(g.d_calib.median(), 3),
                         "et_ratio": round(g.et_ratio_valid.median(), 3), "d_et": round(g.d_et.median(), 3)})
    t = pd.DataFrame(rows)
    if a.out:
        t.to_csv(a.out, index=False)
    pd.set_option("display.width", 200)
    for band in ("all", "non-arid", "arid"):
        print(f"\n== {band}")
        print(t[t.group == band].drop(columns="group").to_string(index=False))


if __name__ == "__main__":
    main()
