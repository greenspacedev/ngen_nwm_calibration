"""Calibrated CFE parameter values by basin group, for the brief.

One panel per CFE parameter. Within a panel, one column per basin group: every QA-passing
catchment's calibrated value (dots), with the group's median and interquartile range (bar). Values
are shown as the position in the calibration range (0 = lower bound, 1 = upper; log-scaled for
satdk and Cgw), with the range's real end values printed on the axis. Under each column: in how many
of the group's basins the screening kept the parameter (a parameter the screen drops isn't calibrated
and keeps its hydrofabric value, so it has no dots there).

usage: fig_params_by_class.py <results folder> --out results/brief/fig_params_by_class
"""

import argparse
import sys
import tomllib
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

sys.path.insert(0, str(Path(__file__).parent))
from collect import CLASS_SHORT, basins, run_dirs  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
BLUE, INK, INK2 = "#257de0", "#222222", "#666666"
ORDER = ["satdk", "maxsmc", "b", "refkdt", "wltsmc", "satpsi", "Kn", "slope", "Cgw", "expon", "Klf",
         "max_gw_storage", "alpha_fc"]


def ranges() -> dict:
    m = tomllib.loads((REPO / "ngencal" / "method_default.toml").read_text())
    out = {}
    for k, v in m["calibrate"]["params"]["CFE"].items():
        out[k] = (float(v[0]), float(v[1]), len(v) > 2 and v[2] == "log")
    return out


def unit(x, lo, hi, log):
    x = np.asarray(x, float)
    return (np.log10(x) - np.log10(lo)) / (np.log10(hi) - np.log10(lo)) if log else (x - lo) / (hi - lo)


def fmt(v):
    return f"{v:.0e}".replace("e-0", "e-") if (abs(v) < 0.01 and v != 0) else f"{v:g}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("root")
    ap.add_argument("--sweep-csv")
    ap.add_argument("--exclude", nargs="*", default=[])
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    root = Path(a.root)
    R = ranges()

    b = basins(root, a.sweep_csv, set(a.exclude)).set_index("gage")
    b = b[~b.excluded]
    rows = []
    for d, st in run_dirs(root, set(a.exclude)):
        g = st["gage"]
        if g not in b.index:
            continue
        p = pd.read_csv(d / "best_params.csv")
        tc = pd.read_csv(root / "_targets" / g / "target_check.csv").set_index("divide_id")["flag"]
        p = p[~p.cat_id.map(tc).fillna(True).astype(bool)]
        for col in [c for c in p.columns if c.startswith("CFE.")]:
            n = col[4:]
            rows.append(pd.DataFrame({"gage": g, "group": b.at[g, "group"], "param": n, "value": p[col].to_numpy()}))
    v = pd.concat(rows, ignore_index=True)
    v["u"] = [unit(x, *R[n]) for x, n in zip(v.value, v.param)]
    v.to_csv(a.out + ".csv", index=False)

    groups = list(dict.fromkeys(b.sort_values("group", key=lambda s: s.map(
        lambda c: list(CLASS_SHORT).index(c) if c in CLASS_SHORT else 99)).group))
    nb = b.groupby("group").size()
    sel = v.groupby(["param", "group"]).gage.nunique()

    all_kept = bool((sel == nb.reindex([g_ for _, g_ in sel.index]).to_numpy()).all()) and \
        len(sel) == len(ORDER) * len(groups)  # every basin calibrated every parameter: no k/n row
    ncol = 5
    nrow = int(np.ceil(len(ORDER) / ncol))
    fig, axs = plt.subplots(nrow, ncol, figsize=(1.55 * ncol + 0.6, 2.05 * nrow + 0.4), dpi=200, sharey=True)
    rng = np.random.default_rng(0)
    for ax, n in zip(axs.flat, ORDER):
        lo, hi, log = R[n]
        for i, gname in enumerate(groups):
            u = v[(v.param == n) & (v.group == gname)].u.to_numpy()
            if len(u):
                ax.scatter(i + rng.uniform(-0.22, 0.22, len(u)), u, s=3, color=BLUE, alpha=0.35, linewidths=0,
                           zorder=2)
                q1, med, q3 = np.percentile(u, [25, 50, 75])
                ax.plot([i, i], [q1, q3], color=INK, lw=2.2, zorder=3, solid_capstyle="round")
                ax.plot([i - 0.28, i + 0.28], [med, med], color=INK, lw=1.4, zorder=4)
            k = int(sel.get((n, gname), 0))
            if not all_kept:
                ax.text(i, -0.13, f"{k}/{nb[gname]}", ha="center", va="top", fontsize=5.5,
                        color=INK if k else "#aaaaaa")
        ax.set_title(n + (" (log)" if log else ""), fontsize=8, color=INK, pad=3)
        ax.set_ylim(-0.04, 1.04)
        ax.set_yticks([])
        ax.text(-0.75, 0, fmt(lo), fontsize=5.5, color=INK2, ha="right", va="center")
        ax.text(-0.75, 1, fmt(hi), fontsize=5.5, color=INK2, ha="right", va="center")
        ax.set_xlim(-0.6, len(groups) - 0.4)
        ax.set_xticks(range(len(groups)), [CLASS_SHORT.get(g_, g_) for g_ in groups], rotation=55, ha="right",
                      fontsize=6)
        ax.tick_params(length=0, labelsize=6, pad=2 if all_kept else 14)
        ax.tick_params(axis="y", pad=2)
        ax.grid(axis="y", color="#eeeeee", lw=0.5)
        for s in ax.spines.values():
            s.set_visible(False)
    for i, ax in enumerate(list(axs.flat)[:len(ORDER)]):  # group names only on each column's bottom panel
        if i + ncol < len(ORDER):
            ax.tick_params(labelbottom=False)
    for ax in list(axs.flat)[len(ORDER):]:
        ax.axis("off")
    last = list(axs.flat)[len(ORDER)]
    last.text(0, 0.95, "dots: calibrated value per catchment\nbar: median and interquartile range\n"
              "axis ends: the calibration range" + ("" if all_kept else "\nk/n under a column: basins in that\n"
                                                    "group whose screening kept it"),
              fontsize=6.5, color=INK2, va="top", transform=last.transAxes)
    fig.tight_layout()
    fig.savefig(a.out + ".png", bbox_inches="tight")
    fig.savefig(a.out + ".pdf", bbox_inches="tight")
    print(f"{a.out}.png/.pdf/.csv: {v.gage.nunique()} basins, {len(v)} catchment-parameter values")


if __name__ == "__main__":
    main()
