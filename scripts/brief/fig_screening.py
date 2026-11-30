"""Screening heatmap for the brief: which CFE parameters the Morris screen ranks as important, per
basin, grouped by basin class.

Color = median mu* over the basin's catchments, scaled to the basin's top parameter (1 = most
influential). Number in each cell = the parameter's rank in that basin. Rows are ordered by median
rank across basins. Metric: hourly KGE vs the NWM target.

Inputs (either kind, mixed):
  --old  <gage>=<runs/screen_<gage> folder>   scripts/screen_morris.py output (2026-11 six-basin screens)
  --run  <ngencal run folder>                 has screen/sensitivity_summary.csv and classify.json
Classes come from ngencal's classifier (classify.json, or --classes JSON {gage: {"class": ...}}).

Writes <out>.png, <out>.pdf and <out>.csv (the long table behind the figure).
"""

import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap  # noqa: E402

CFE13 = ["satdk", "maxsmc", "b", "refkdt", "expon", "Cgw", "slope", "Kn", "satpsi", "max_gw_storage", "Klf",
         "wltsmc", "alpha_fc"]
CLASS_ORDER = ["snow", "mixed snow/rain", "rain", "flat/ag", "arid (snowmelt)", "arid (rain-fed)"]
CLASS_LABEL = {"snow": "snow", "mixed snow/rain": "mixed", "rain": "rain", "flat/ag": "flat/ag",
               "arid (snowmelt)": "arid\nsnowmelt", "arid (rain-fed)": "arid\nrain-fed"}
NAMES = {"02450250": "Sipsey Fk AL", "03180500": "Greenbrier WV", "04296000": "Black R VT",
         "05592050": "Robinson Ck IL", "10154200": "Provo R UT", "12020000": "Chehalis WA",
         "10321590": "Susie Ck NV", "10329500": "Martin Ck NV", "09512280": "Cave Ck AZ"}
# sequential blue ramp (dataviz reference palette, steps 100 -> 700); light end = near zero
BLUES = ["#f4f8fd", "#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"]


