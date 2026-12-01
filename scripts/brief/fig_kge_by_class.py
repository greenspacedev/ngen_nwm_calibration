"""KGE by basin class for the brief.

Panel A: does calibration reproduce NWM? Held-out (WY2020-21) catchment KGE vs NWM inflow, median
over the basin's QA-passing catchments, before (gray) -> after (blue) calibration, one column per
basin, basins grouped by class. A black tick marks each class's median after calibration.
Panel B: is NWM itself a good reference? Daily KGE vs USGS at the gage, held-out years, for NWM's
catchment inflow summed over the basin (orange; the calibration target, unrouted) and the calibrated
model's catchment inflow summed the same way (blue). Unrouted daily sums: fine for these small basins,
not a routed comparison.

Values below the axis floor are drawn on the floor with a down arrow and their value.

usage: fig_kge_by_class.py <results folder> --out results/brief/fig_kge_by_class [--exclude 10329500]
"""

import argparse
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

sys.path.insert(0, str(Path(__file__).parent))
from collect import CLASS_SHORT, basins  # noqa: E402

BLUE, ORANGE, GRAY, INK, INK2 = "#257de0", "#f47230", "#9c9c9c", "#222222", "#666666"
FLOOR = -1.0
MEAN_FLOW_KGE = 1 - 2 ** 0.5


