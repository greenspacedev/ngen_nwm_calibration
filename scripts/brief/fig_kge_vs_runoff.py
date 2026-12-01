"""Held-out catchment KGE vs NWM against the basin's NWM runoff ratio (runoff / precipitation), one
point per basin, colored and shaped by basin group. Shows the dryness gradient across classes: drier
basins calibrate worse even within a class (e.g. dry snow basins).

Colors: the dataviz reference palette's categorical slots in fixed order (documented as validated;
the validator couldn't run here, no node), with a distinct marker per group as secondary encoding.

usage: fig_kge_vs_runoff.py <results folder> --sweep-csv <basin list> --out results/brief/fig_kge_vs_runoff
"""

import argparse
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

sys.path.insert(0, str(Path(__file__).parent))
from collect import CLASS_ORDER, CLASS_SHORT, basins  # noqa: E402

SLOTS = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2"]  # reference order
MARKERS = ["o", "s", "D", "P", "^", "h", "X"]
FLOOR, MEAN_FLOW_KGE, INK2 = -1.0, 1 - 2 ** 0.5, "#666666"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("root")
    ap.add_argument("--sweep-csv")
    ap.add_argument("--exclude", nargs="*", default=[])
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    df = basins(Path(a.root), a.sweep_csv, set(a.exclude))
    df = df[~df.excluded]
    df.to_csv(a.out + ".csv", index=False)

    fig, ax = plt.subplots(figsize=(6.4, 4.2), dpi=200)
    ax.axhline(0, color="#cccccc", lw=0.8, zorder=0)
    ax.axhline(MEAN_FLOW_KGE, color="#999999", lw=0.8, ls=(0, (4, 3)), zorder=0)
    ax.annotate("mean-flow benchmark (−0.41)", (1.0, MEAN_FLOW_KGE), xycoords=("axes fraction", "data"),
                xytext=(-2, 3), textcoords="offset points", fontsize=6.5, color=INK2, ha="right", va="bottom")
    groups = [g for g in CLASS_ORDER if g in set(df.group)] + sorted(set(df.group) - set(CLASS_ORDER))
    for g in groups:
        i = CLASS_ORDER.index(g) if g in CLASS_ORDER else len(CLASS_ORDER) - 1  # fixed color per group
        d = df[df.group == g]
        y = d.kge_valid_after.to_numpy(float)
        lo = y < FLOOR
        ax.scatter(d.runoff_ratio[~lo], y[~lo], s=34, marker=MARKERS[i], color=SLOTS[i], edgecolors="white",
                   linewidths=0.8, zorder=3, label=f"{CLASS_SHORT.get(g, g)} ({len(d)})")
        if lo.any():  # off the axis: on the floor, value printed
            ax.scatter(d.runoff_ratio[lo], np.full(lo.sum(), FLOOR), s=34, marker="v", color=SLOTS[i],
                       edgecolors="white", linewidths=0.8, zorder=3)
    ax.set_xscale("log")
    ax.set_xlim(0.01, 1.0)
    ax.set_xticks([0.01, 0.02, 0.05, 0.1, 0.2, 0.5, 1.0], ["1%", "2%", "5%", "10%", "20%", "50%", "100%"])
    ax.set_ylim(FLOOR - 0.2, 1.02)
    ax.set_xlabel("NWM runoff / precipitation (basin, WY2017-21)", fontsize=8)
    ax.set_ylabel("catchment KGE vs NWM\n(held-out, median)", fontsize=8)
    ax.tick_params(labelsize=7.5, length=0)
    ax.grid(color="#eeeeee", lw=0.6, zorder=-1)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color("#cccccc")
    ax.scatter([], [], marker="v", s=30, color="white", edgecolors=INK2, linewidths=1, label="below −1 (off scale)")
    r = np.corrcoef(np.log(df.runoff_ratio), df.kge_valid_after.clip(lower=FLOOR))[0, 1]
    ax.annotate(f"r = {r:.2f} (log runoff ratio, KGE clipped at −1)", (0.02, 0.97), xycoords="axes fraction",
                fontsize=7, color=INK2, va="top")
    ax.legend(fontsize=7, frameon=False, loc="upper left", bbox_to_anchor=(1.01, 1.0), handletextpad=0.3)
    fig.savefig(a.out + ".png", bbox_inches="tight")
    fig.savefig(a.out + ".pdf", bbox_inches="tight")
    print(f"{a.out}.png/.pdf/.csv: {len(df)} basins")


if __name__ == "__main__":
    main()
