"""X1.7 summary: parity and physics per arm, held-out window, means over seeds of medians.

    python scripts/x17_summary.py [runs/x17] [config/x17/x17.toml] > results/x17/summary.md
"""
import sys
import tomllib
from pathlib import Path

import numpy as np
import pandas as pd

R = Path(sys.argv[1] if len(sys.argv) > 1 else "runs/x17")
CFG = Path(sys.argv[2] if len(sys.argv) > 2 else "config/x17/x17.toml")
GAGES = {"02450250": "Sipsey AL", "03180500": "Greenbrier WV", "04296000": "Vermont", "05592050": "Illinois",
         "10154200": "Provo UT", "12020000": "Chehalis WA", "10321590": "Susie Ck NV"}
ARMS = {"c": "c: per catchment", "ml": "m, loose cut 0.05x/10x", "m": "m: flagged members only", "mt": "m, tight cut 0.2x/3x", "ac": "a+c: clusters around flagged", "w": "w: flagged 50/50", "a": "a: clusters everywhere"}
space = tomllib.loads(CFG.read_text())["params"]["CFE"]


def unit(col, v):
    lo, hi = space[col][0], space[col][1]
    if len(space[col]) > 2 and space[col][2] == "log":
        lo, hi, v = np.log10(lo), np.log10(hi), np.log10(v)
    return (v - lo) / (hi - lo)


def md(t):
    head = "| Arm | " + " | ".join(t.columns) + " |\n|---|" + "---|" * len(t.columns)
    body = ["| " + i + " | " + " | ".join("" if pd.isna(v) else f"{v:.3f}" for v in r) + " |" for i, r in zip(t.index, t.to_numpy())]
    return "\n".join([head] + body)


rows = []
for g, name in GAGES.items():
    info = pd.read_csv(R / f"in_{g}" / "groups.csv").set_index("cat_id")
    for arm in ARMS:
        for s in (1, 2, 3):
            d = R / f"{arm}_s{s}_{g}"
            sc = pd.read_csv(d / "scores_heldout.csv").set_index("cat_id").join(info[["sfc_rel", "flagged"]])
            gr = pd.read_csv(d / "groups_heldout.csv").set_index("group")
            bp = pd.read_csv(d / "best_params.csv").set_index("cat_id")
            u = pd.DataFrame({c: unit(c, bp[f"CFE.{c}"]) for c in space})
            atb = ((u < 0.02) | (u > 0.98)).mean(axis=1)
            starved = sc.sfc_rel < 0.1
            fl = sc.flagged
            rows.append(dict(
                basin=name, arm=arm, seed=s,
                cat_nmae=sc.nmae_total.median(), cat_kge=sc.kge_total.median(),
                cat_nmae_flag=sc.nmae_total[fl].median() if fl.any() else np.nan,
                cat_nmae_unflag=sc.nmae_total[~fl].median(),
                clu_nmae=gr.drop("basin").nmae_total.median(), clu_kge=gr.drop("basin").kge_total.median(),
                basin_nmae=gr.loc["basin", "nmae_total"], basin_vol=gr.loc["basin", "vol_total"],
                et=sc.et_ratio.median(), et_flag=sc.et_ratio[fl].median() if fl.any() else np.nan,
                bounds=atb.mean(), bounds_starved=atb[starved.values].mean() if starved.any() else np.nan,
                bounds_flag=atb[fl.values].mean() if fl.any() else np.nan,
            ))
df = pd.DataFrame(rows)
m = df.groupby(["basin", "arm"], sort=False).mean(numeric_only=True).drop(columns="seed")

print("# X1.7: grouped calibration of the surface part (held-out WY2020-21)\n")
print("7 run-3 basins x 4 arms x 3 seeds, M4 objective, 500 DDS its per catchment, Rust `cfe-calib cluster`.")
print("Means over seeds of medians. nMAE: lower is better (vs NWM qSfcLatRunoff + qBucket). Flagged = surface")
print("depth < 0.1x or > 5x the basin median. Bounds = share of the 13 params within 2% of a range limit.\n")
cols = {
    "cat_nmae": "Catchment nMAE (all)", "cat_nmae_flag": "Catchment nMAE (flagged)", "cat_nmae_unflag": "Catchment nMAE (unflagged)",
    "cat_kge": "Catchment KGE (all)", "clu_nmae": "Cluster nMAE", "basin_nmae": "Basin-sum nMAE", "basin_vol": "Basin-sum volume ratio",
    "et": "ET ratio (all)", "et_flag": "ET ratio (flagged)", "bounds": "Params at bounds (all)",
    "bounds_flag": "Params at bounds (flagged)", "bounds_starved": "Params at bounds (starved < 0.1x)",
}
nflag = {name: int(pd.read_csv(R / f"in_{g}" / "groups.csv").flagged.sum()) for g, name in GAGES.items()}
ncat = {name: len(pd.read_csv(R / f"in_{g}" / "groups.csv")) for g, name in GAGES.items()}
print("Flagged catchments: " + ", ".join(f"{b} {nflag[b]}/{ncat[b]}" for b in GAGES.values()) + "\n")
for k, title in cols.items():
    print(f"## {title}\n")
    t = m[k].unstack("basin")[list(GAGES.values())].loc[list(ARMS)]
    t.index = [ARMS[a] for a in t.index]
    t["median"] = t.median(axis=1)
    print(md(t) + "\n")
df.to_csv(R / "summary_rows.csv", index=False)
