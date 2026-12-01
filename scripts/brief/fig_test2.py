"""Test 2 of the all-13 question: does a parsimonious set, screened at the all-13 optimum, keep the gain?

Three settings, same 500 x 3 search for the two new ones, same model evaluation (rerun_eval.py):
  sweep     ngencal's Morris screening before calibration (500 x 1, the brief's current results)
  all-13    all 13 CFE parameters, 500 x best of 3
  rescreen  parameters kept by sensitivity at the all-13 optimum (rescreen.py), 500 x best of 3

  test2_kge_by_basin.png   held-out KGE vs NWM per basin, three settings, + parameters kept
  test2_params_kept.png    % of basins keeping each parameter: Morris screen vs screen at the optimum
  test2_summary.png/.csv   group medians

usage: fig_test2.py <results> --sweep-csv <list> --eval-all13 <dir> --eval-rescreen <dir> --variant <synced
       all13 variant dir with selected.txt> --out <dir>
"""

import argparse
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

sys.path.insert(0, str(Path(__file__).parent))
from collect import CLASS_SHORT  # noqa: E402
from fig_kge_by_class import BLUE, FLOOR, GRAY, INK, MEAN_FLOW_KGE, clipped  # noqa: E402
from fig_variant import ARID, load, positions, style  # noqa: E402