def clipped(ax, x, y, color, size, zorder, label=None, hollow=False, annotate=None):
    """Scatter with values below FLOOR drawn on the floor as down-triangles, value annotated
    (annotate: optional boolean mask of which clipped points get a value label)."""
    y = np.asarray(y, float)
    ok = np.isfinite(y)
    lo = ok & (y < FLOOR)
    hi = ok & ~lo
    kw = dict(s=size, zorder=zorder, linewidths=1.2)
    face = "white" if hollow else color
    ax.scatter(x[hi], y[hi], color=face, edgecolors=color if hollow else "white", label=label, **kw)
    ax.scatter(x[lo], np.full(lo.sum(), FLOOR), marker="v", color=face, edgecolors=color if hollow else "white",
               **kw)
    if annotate is False:  # off-scale values are left to the tables
        return
    lab = lo if annotate is None else lo & np.asarray(annotate, bool)
    for xi, yi in zip(x[lab], y[lab]):
        ax.annotate("≪ −1" if yi < -10 else f"{yi:.1f}", (xi, FLOOR), xytext=(0, -9), textcoords="offset points", ha="center",
                    va="top", fontsize=6, color=INK2)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("root")
    ap.add_argument("--sweep-csv", help="CAMELS basin list (gauge_id, gauge_name) for short names")
    ap.add_argument("--exclude", nargs="*", default=[])
    ap.add_argument("--usgs", choices=("daily", "hourly", "none"), default="daily",
                    help="panel B: daily or hourly KGE vs USGS (hourly: variant results, overlay_variant.py)")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()

    df = basins(Path(a.root), a.sweep_csv, set(a.exclude))
    df.to_csv(a.out + ".csv", index=False)
    eph, bad = df[df.ephemeral], df[df.bad_subset & ~df.ephemeral]  # bad subsets: no USGS points
    df = df[~df.excluded].reset_index(drop=True)
    notes = []
    if len(eph):
        notes.append("ephemeral gage (dry on >= 90% of days, KGE undefined): " + ", ".join(eph.basin))
    if len(bad):
        notes.append("no USGS comparison (subset area doesn't match the gage's drainage area): " +
                     ", ".join(f"{b} ({r:.2f}x)" for b, r in zip(bad.basin, bad.area_ratio)))
    Path(a.out + ".caption.txt").write_text(("Notes: " + "; ".join(notes) + "\n") if notes else "")
    # x positions: basins in class order, a gap between classes
    xs, x, groups = [], 0.0, []
    for c, grp in df.groupby("group", sort=False):
        start = x
        for _ in range(len(grp)):
            xs.append(x)
            x += 1
        groups.append((c, start, x - 1, grp))
        x += 1.3
    df["x"] = xs
    X = df.x.to_numpy()

    if a.usgs == "none":  # NWM panel only
        fig, ax1 = plt.subplots(1, 1, figsize=(10, 4.2), dpi=200)
        axes = (ax1,)
    else:
        fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(10, 6.4), dpi=200, sharex=True,
                                       gridspec_kw={"height_ratios": [1.15, 1], "hspace": 0.12})
        axes = (ax1, ax2)
    for ax in axes:
        ax.axhline(0, color="#cccccc", lw=0.8, zorder=0)
        # mean-flow benchmark (Knoben et al. 2019): KGE of predicting the reference's mean every step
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

    # A: before -> after
    for xi, b, f in zip(X, df.kge_valid_before, df.kge_valid_after):
        ax1.plot([xi, xi], [max(b, FLOOR), max(f, FLOOR)], color="#d0d0d0", lw=1.5, zorder=1,
                 solid_capstyle="round")
    # where both before and after are off the axis, label only the after value
    clipped(ax1, X, df.kge_valid_before, GRAY, 22, 2, "before calibration", annotate=False)
    clipped(ax1, X, df.kge_valid_after, BLUE, 30, 3, "after calibration", annotate=False)
    ax1.plot([], [], color=INK, lw=1.4, label="group median\n(value in header)")
    ax1.scatter([], [], marker="v", s=22, color="white", edgecolors=INK2, linewidths=1, label="below −1 (off scale)")
    for c, s, e, grp in groups:
        m = grp.kge_valid_after.median()
        ax1.plot([s - 0.35, e + 0.35], [max(m, FLOOR)] * 2, color=INK, lw=1.4, zorder=4)
        name = CLASS_SHORT.get(c, c)
        if len(grp) <= 4:  # narrow group: one word per line so neighbouring headers don't collide
            name = name.replace(" ", "\n")
        head = f"{name}\nn={len(grp)}\n" + ("" if len(grp) <= 4 else "median ") + f"{m:.2f}".replace("-", "−")
        ax1.annotate(head,
                     ((s + e) / 2, 1.06), xycoords=("data", "data"),
                     ha="center", va="bottom", fontsize=6.5, color=INK, annotation_clip=False, linespacing=1.1)
    ax1.set_ylabel("catchment KGE vs NWM\n(held-out, median)", fontsize=8)
    ax1.legend(loc="upper left", fontsize=7, frameon=False, handletextpad=0.2, bbox_to_anchor=(1.01, 1.0))

    # B: NWM vs USGS and calibrated vs USGS at the outlet
    ax2 = axes[-1]
    if a.usgs != "none":
        un, ua = (("usgs_hourly_valid_nwm", "usgs_hourly_valid_after") if a.usgs == "hourly"
                  else ("usgs_valid_nwm", "usgs_valid_after"))
        clipped(ax2, X - 0.15, df[un], ORANGE, 24, 3, "NWM inflow,\nbasin sum", annotate=False)
        clipped(ax2, X + 0.15, df[ua], BLUE, 24, 3, "calibrated NextGen,\nbasin sum", annotate=False)
        ax2.set_ylabel(f"{a.usgs} KGE vs USGS gage\n(held-out, unrouted)", fontsize=8)
        ax2.legend(loc="upper left", fontsize=7, frameon=False, handletextpad=0.2, bbox_to_anchor=(1.01, 1.0))
    ax2.set_xticks(X, df.basin, rotation=60, ha="right", fontsize=6.5)
    for c, s, e, grp in groups[1:]:
        for ax in axes:
            ax.axvline(s - 1.15, color="#e4e4e4", lw=0.8, zorder=0)

    fig.savefig(a.out + ".png", bbox_inches="tight")
    fig.savefig(a.out + ".pdf", bbox_inches="tight")
    print(f"{a.out}.png/.pdf/.csv: {len(df)} basins, classes " +
          ", ".join(f"{CLASS_SHORT.get(c, c)} {len(g)}" for c, s, e, g in groups))


if __name__ == "__main__":
    main()
