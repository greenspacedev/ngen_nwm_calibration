"""Daily vs hourly KGE against the USGS gage, held-out WY2020-21, by basin group.

Top: daily KGE vs USGS (same as panel B of fig_kge_by_class). Bottom: hourly KGE vs USGS (hourly mean of
USGS 15-min discharge), NWM's summed inflow (orange) and the calibrated model's (blue). Both series are
unrouted basin sums, so the gage sees each hour's water later than the sum does; hollow markers show the
hourly KGE after shifting the series by the lag (0-24 h, or up to 6 h earlier) that best correlates with
the gage, a rough upper bound on what routing would recover. Hourly scores come from usgs_hourly.py.

usage: fig_usgs_hourly.py <results folder> --sweep-csv <list> --hourly usgs_hourly.csv --out <prefix>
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
from collect import CLASS_SHORT, basins  # noqa: E402
from fig_kge_by_class import BLUE, FLOOR, INK, INK2, MEAN_FLOW_KGE, ORANGE, clipped  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("root")
    ap.add_argument("--sweep-csv")
    ap.add_argument("--hourly", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()

    df = basins(Path(a.root), a.sweep_csv)
    h = pd.read_csv(a.hourly, dtype={"gage": str})
    df = df.merge(h, on="gage", how="left")
    df = df[~df.excluded & ~df.bad_subset].reset_index(drop=True)  # no USGS comparison for these
    bad = df.outputs_match == False  # noqa: E712  saved outputs no longer match eval.json: don't plot
    for c in [c for c in df if c.startswith("hourly_")]:
        df.loc[bad, c] = np.nan
    df.to_csv(a.out + ".csv", index=False)

    xs, x, groups = [], 0.0, []
    for c, grp in df.groupby("group", sort=False):
        start = x
        for _ in range(len(grp)):
            xs.append(x)
            x += 1
        groups.append((c, start, x - 1, grp))
        x += 0.8
    X = np.array(xs)

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(max(6.5, 0.28 * len(df) + 2), 6.2), dpi=200, sharex=True,
                                   gridspec_kw={"hspace": 0.12})
    for ax in (ax1, ax2):
        ax.axhline(0, color="#cccccc", lw=0.8, zorder=0)
        ax.axhline(MEAN_FLOW_KGE, color="#999999", lw=0.8, ls=(0, (4, 3)), zorder=0)
        ax.annotate("mean-flow benchmark (−0.41)", (1.0, MEAN_FLOW_KGE), xycoords=("axes fraction", "data"),
                    xytext=(4, 0), textcoords="offset points", fontsize=6.5, color=INK2, va="center")
        ax.set_ylim(FLOOR - 0.22, 1.02)
        ax.set_yticks([-1, -0.5, 0, 0.5, 1])
        ax.tick_params(labelsize=7.5, length=0)
        ax.grid(axis="y", color="#eeeeee", lw=0.6, zorder=-1)
        for s in ("top", "right", "bottom"):
            ax.spines[s].set_visible(False)
        ax.spines["left"].set_color("#cccccc")

    clipped(ax1, X - 0.15, df.usgs_valid_nwm, ORANGE, 24, 3, "NWM inflow,\nbasin sum")
    clipped(ax1, X + 0.15, df.usgs_valid_after, BLUE, 24, 3, "calibrated NextGen,\nbasin sum")
    clipped(ax2, X - 0.15, df.hourly_nwm, ORANGE, 24, 3, "NWM inflow,\nbasin sum")
    clipped(ax2, X + 0.15, df.hourly_calibrated, BLUE, 24, 3, "calibrated NextGen,\nbasin sum")
    ax2.scatter(X - 0.15, df.hourly_nwm_at_lag.clip(lower=FLOOR), s=24, facecolors="none", edgecolors=ORANGE,
                lw=0.9, zorder=2)
    ax2.scatter([], [], s=24, facecolors="none", edgecolors=INK2, lw=0.9, label="hollow: best-fit\ntiming lag removed")
    ax2.scatter(X + 0.15, df.hourly_calibrated_at_lag.clip(lower=FLOOR), s=24, facecolors="none",
                edgecolors=BLUE, lw=0.9, zorder=2)

    for c, s, e, grp in groups:
        ax1.annotate(f"{CLASS_SHORT.get(c, c)}\n(n={len(grp)})", ((s + e) / 2, 1.04), ha="center", va="bottom",
                     fontsize=7.5, color=INK, annotation_clip=False, linespacing=1.0)
        for ax, cols in ((ax1, ("usgs_valid_nwm", "usgs_valid_after")), (ax2, ("hourly_nwm", "hourly_calibrated"))):
            for col, color, dx in ((cols[0], ORANGE, -0.15), (cols[1], BLUE, 0.15)):
                m = grp[col].median()
                if np.isfinite(m):  # group median: short tick in the series colour
                    ax.plot([s - 0.4 + dx, e + 0.4 + dx], [max(m, FLOOR)] * 2, color=color, lw=1.2, alpha=0.6, zorder=1)
    for c, s, e, grp in groups[1:]:
        for ax in (ax1, ax2):
            ax.axvline(s - 0.9, color="#e4e4e4", lw=0.8, zorder=0)
    ax1.set_ylabel("daily KGE vs USGS gage\n(held-out, unrouted)", fontsize=8)
    ax2.set_ylabel("hourly KGE vs USGS gage\n(held-out, unrouted)", fontsize=8)
    ax1.plot([], [], color=INK2, lw=1.2, alpha=0.6, label="group median")
    for ax in (ax1, ax2):
        ax.legend(loc="upper left", fontsize=7, frameon=False, handletextpad=0.2, bbox_to_anchor=(1.01, 1.0))
    ax2.set_xticks(X, df.basin, rotation=60, ha="right", fontsize=6.5)
    fig.suptitle("Held-out KGE vs USGS gages, daily (top) and hourly (bottom): NWM and calibrated NextGen",
                 fontsize=9.5, x=0.01, ha="left", y=1.0)
    fig.savefig(a.out + ".png", bbox_inches="tight")
    fig.savefig(a.out + ".pdf", bbox_inches="tight")
    print(f"{a.out}.png/.pdf/.csv: {len(df)} basins with a USGS comparison, {int(bad.sum())} dropped (outputs changed)")


if __name__ == "__main__":
    main()
