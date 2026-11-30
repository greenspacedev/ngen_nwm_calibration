"""Screening heatmap for the brief: which CFE parameters the Morris screen ranks as important, per
basin, grouped by basin class.

Rows are basins (grouped by class band, left), columns the 13 CFE parameters ordered by median rank.
Color = median mu* over the basin's catchments, scaled to the basin's top parameter (1 = most
influential). Number in each cell = the parameter's rank in that basin; gray italic = the screening
dropped it (ngencal runs only). Metric: hourly KGE vs the NWM target.

Inputs (any mix):
  --root <results folder>                     ngencal sweep runs (sync_sweep.sh), groups as in collect.py
  --run  <ngencal run folder> ...             single ngencal runs
  --old  <gage>=<runs/screen_<gage> folder>   scripts/screen_morris.py output (2026-11 six-basin screens),
                                              classes from --classes JSON {gage: {"class": ...}}

Writes <out>.png, <out>.pdf, <out>.csv (the long table behind the figure), <out>.caption.txt (--note).
"""

import argparse
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap  # noqa: E402

sys.path.insert(0, str(Path(__file__).parent))
from collect import CLASS_ORDER, CLASS_SHORT, GROUP_OVERRIDE, basins as basin_table, names as basin_names, run_dirs  # noqa: E402

CFE13 = ["satdk", "maxsmc", "b", "refkdt", "expon", "Cgw", "slope", "Kn", "satpsi", "max_gw_storage", "Klf",
         "wltsmc", "alpha_fc"]
# sequential blue ramp (dataviz reference palette, steps 100 -> 700); light end = near zero
BLUES = ["#f4f8fd", "#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"]
INK, INK2 = "#222222", "#888888"


def load_summary(csv: Path, metric: str = "kge") -> pd.DataFrame:
    s = pd.read_csv(csv)
    s = s[(s.metric == metric) & s.param.str.startswith("CFE.")].copy()
    s["param"] = s.param.str.removeprefix("CFE.")
    s = s[s.param.isin(CFE13)]
    s["rank"] = s.median_mu_star.rank(ascending=False, method="min").astype(int)  # rank among the 13 CFE params
    s["rel"] = s.median_mu_star / s.median_mu_star.max()
    return s[["param", "median_mu_star", "rel", "rank"]]


