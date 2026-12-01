"""The two all-13 parameter tests on one figure, for the brief.

A (test 1, fig_identifiability.py): for each CFE parameter, the % of catchments where the data pin it
  down: across the equally good seeds (objective within 0.02 of the best) the value spreads < 0.1 of
  its range, and the seeds moved it > 0.1 from the shared DDS start point.
B (test 2, fig_test2.py): held-out median KGE vs NWM by basin group for three settings: Morris
  screening before calibration (500 x 1), all 13 parameters (500 x best of 3), and parameters
  re-screened at the all-13 optimum with the rest at their defaults (500 x best of 3).

usage: fig_param_tests.py --test1 test1_summary.csv --test2 test2_summary.csv --out <prefix>
"""

import argparse
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

sys.path.insert(0, str(Path(__file__).parent))
from fig_kge_by_class import BLUE, GRAY, INK, INK2, MEAN_FLOW_KGE  # noqa: E402

GREEN = "#1a9e5f"
FLOOR = -1.0
ROWS = ["snow", "mixed", "rain", "arid snowmelt", "arid-like", "arid rain-fed", None, "non-arid", "arid + arid-like"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--test1", required=True)
    ap.add_argument("--test2", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    t1 = pd.read_csv(a.test1, index_col=0).sort_values("pct_pinned_by_data")
    t2 = pd.read_csv(a.test2, index_col=0)

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10, 4.4), dpi=200, gridspec_kw={"width_ratios": [1, 1.35],
                                                                                  "wspace": 0.45})
    # A
    y = np.arange(len(t1))
    ax1.set_axisbelow(True)
    ax1.barh(y, 100 * t1.pct_pinned_by_data, color=BLUE, height=0.62)
    for yi, v in zip(y, t1.pct_pinned_by_data):
        ax1.text(100 * v + 1, yi, f"{v:.0%}", va="center", fontsize=7, color=INK)
    ax1.set_yticks(y, t1.index, fontsize=7.5)
    ax1.set_xlim(0, 50)
    ax1.set_xticks([0, 10, 20, 30, 40, 50], ["0%", "10%", "20%", "30%", "40%", "50%"])
    ax1.set_xlabel("catchments where the data pin the parameter", fontsize=8)
    ax1.set_title("A. Identifiability across 3 independent searches", fontsize=9, loc="left", color=INK)

    # B
    rows = [r for r in ROWS if r is None or r in t2.index]
    ys, labels, yy = [], [], 0.0
    for r in rows:
        if r is None:
            yy += 0.6
            continue
        ys.append(yy)
        labels.append(f"{r} ({int(t2.at[r, 'basins'])})")
        yy += 1
    ys = np.array(ys)
    keep = [r for r in rows if r is not None]
    ax2.axvline(0, color="#cccccc", lw=0.8, zorder=0)
    ax2.axvline(MEAN_FLOW_KGE, color="#999999", lw=0.8, ls=(0, (4, 3)), zorder=0)
    ax2.annotate("mean-flow benchmark", (MEAN_FLOW_KGE, ys.max() + 0.55), xytext=(3, 0), textcoords="offset points",
                 ha="left", va="center", fontsize=6.5, color=INK2)
    sets = [("sweep", GRAY, "Morris screening first, 500 x 1"), ("all-13", BLUE, "all 13 parameters, 500 x 3"),
            ("rescreened", GREEN, "re-screened at the optimum, 500 x 3")]
    for k, (col, c, lab) in enumerate(sets):
        v = t2.loc[keep, col].to_numpy(float)
        off = (k - 1) * 0.22
        lo = v < FLOOR
        ax2.scatter(v[~lo], ys[~lo] + off, s=26, color=c, edgecolors="white", linewidths=0.6, zorder=3, label=lab)
        ax2.scatter(np.full(lo.sum(), FLOOR), ys[lo] + off, s=26, marker="<", color=c, edgecolors="white",
                    linewidths=0.6, zorder=3)
        for yi, vi in zip(ys[lo] + off, v[lo]):
            ax2.annotate(f"{vi:.1f} (off scale)".replace("-", "−"), (FLOOR, yi), xytext=(6, 0),
                         textcoords="offset points", ha="left", va="center", fontsize=6.5, color=c)
    ax2.set_yticks(ys, labels, fontsize=7.5)
    ax2.set_ylim(ys.max() + 0.8, -0.5)
    ax2.set_xlim(FLOOR - 0.05, 1.0)
    ax2.set_xlabel("held-out KGE vs NWM (median over basins)", fontsize=8)
    ax2.set_title("B. Screening before vs after calibration", fontsize=9, loc="left", color=INK)
    fig.legend(*ax2.get_legend_handles_labels(), fontsize=7.5, frameon=False, loc="lower center",
               bbox_to_anchor=(0.5, -0.06), ncol=3)
    for ax in (ax1, ax2):
        ax.tick_params(length=0, labelsize=7.5)
        ax.grid(axis="x", color="#eeeeee", lw=0.6, zorder=-1)
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
        for s in ("left", "bottom"):
            ax.spines[s].set_color("#cccccc")

    fig.savefig(a.out + ".png", bbox_inches="tight")
    fig.savefig(a.out + ".pdf", bbox_inches="tight")
    print(f"{a.out}.png/.pdf")


if __name__ == "__main__":
    main()