def load_summary(csv: Path, metric: str = "kge") -> pd.DataFrame:
    s = pd.read_csv(csv)
    s = s[(s.metric == metric) & s.param.str.startswith("CFE.")].copy()
    s["param"] = s.param.str.removeprefix("CFE.")
    s = s[s.param.isin(CFE13)]
    s["rank"] = s.median_mu_star.rank(ascending=False, method="min").astype(int)  # rank among the 13 CFE params
    s["rel"] = s.median_mu_star / s.median_mu_star.max()
    return s[["param", "median_mu_star", "rel", "rank"]]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--old", nargs="*", default=[], help="gage=folder of a screen_morris.py run")
    ap.add_argument("--run", nargs="*", default=[], help="ngencal run folders")
    ap.add_argument("--classes", help="JSON {gage: {class: ...}} for --old basins")
    ap.add_argument("--names", help="CSV with gauge_id, gauge_name (e.g. the sweep's basin list)")
    ap.add_argument("--title", default="Which CFE parameters the screening ranks as important")
    ap.add_argument("--note", default="")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()

    classes = json.loads(Path(a.classes).read_text()) if a.classes else {}
    names = dict(NAMES)
    if a.names:
        n = pd.read_csv(a.names, dtype={"gauge_id": str})
        for g, nm in zip(n.gauge_id, n.gauge_name):
            names.setdefault(g, short_name(nm))
    rows = []
    for item in a.old:
        g, folder = item.split("=", 1)
        s = load_summary(Path(folder) / "sensitivity_summary.csv")
        rows.append(s.assign(gage=g, cls=classes[g]["class"], source="six-basin screen"))
    for folder in map(Path, a.run):
        st = json.loads((folder / "state.json").read_text())
        g = st["gage"]
        c = json.loads((folder / "classify.json").read_text())["class"]
        s = load_summary(folder / "screen" / "sensitivity_summary.csv")
        rows.append(s.assign(gage=g, cls=c, source="ngencal"))
    df = pd.concat(rows, ignore_index=True)
    df["basin"] = df.gage.map(lambda g: names.get(g, g))
    df.to_csv(a.out + ".csv", index=False)

    # columns: basins grouped by class (class order fixed), within class by name
    basins = (df[["gage", "basin", "cls"]].drop_duplicates()
              .assign(k=lambda d: d.cls.map(lambda c: CLASS_ORDER.index(c) if c in CLASS_ORDER else 99))
              .sort_values(["k", "basin"]))
    order_p = df.groupby("param")["rank"].median().sort_values().index.tolist()
    rel = df.pivot(index="param", columns="gage", values="rel").loc[order_p, basins.gage]
    rank = df.pivot(index="param", columns="gage", values="rank").loc[order_p, basins.gage]

    nb, npar = len(basins), len(order_p)
    fig, ax = plt.subplots(figsize=(2.2 + 0.75 * nb, 1.9 + 0.32 * npar), dpi=200)
    cmap = LinearSegmentedColormap.from_list("blues", BLUES)
    im = ax.imshow(rel.to_numpy(float), cmap=cmap, vmin=0, vmax=1, aspect="auto")
    for i in range(npar):
        for j in range(nb):
            v, r = rel.iat[i, j], rank.iat[i, j]
            if np.isfinite(v):
                ax.text(j, i, f"{int(r)}", ha="center", va="center", fontsize=7,
                        color="white" if v > 0.55 else "#222222")
    ax.set_yticks(range(npar), order_p, fontsize=8)
    ax.set_xticks(range(nb), basins.basin, rotation=50, ha="right", fontsize=7.5)
    ax.tick_params(length=0)
    for s in ax.spines.values():
        s.set_visible(False)
    # 2px-style surface gaps between cells
    ax.set_xticks(np.arange(-.5, nb), minor=True)
    ax.set_yticks(np.arange(-.5, npar), minor=True)
    ax.grid(which="minor", color="white", linewidth=1.5)
    ax.tick_params(which="minor", length=0)
    # class bands above the grid
    start = 0
    for c, grp in basins.groupby("cls", sort=False):
        n = len(grp)
        ax.annotate(CLASS_LABEL.get(c, c), xy=((start + start + n - 1) / 2, -0.75), xycoords="data", ha="center", va="bottom",
                    fontsize=8, color="#222222", annotation_clip=False, linespacing=1.0)
        ax.plot([start - 0.4, start + n - 0.6], [-0.65, -0.65], color="#888888", lw=1, clip_on=False)
        if start:
            ax.axvline(start - 0.5, color="white", lw=4)
        start += n
    cb = fig.colorbar(im, ax=ax, fraction=0.035, pad=0.02)
    cb.set_label("influence on KGE vs NWM\n(median mu*, 1 = basin's top parameter)", fontsize=7)
    cb.ax.tick_params(labelsize=7)
    cb.outline.set_visible(False)
    ax.set_title(a.title, fontsize=10, loc="left", pad=34)
    if a.note:
        Path(a.out + ".caption.txt").write_text(a.note + "\n")  # caption goes in the brief, not the image
    fig.savefig(a.out + ".png", bbox_inches="tight")
    fig.savefig(a.out + ".pdf", bbox_inches="tight")
    print(f"{a.out}.png/.pdf/.csv: {nb} basins x {npar} parameters")


def short_name(n: str) -> str:
    """'LITTLE RIVER NEAR MARYVILLE, TN' -> 'Little River TN'."""
    n = n.replace(".", "")
    state = n.rsplit(",", 1)[-1].strip().split()[0][:2].upper() if "," in n else ""
    head = n.split(" NEAR ")[0].split(" NR ")[0].split(" AT ")[0].split(" AB ")[0].split(" BLW ")[0]
    head = head.split(" near ")[0].split(" nr ")[0].split(" at ")[0].split(" abv ")[0].split(" bl ")[0]
    return f"{head.title()} {state}".strip()


if __name__ == "__main__":
    main()