def from_run(folder: Path, st: dict) -> pd.DataFrame:
    g = st["gage"]
    c = json.loads((folder / "classify.json").read_text())["class"]
    s = load_summary(folder / "screen" / "sensitivity_summary.csv")
    kept = {p.removeprefix("CFE.") for p in st["steps"].get("screen", {}).get("selected", [])}
    return s.assign(gage=g, cls=c, group=GROUP_OVERRIDE.get(g, c), kept=s.param.isin(kept) if kept else True,
                    source="ngencal")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", help="folder of synced ngencal sweep runs")
    ap.add_argument("--run", nargs="*", default=[], help="ngencal run folders")
    ap.add_argument("--old", nargs="*", default=[], help="gage=folder of a screen_morris.py run")
    ap.add_argument("--classes", help="JSON {gage: {class: ...}} for --old basins")
    ap.add_argument("--names", help="CSV with gauge_id, gauge_name (e.g. the sweep's basin list)")
    ap.add_argument("--exclude", nargs="*", default=[])
    ap.add_argument("--title", default="Which CFE parameters the screening ranks as important")
    ap.add_argument("--note", default="")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()

    names = basin_names(Path(a.names) if a.names else None)
    classes = json.loads(Path(a.classes).read_text()) if a.classes else {}
    rows = []
    for item in a.old:
        g, folder = item.split("=", 1)
        c = classes[g]["class"]
        rows.append(load_summary(Path(folder) / "sensitivity_summary.csv")
                    .assign(gage=g, cls=c, group=GROUP_OVERRIDE.get(g, c), kept=True, source="six-basin screen"))
    for folder in map(Path, a.run):
        rows.append(from_run(folder, json.loads((folder / "state.json").read_text())))
    if a.root:
        # same exclusions as the other figures: ephemeral gages (screened against a near-zero target)
        # and subsets whose area doesn't match the gage's drainage area
        bt = basin_table(Path(a.root), Path(a.names) if a.names else None, set(a.exclude))
        skip = set(bt.gage[bt.excluded])
        for folder, st in run_dirs(Path(a.root), set(a.exclude)):
            if st["gage"] not in skip:
                rows.append(from_run(folder, st))
    df = pd.concat(rows, ignore_index=True)
    df["basin"] = df.gage.map(lambda g: names.get(g, g))
    df.to_csv(a.out + ".csv", index=False)

    basins = (df[["gage", "basin", "group"]].drop_duplicates()
              .assign(k=lambda d: d.group.map(lambda c: CLASS_ORDER.index(c) if c in CLASS_ORDER else 99))
              .sort_values(["k", "basin"]).reset_index(drop=True))
    order_p = df.groupby("param")["rank"].median().sort_values().index.tolist()
    piv = lambda col: df.pivot(index="gage", columns="param", values=col).loc[basins.gage, order_p]  # noqa: E731
    rel, rank, kept = piv("rel"), piv("rank"), piv("kept").astype(bool)

    nb, npar = len(basins), len(order_p)
    fig, ax = plt.subplots(figsize=(2.6 + 0.42 * npar, 1.4 + 0.22 * nb), dpi=200)
    cmap = LinearSegmentedColormap.from_list("blues", BLUES)
    im = ax.imshow(rel.to_numpy(float), cmap=cmap, vmin=0, vmax=1, aspect="auto")
    for i in range(nb):
        for j in range(npar):
            v, r, k = rel.iat[i, j], rank.iat[i, j], kept.iat[i, j]
            if np.isfinite(v):
                ax.text(j, i, f"{int(r)}", ha="center", va="center", fontsize=5.8,
                        color=("white" if v > 0.55 else INK) if k else INK2, style="normal" if k else "italic")
    ax.set_xticks(range(npar), order_p, rotation=50, ha="left", fontsize=7)
    ax.xaxis.tick_top()
    ax.set_yticks(range(nb), basins.basin, fontsize=6.3)
    ax.tick_params(length=0)
    for s in ax.spines.values():
        s.set_visible(False)
    ax.set_xticks(np.arange(-.5, npar), minor=True)
    ax.set_yticks(np.arange(-.5, nb), minor=True)
    ax.grid(which="minor", color="white", linewidth=1.0)
    ax.tick_params(which="minor", length=0)
    # class bands down the right side, white separators between groups
    start = 0
    for c, grp in basins.groupby("group", sort=False):
        n = len(grp)
        ax.plot([npar - 0.3, npar - 0.3], [start - 0.35, start + n - 0.65], color=INK2, lw=1, clip_on=False)
        ax.annotate(f"{CLASS_SHORT.get(c, c)} ({n})", xy=(npar - 0.1, (2 * start + n - 1) / 2), ha="left",
                    va="center", fontsize=7, color=INK, annotation_clip=False)
        if start:
            ax.axhline(start - 0.5, color="white", lw=3.5)
        start += n
    cb = fig.colorbar(im, ax=ax, fraction=0.03, pad=0.16, location="bottom", aspect=40)
    cb.set_label("influence on KGE vs NWM (median mu*, 1 = basin's top parameter); "
                 "number = rank in the basin, gray italic = dropped by screening", fontsize=6.5)
    cb.ax.tick_params(labelsize=6.5)
    cb.outline.set_visible(False)
    ax.set_title(a.title, fontsize=9.5, loc="left", pad=8)
    if a.note:
        Path(a.out + ".caption.txt").write_text(a.note + "\n")
    fig.savefig(a.out + ".png", bbox_inches="tight")
    fig.savefig(a.out + ".pdf", bbox_inches="tight")
    print(f"{a.out}.png/.pdf/.csv: {nb} basins x {npar} parameters")


if __name__ == "__main__":
    main()