GREEN = "#1a9e5f"
PARAMS = ["b", "satpsi", "satdk", "maxsmc", "refkdt", "slope", "max_gw_storage", "expon", "Cgw", "Klf", "Kn",
          "wltsmc", "alpha_fc"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("root")
    ap.add_argument("--sweep-csv")
    ap.add_argument("--eval-all13", required=True)
    ap.add_argument("--eval-rescreen", required=True)
    ap.add_argument("--variant", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    d13, _ = load(a.root, a.sweep_csv, a.eval_all13)
    drs, _ = load(a.root, a.sweep_csv, a.eval_rescreen)
    df = d13.merge(drs[["gage", "v_valid", "v_calib", "ud_variant", "uh_variant"]].rename(
        columns={"v_valid": "r_valid", "v_calib": "r_calib", "ud_variant": "ud_rescreen", "uh_variant": "uh_rescreen"}),
        on="gage", how="left")
    sel_old, sel_new = {}, {}
    for g in df.gage:
        f = Path(a.root) / f"sweep-{g}" / "screen" / "selected.txt"
        sel_old[g] = f.read_text().split() if f.exists() else PARAMS
        f = Path(a.variant) / g / "selected.txt"
        sel_new[g] = f.read_text().split() if f.exists() else []
    df["n_old"] = df.gage.map(lambda g: len(sel_old[g]))
    df["n_new"] = df.gage.map(lambda g: len(sel_new[g]))
    df.to_csv(out / "test2_per_basin.csv", index=False)

    # 1: per basin
    X, groups = positions(df)
    fig, (ax, axn) = plt.subplots(2, 1, figsize=(max(6.5, 0.28 * len(df) + 2), 5.4), dpi=200, sharex=True,
                                  gridspec_kw={"height_ratios": [3, 1], "hspace": 0.08})
    style(ax)
    clipped(ax, X - 0.2, df.s_valid, GRAY, 18, 2, "sweep: Morris screen, 500 x 1")
    clipped(ax, X, df.v_valid, BLUE, 22, 3, "all 13 parameters, 500 x 3")
    clipped(ax, X + 0.2, df.r_valid, GREEN, 22, 3, "screened at the optimum, 500 x 3")
    for c, s, e, grp in groups:
        for col, colr, dx in (("s_valid", GRAY, -0.2), ("v_valid", BLUE, 0), ("r_valid", GREEN, 0.2)):
            m = grp[col].median()
            ax.plot([s - 0.4 + dx, e + 0.4 + dx], [max(m, FLOOR)] * 2, color=colr, lw=1.2, alpha=0.7, zorder=1)
        ax.annotate(f"{grp.s_valid.median():.2f} / {grp.v_valid.median():.2f} / {grp.r_valid.median():.2f}",
                    ((s + e) / 2, 1.0), ha="center", va="bottom", fontsize=6, color=INK)
        ax.annotate(f"{CLASS_SHORT.get(c, c)}\n(n={len(grp)})", ((s + e) / 2, 1.12), ha="center", va="bottom",
                    fontsize=7.5, color=INK, annotation_clip=False, linespacing=1.0)
    ax.set_ylim(FLOOR - 0.22, 1.1)
    ax.set_yticks([-1, -0.5, 0, 0.5, 1])
    ax.set_ylabel("catchment KGE vs NWM\n(held-out, median)", fontsize=8)
    ax.legend(loc="upper left", fontsize=7, frameon=False, bbox_to_anchor=(1.01, 1.0))
    axn.bar(X - 0.2, df.n_old, width=0.38, color=GRAY, label="Morris screen")
    axn.bar(X + 0.2, df.n_new, width=0.38, color=GREEN, label="screen at optimum")
    axn.axhline(13, color=BLUE, lw=0.8, ls="--")
    axn.set_ylim(0, 14)
    axn.set_yticks([0, 5, 10, 13])
    axn.set_ylabel("parameters\ncalibrated", fontsize=8)
    axn.tick_params(labelsize=7, length=0)
    for s_ in ("top", "right"):
        axn.spines[s_].set_visible(False)
    axn.legend(loc="upper left", fontsize=7, frameon=False, bbox_to_anchor=(1.01, 1.0))
    for c, s, e, grp in groups[1:]:
        for a_ in (ax, axn):
            a_.axvline(s - 0.9, color="#e4e4e4", lw=0.8, zorder=0)
    axn.set_xticks(X, df.basin, rotation=60, ha="right", fontsize=6.5)
    fig.suptitle("Test 2: held-out KGE vs NWM with all 13 parameters vs a set screened at the calibrated optimum "
                 "(group medians: sweep / all-13 / rescreened)", fontsize=9.5, x=0.01, ha="left", y=1.0)
    fig.savefig(out / "test2_kge_by_basin.png", bbox_inches="tight")

    # 2: which parameters each screen keeps
    gorder = list(dict.fromkeys(df.group))
    mats = {}
    for name, sel in (("Morris screen\n(before calibration)", sel_old), ("screen at optimum", sel_new)):
        m = pd.DataFrame({p: df.gage.map(lambda g: p in sel[g]) for p in PARAMS}).assign(group=df.group.to_numpy())
        mats[name] = m.groupby("group")[PARAMS].mean().reindex(gorder)
    fig, axes = plt.subplots(1, 2, figsize=(9, 4.6), dpi=200, sharey=True)
    for ax, (name, m) in zip(axes, mats.items()):
        ax.imshow(m.T.to_numpy(), cmap="Greens", vmin=0, vmax=1, aspect="auto")
        for i, p in enumerate(PARAMS):
            for j, g in enumerate(gorder):
                v = m.loc[g, p]
                ax.text(j, i, f"{v:.0%}", ha="center", va="center", fontsize=6, color="white" if v > 0.6 else INK)
        ax.set_xticks(range(len(gorder)), [f"{CLASS_SHORT.get(g, g)}\n(n={int((df.group == g).sum())})" for g in gorder],
                      fontsize=6.5, rotation=30, ha="right")
        ax.set_title(name, fontsize=8.5, loc="left")
        ax.tick_params(length=0)
    axes[0].set_yticks(range(len(PARAMS)), PARAMS, fontsize=7.5)
    fig.suptitle("% of basins keeping each CFE parameter", fontsize=9.5, x=0.01, ha="left")
    fig.tight_layout()
    fig.savefig(out / "test2_params_kept.png", bbox_inches="tight")

    # 3: summary table
    def summ(d):
        return {"basins": len(d), "sweep": d.s_valid.median(), "all-13": d.v_valid.median(),
                "rescreened": d.r_valid.median(),
                "params kept (median)": f"{d.n_old.median():.0f} / 13 / {d.n_new.median():.0f}",
                ">= 0.5": f"{(d.s_valid >= 0.5).sum()} / {(d.v_valid >= 0.5).sum()} / {(d.r_valid >= 0.5).sum()}",
                "beat bench.": f"{(d.s_valid > MEAN_FLOW_KGE).sum()} / {(d.v_valid > MEAN_FLOW_KGE).sum()} / "
                               f"{(d.r_valid > MEAN_FLOW_KGE).sum()}",
                "rescreened within 0.02 of all-13": f"{((d.r_valid - d.v_valid) > -0.02).sum()}/{len(d)}",
                "calib yrs: all-13 / rescr.": f"{d.v_calib.median():.2f} / {d.r_calib.median():.2f}"}
    rows = {CLASS_SHORT.get(g, g): summ(d) for g, d in df.groupby("group", sort=False)}
    rows["non-arid"] = summ(df[~df.group.isin(ARID)])
    rows["arid + arid-like"] = summ(df[df.group.isin(ARID)])
    rows["all"] = summ(df)
    t = pd.DataFrame(rows).T
    t.to_csv(out / "test2_summary.csv")
    print(t.to_string())
    show = t.map(lambda v: f"{v:.2f}" if isinstance(v, float) else str(v))
    heads = ["basins", "KGE vs NWM\nsweep", "KGE vs NWM\nall-13", "KGE vs NWM\nrescreened",
             "params kept\nsweep / all / rescr.", ">= 0.5\nsweep / all / rescr.", "beat bench.\nsweep / all / rescr.",
             "rescreened within\n0.02 of all-13", "calib years\nall-13 / rescr."]
    fig, ax = plt.subplots(figsize=(13, 0.32 * len(show) + 1.2), dpi=200)
    ax.axis("off")
    tb = ax.table(cellText=show.values, rowLabels=show.index, colLabels=heads, loc="center", cellLoc="center",
                  colWidths=[0.05, 0.08, 0.08, 0.08, 0.12, 0.12, 0.12, 0.11, 0.1])
    tb.auto_set_font_size(False)
    tb.set_fontsize(7)
    tb.scale(1, 1.5)
    for (i, j), cell in tb.get_celld().items():
        cell.set_edgecolor("#dddddd")
        if i == 0:
            cell.set_height(cell.get_height() * 1.6)
            cell.set_text_props(weight="bold")
    ax.set_title("Test 2: held-out WY2020-21 medians over basins, catchment KGE vs NWM", fontsize=8.5, loc="left")
    fig.savefig(out / "test2_summary.png", bbox_inches="tight")


if __name__ == "__main__":
    main()
