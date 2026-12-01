"""Test 1 of the all-13 question: which CFE parameters do the data pin down?

Each catchment was calibrated with 3 independent DDS seeds. Among the seeds whose calibration objective
is within TOL of the best seed's (equally good fits), the spread of each parameter (max - min, in unit
space over its calibration range; log parameters in log space) says whether the data constrain it:
small spread = the same value every time; large spread = many values fit equally well (equifinality).
Reference: 3 uniform random draws spread 0.5 on average, 2 draws 0.33.

Optionally joins test 2's sensitivity at the optimum (rescreen.csv per basin) to show whether the
parameters that wander are the ones that don't matter.

usage: fig_identifiability.py <results> --sweep-csv <list> --variant <synced variant dir> --out <dir>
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
from collect import CLASS_SHORT, basins  # noqa: E402
from fig_kge_by_class import BLUE, INK, INK2  # noqa: E402

TOL = 0.02
CONSTRAINED = 0.1
MOVED = 0.1  # seeds' mean is this far (unit range) from the start point


def unit(v, r):
    lo, hi = r[0], r[1]
    if len(r) > 2 and r[2] == "log":
        return (np.log(v) - np.log(lo)) / (np.log(hi) - np.log(lo))
    return (v - lo) / (hi - lo)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("root")
    ap.add_argument("--sweep-csv")
    ap.add_argument("--variant", required=True)
    ap.add_argument("--start", required=True, help="CSV of DDS start points (history iteration 0): gage, cat_id, CFE.*")
    ap.add_argument("--rescreen", help="folder with <gage>/rescreen_per_catchment.csv (test 2)")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    b = basins(Path(a.root), a.sweep_csv)
    b = b[~b.excluded]
    st = pd.read_csv(a.start, dtype={"gage": str}).set_index("cat_id")
    rows = []
    for g, grp in zip(b.gage, b.group):
        d = Path(a.variant) / g
        rng = tomllib.loads((d / "config.toml").read_text())["params"]["CFE"]
        tc = pd.read_csv(Path(a.root) / "_targets" / g / "target_check.csv").set_index("divide_id")["flag"]
        seeds = pd.concat([pd.read_csv(d / f"seed{s}" / "best_params.csv").assign(seed=s) for s in (1, 2, 3)])
        seeds = seeds[~seeds.cat_id.map(tc).fillna(True).astype(bool)]
        for n, r in rng.items():
            seeds[f"u_{n}"] = unit(seeds[f"CFE.{n}"], r)
        for c, s in seeds.groupby("cat_id"):
            near = s[s.kge >= s.kge.max() - TOL]
            row = {"gage": g, "group": grp, "cat_id": c, "n_near": len(near), "obj_best": s.kge.max(),
                   "obj_spread": s.kge.max() - s.kge.min()}
            if len(near) >= 2:
                row |= {n: near[f"u_{n}"].max() - near[f"u_{n}"].min() for n in rng}
                # did the seeds leave the shared DDS start point? (all seeds start at the catchment's defaults)
                row |= {f"moved_{n}": abs(near[f"u_{n}"].mean() - float(np.clip(unit(st.loc[c, f"CFE.{n}"], r), 0, 1))) > MOVED
                        for n, r in rng.items()}
            rows.append(row)
    df = pd.DataFrame(rows)
    params = list(rng)
    df.to_csv(out / "test1_seed_spread_per_catchment.csv", index=False)
    ok = df[df.n_near >= 2]
    print(f"{len(df)} QA catchments; {len(ok)} ({len(ok) / len(df):.0%}) have >= 2 seeds within {TOL} of the best fit")

    med = ok[params].median().sort_values()
    order = list(med.index)
    pinned = pd.DataFrame({n: (ok[n] < CONSTRAINED) & ok[f"moved_{n}"].astype(bool) for n in params})
    stuck = pd.DataFrame({n: (ok[n] < CONSTRAINED) & ~ok[f"moved_{n}"].astype(bool) for n in params})
    frac = pinned.mean()
    by_group = pinned.assign(group=ok.group.to_numpy()).groupby("group")[params].mean()
    gorder = [g for g in b.group.unique() if g in by_group.index]
    by_group = by_group.reindex(gorder)
    summary = pd.DataFrame({"median_spread": med, "pct_pinned_by_data": frac.reindex(order),
                            "pct_agree_but_never_left_start": stuck.mean().reindex(order)})

    sens = None
    if a.rescreen:
        ss = []
        for g in b.gage:
            f = Path(a.rescreen) / g / "rescreen_per_catchment.csv"
            if f.exists():
                s = pd.read_csv(f)
                ss.append(s)
        if ss:
            s = pd.concat(ss).set_index("cat_id")
            s = s.loc[s.index.intersection(ok.cat_id)]
            sens = s[params].median().clip(lower=1e-4)  # floor for the log axis (Klf: exactly 0)
            summary["median_sensitivity_at_optimum"] = sens.reindex(order)
    summary.to_csv(out / "test1_summary.csv")
    print(summary.round(3).to_string())

    ncols = 3 if sens is not None else 2
    fig, axes = plt.subplots(1, ncols, figsize=(5.2 * ncols, 4.4), dpi=200,
                             gridspec_kw={"width_ratios": [1.3, 1.1] + ([1] if ncols == 3 else [])})
    ax = axes[0]
    data = [ok[n].dropna().to_numpy() for n in order]
    ax.boxplot(data, vert=False, positions=range(len(order)), widths=0.55, showfliers=False,
               medianprops=dict(color=INK), boxprops=dict(color=INK2), whiskerprops=dict(color=INK2),
               capprops=dict(color=INK2))
    ax.axvline(CONSTRAINED, color=BLUE, lw=1, ls="--")
    ax.axvline(0.5, color="#999999", lw=0.8, ls=":")
    ax.annotate("constrained\n(< 0.1)", (CONSTRAINED, len(order) - 0.4), xytext=(3, 0), textcoords="offset points",
                fontsize=6.5, color=BLUE, va="top")
    ax.annotate("random\n(3 draws)", (0.5, len(order) - 0.4), xytext=(3, 0), textcoords="offset points", fontsize=6.5,
                color=INK2, va="top")
    ax.set_yticks(range(len(order)), [f"{n}  ({frac[n]:.0%} / {stuck.mean()[n]:.0%})" for n in order], fontsize=7.5)
    ax.set_xlim(0, 1)
    ax.set_xlabel("spread across equally good seeds\n(fraction of the parameter's range)", fontsize=8)
    ax.set_title("A. Spread across equally good seeds\n(label: % pinned by data / % agree only because never moved)", fontsize=8.5,
                 loc="left")
    ax.tick_params(length=0, labelsize=7.5)
    for s_ in ("top", "right"):
        ax.spines[s_].set_visible(False)

    ax = axes[1]
    ax.imshow(by_group[order].T.to_numpy(), cmap="Blues", vmin=0, vmax=1, aspect="auto")
    ax.set_yticks(range(len(order)), order, fontsize=7.5)
    ax.set_xticks(range(len(gorder)), [f"{CLASS_SHORT.get(g, g)}\n(n={int((ok.group == g).sum())})" for g in gorder],
                  fontsize=6.5, rotation=30, ha="right")
    for i, n in enumerate(order):
        for j, g in enumerate(gorder):
            v = by_group.loc[g, n]
            ax.text(j, i, f"{v:.0%}", ha="center", va="center", fontsize=6, color="white" if v > 0.6 else INK)
    ax.set_title("B. % of catchments where the data pin the\nparameter (spread < 0.1, moved from start)", fontsize=8.5, loc="left")
    ax.tick_params(length=0)

    if sens is not None:
        ax = axes[2]
        ax.scatter(sens.reindex(order), frac.reindex(order), color=BLUE, s=25, zorder=3)
        for n in order:
            ax.annotate(n, (sens[n], frac[n]), xytext=(3, 2), textcoords="offset points", fontsize=6.5, color=INK2)
        ax.set_xscale("log")
        ax.set_xlabel("median sensitivity at the optimum\n(|Δ bounded KGE| per unit range, test 2)", fontsize=8)
        ax.set_ylabel("% of catchments pinned by data", fontsize=8)
        ax.set_ylim(0, 1)
        ax.set_title("C. Parameters that matter are the\nones the data pin down?", fontsize=8.5, loc="left")
        ax.tick_params(length=0, labelsize=7.5)
        ax.grid(color="#eeeeee", lw=0.6)
        for s_ in ("top", "right"):
            ax.spines[s_].set_visible(False)
        r = np.corrcoef(np.log(sens.reindex(order)), frac.reindex(order))[0, 1]
        ax.annotate(f"r = {r:.2f} (log sensitivity)", (0.02, 0.95), xycoords="axes fraction", fontsize=7, color=INK)

    fig.suptitle(f"Test 1: parameter identifiability, all 13 CFE parameters, 3 DDS seeds x 500 iterations. "
                 f"{len(ok)} of {len(df)} QA catchments have >= 2 seeds within {TOL} of the best fit.",
                 fontsize=9, x=0.01, ha="left", y=1.02)
    fig.tight_layout()
    fig.savefig(out / "test1_identifiability.png", bbox_inches="tight")


if __name__ == "__main__":
    main()
