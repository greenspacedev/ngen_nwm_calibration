"""Figures comparing a calibration variant (rerun_eval.py output) with the sweep, by basin group.

Both are scored from the same model runs and the same QA-passing catchments as the brief (target_check
flags; ephemeral gage excluded; no USGS comparison where the subset area doesn't match the gage).

  <out>/1_kge_vs_nwm_by_basin.png    held-out catchment KGE vs NWM, sweep -> variant, per basin
  <out>/2_kge_vs_runoff.png          held-out KGE vs NWM runoff ratio, both settings, r for each
  <out>/3_catchment_change.png       per-catchment held-out KGE change, by group
  <out>/4_usgs_daily_hourly.png      daily and hourly KGE vs USGS: NWM, sweep, variant
  <out>/5_summary_table.png (+ .csv) group medians and counts, both settings

usage: fig_variant.py <results> --sweep-csv <list> --eval <synced eval dir> --label "all-13, 500 x 3" --out <dir>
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

sys.path.insert(0, str(Path(__file__).parent))
from collect import CLASS_SHORT, basins  # noqa: E402
from fig_kge_by_class import BLUE, FLOOR, GRAY, INK, INK2, MEAN_FLOW_KGE, ORANGE, clipped  # noqa: E402

ARID = {"arid (snowmelt)", "arid (rain-fed)", "arid-like"}
MARK = {"snow": "o", "mixed snow/rain": "s", "rain": "D", "arid (snowmelt)": "^", "arid-like": "v",
        "arid (rain-fed)": "X"}


def style(ax, bench=True):
    ax.axhline(0, color="#cccccc", lw=0.8, zorder=0)
    if bench:
        ax.axhline(MEAN_FLOW_KGE, color="#999999", lw=0.8, ls=(0, (4, 3)), zorder=0)
        ax.annotate("mean-flow benchmark (−0.41)", (1.0, MEAN_FLOW_KGE), xycoords=("axes fraction", "data"),
                    xytext=(4, 0), textcoords="offset points", fontsize=6.5, color=INK2, va="center")
    ax.tick_params(labelsize=7.5, length=0)
    ax.grid(axis="y", color="#eeeeee", lw=0.6, zorder=-1)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color("#cccccc")


def load(root, sweep_csv, ev):
    b = basins(Path(root), sweep_csv)
    rows, cats = [], []
    for g in b.gage:
        d = Path(ev) / g
        if not (d / "eval.json").exists():
            rows.append({"gage": g})
            continue
        e = json.loads((d / "eval.json").read_text())
        p = pd.read_csv(d / "per_catchment.csv")
        tc = pd.read_csv(Path(root) / "_targets" / g / "target_check.csv").set_index("divide_id")["flag"]
        p = p[~p.cat_id.map(tc).fillna(True).astype(bool)]
        p["gage"] = g
        cats.append(p)
        rows.append({"gage": g, "v_valid": p.kge_valid_variant.median(), "s_valid": p.kge_valid_sweep.median(),
                     "v_calib": p.kge_calib_variant.median(), "s_calib": p.kge_calib_sweep.median(),
                     "kernel_check": e.get("kernel_vs_model_kge_diff_median"),
                     **{f"ud_{k}": v for k, v in e.get("usgs_daily", {}).items()},
                     **{f"uh_{k}": v for k, v in e.get("usgs_hourly", {}).items()}})
    df = b.merge(pd.DataFrame(rows), on="gage", how="left")
    for c in [c for c in df if c.startswith(("ud_", "uh_"))]:
        df.loc[df.bad_subset, c] = np.nan
    df = df[~df.excluded & df.v_valid.notna()].reset_index(drop=True)
    cat = pd.concat(cats, ignore_index=True).merge(df[["gage", "group"]], on="gage")
    return df, cat


def positions(df):
    xs, x, groups = [], 0.0, []
    for c, grp in df.groupby("group", sort=False):
        s = x
        for _ in range(len(grp)):
            xs.append(x)
            x += 1
        groups.append((c, s, x - 1, grp))
        x += 0.8
    return np.array(xs), groups


def fig1(df, label, out):
    X, groups = positions(df)
    fig, ax = plt.subplots(figsize=(max(6.5, 0.28 * len(df) + 2), 3.8), dpi=200)
    style(ax)
    for xi, a, b in zip(X, df.s_valid, df.v_valid):
        ax.plot([xi, xi], [max(a, FLOOR), max(b, FLOOR)], color="#d0d0d0", lw=1.5, zorder=1)
    clipped(ax, X, df.s_valid, GRAY, 22, 2, "sweep (screened, 500 x 1)")
    clipped(ax, X, df.v_valid, BLUE, 30, 3, label)
    for c, s, e, grp in groups:
        for col, colr, dy in (("s_valid", GRAY, -1), ("v_valid", INK, 1)):
            m = grp[col].median()
            ax.plot([s - 0.35, e + 0.35], [max(m, FLOOR)] * 2, color=colr, lw=1.3, zorder=4)
        ax.annotate(f"{grp.s_valid.median():.2f} → {grp.v_valid.median():.2f}", ((s + e) / 2, 1.0), ha="center",
                    va="bottom", fontsize=6.5, color=INK)
        ax.annotate(f"{CLASS_SHORT.get(c, c)}\n(n={len(grp)})", ((s + e) / 2, 1.12), ha="center", va="bottom",
                    fontsize=7.5, color=INK, annotation_clip=False, linespacing=1.0)
    for c, s, e, grp in groups[1:]:
        ax.axvline(s - 0.9, color="#e4e4e4", lw=0.8, zorder=0)
    ax.set_ylim(FLOOR - 0.22, 1.1)
    ax.set_yticks([-1, -0.5, 0, 0.5, 1])
    ax.set_ylabel("catchment KGE vs NWM\n(held-out WY2020-21, median)", fontsize=8)
    ax.set_xticks(X, df.basin, rotation=60, ha="right", fontsize=6.5)
    ax.legend(loc="upper left", fontsize=7, frameon=False, bbox_to_anchor=(1.01, 1.0))
    fig.suptitle(f"Held-out KGE vs NWM per basin: sweep vs {label} (group medians, sweep → new)",
                 fontsize=9.5, x=0.01, ha="left", y=1.04)
    fig.savefig(out / "1_kge_vs_nwm_by_basin.png", bbox_inches="tight")


def fig2(df, label, out):
    fig, ax = plt.subplots(figsize=(7, 4), dpi=200)
    style(ax)
    r = {k: np.corrcoef(np.log(df.runoff_ratio), df[k].clip(lower=-1))[0, 1] for k in ("s_valid", "v_valid")}
    for _, row in df.iterrows():
        ax.plot([row.runoff_ratio] * 2, [max(row.s_valid, FLOOR), max(row.v_valid, FLOOR)], color="#dddddd", lw=1,
                zorder=1)
    for g, grp in df.groupby("group", sort=False):
        m = MARK.get(g, "o")
        ax.scatter(grp.runoff_ratio, grp.s_valid.clip(lower=FLOOR), marker=m, s=18, color="#c8c8c8", zorder=2)
        ax.scatter(grp.runoff_ratio, grp.v_valid.clip(lower=FLOOR), marker=m, s=30, color=BLUE, edgecolors="white",
                   lw=0.5, zorder=3, label=f"{CLASS_SHORT.get(g, g)} ({len(grp)})")
    ax.set_xscale("log")
    ax.set_xticks([0.01, 0.02, 0.05, 0.1, 0.2, 0.5, 1.0], ["1%", "2%", "5%", "10%", "20%", "50%", "100%"])
    ax.set_ylim(FLOOR - 0.1, 1.0)
    ax.set_xlabel("NWM runoff / precipitation (basin, WY2017-21)", fontsize=8)
    ax.set_ylabel("catchment KGE vs NWM\n(held-out, median; floor −1)", fontsize=8)
    ax.legend(loc="upper left", fontsize=7, frameon=False, bbox_to_anchor=(1.01, 1.0), title=f"blue: {label}\ngray: sweep",
              title_fontsize=7)
    ax.set_title(f"Skill vs basin wetness: r = {r['v_valid']:.2f} ({label}), {r['s_valid']:.2f} (sweep); "
                 "KGE vs log runoff ratio", fontsize=9, loc="left")
    fig.savefig(out / "2_kge_vs_runoff.png", bbox_inches="tight")
    return r


def fig3(cat, df, label, out):
    order = [g for g in df.group.unique()]
    cat = cat.copy()
    cat["d"] = cat.kge_valid_variant.clip(lower=-1) - cat.kge_valid_sweep.clip(lower=-1)
    fig, ax = plt.subplots(figsize=(7, 3.6), dpi=200)
    style(ax, bench=False)
    data = [cat.loc[cat.group == g, "d"].dropna().to_numpy() for g in order]
    ax.boxplot(data, positions=range(len(order)), widths=0.5, showfliers=False, medianprops=dict(color=INK),
               boxprops=dict(color=INK2), whiskerprops=dict(color=INK2), capprops=dict(color=INK2))
    rng = np.random.default_rng(0)
    for i, d in enumerate(data):
        ax.scatter(i + rng.uniform(-0.18, 0.18, len(d)), np.clip(d, -1, 1), s=3, color=BLUE, alpha=0.35, zorder=1)
        up, dn = (d > 0.05).mean(), (d < -0.05).mean()
        ax.annotate(f"n={len(d)}\n{up:.0%} better\n{dn:.0%} worse", (i, 1.02), ha="center", va="bottom", fontsize=6.5,
                    color=INK2, annotation_clip=False)
    ax.set_xticks(range(len(order)), [CLASS_SHORT.get(g, g) for g in order], fontsize=7.5)
    ax.set_ylim(-1.05, 1.0)
    ax.set_ylabel(f"held-out KGE change per catchment\n({label} − sweep; KGE floored at −1)", fontsize=8)
    ax.set_title("Per-catchment change (better/worse = change beyond ±0.05; seed noise moves ~20% each way)",
                 fontsize=8.5, loc="left", y=1.22)
    fig.savefig(out / "3_catchment_change.png", bbox_inches="tight")


def fig4(df, label, out):
    X, groups = positions(df)
    fig, axes = plt.subplots(2, 1, figsize=(max(6.5, 0.28 * len(df) + 2), 6.2), dpi=200, sharex=True,
                             gridspec_kw={"hspace": 0.12})
    for ax, pre, name in zip(axes, ("ud_", "uh_"), ("daily", "hourly")):
        style(ax)
        clipped(ax, X - 0.22, df[pre + "nwm"], ORANGE, 20, 3, "NWM inflow, basin sum")
        clipped(ax, X, df[pre + "sweep"], GRAY, 20, 3, "sweep, basin sum")
        clipped(ax, X + 0.22, df[pre + "variant"], BLUE, 20, 3, f"{label}, basin sum")
        for c, s, e, grp in groups:
            for col, colr, dx in (("nwm", ORANGE, -0.22), ("sweep", GRAY, 0), ("variant", BLUE, 0.22)):
                m = grp[pre + col].median()
                if np.isfinite(m):
                    ax.plot([s - 0.4 + dx, e + 0.4 + dx], [max(m, FLOOR)] * 2, color=colr, lw=1.2, alpha=0.6, zorder=1)
        for c, s, e, grp in groups[1:]:
            ax.axvline(s - 0.9, color="#e4e4e4", lw=0.8, zorder=0)
        ax.set_ylim(FLOOR - 0.22, 1.02)
        ax.set_yticks([-1, -0.5, 0, 0.5, 1])
        ax.set_ylabel(f"{name} KGE vs USGS gage\n(held-out, unrouted)", fontsize=8)
        ax.legend(loc="upper left", fontsize=7, frameon=False, bbox_to_anchor=(1.01, 1.0))
    for c, s, e, grp in groups:
        axes[0].annotate(f"{CLASS_SHORT.get(c, c)}\n(n={len(grp)})", ((s + e) / 2, 1.04), ha="center", va="bottom",
                         fontsize=7.5, color=INK, annotation_clip=False, linespacing=1.0)
    axes[1].set_xticks(X, df.basin, rotation=60, ha="right", fontsize=6.5)
    fig.suptitle(f"Held-out KGE vs USGS, daily (top) and hourly (bottom): NWM, sweep, {label} (lines: group medians)",
                 fontsize=9.5, x=0.01, ha="left", y=1.0)
    fig.savefig(out / "4_usgs_daily_hourly.png", bbox_inches="tight")


def table(df, label, out, r):
    def summ(d):
        return {"basins": len(d),
                "KGE vs NWM held-out, sweep": d.s_valid.median(), "KGE vs NWM held-out, new": d.v_valid.median(),
                "beat benchmark, sweep": f"{(d.s_valid > MEAN_FLOW_KGE).sum()}/{len(d)}",
                "beat benchmark, new": f"{(d.v_valid > MEAN_FLOW_KGE).sum()}/{len(d)}",
                ">= 0.5, sweep": f"{(d.s_valid >= 0.5).sum()}/{len(d)}", ">= 0.5, new": f"{(d.v_valid >= 0.5).sum()}/{len(d)}",
                "calib years, sweep": d.s_calib.median(), "calib years, new": d.v_calib.median(),
                "USGS daily: NWM / sweep / new": f"{d.ud_nwm.median():.2f} / {d.ud_sweep.median():.2f} / {d.ud_variant.median():.2f}",
                "USGS hourly: NWM / sweep / new": f"{d.uh_nwm.median():.2f} / {d.uh_sweep.median():.2f} / {d.uh_variant.median():.2f}"}
    rows = {CLASS_SHORT.get(g, g): summ(d) for g, d in df.groupby("group", sort=False)}
    rows["non-arid"] = summ(df[~df.group.isin(ARID)])
    rows["arid + arid-like"] = summ(df[df.group.isin(ARID)])
    rows["all"] = summ(df)
    t = pd.DataFrame(rows).T
    t.to_csv(out / "5_summary_table.csv")
    show = t.map(lambda v: f"{v:.2f}" if isinstance(v, float) else str(v))
    fig, ax = plt.subplots(figsize=(13, 0.32 * len(show) + 1.2), dpi=200)
    ax.axis("off")
    heads = ["basins", "vs NWM\nsweep", "vs NWM\nnew", "beat bench.\nsweep", "beat bench.\nnew",
             ">= 0.5\nsweep", ">= 0.5\nnew", "calib yrs\nsweep", "calib yrs\nnew",
             "USGS daily\nNWM / sweep / new", "USGS hourly\nNWM / sweep / new"]
    widths = [0.05] + [0.065] * 8 + [0.13, 0.13]
    tb = ax.table(cellText=show.values, rowLabels=show.index, colLabels=heads, colWidths=widths,
                  loc="center", cellLoc="center")
    tb.auto_set_font_size(False)
    tb.set_fontsize(7)
    tb.scale(1, 1.5)
    for (i, j), cell in tb.get_celld().items():
        cell.set_edgecolor("#dddddd")
        if i == 0:
            cell.set_height(cell.get_height() * 1.6)
            cell.set_text_props(weight="bold")
    ax.set_title(f"Sweep (screened, 500 x 1) vs {label}: held-out WY2020-21 medians over basins. "
                 f"Skill vs wetness r = {r['s_valid']:.2f} -> {r['v_valid']:.2f}. Benchmark = mean-flow KGE −0.41.",
                 fontsize=8.5, loc="left")
    fig.savefig(out / "5_summary_table.png", bbox_inches="tight")
    return t


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("root")
    ap.add_argument("--sweep-csv")
    ap.add_argument("--eval", required=True)
    ap.add_argument("--label", default="all-13, 500 x 3")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    df, cat = load(a.root, a.sweep_csv, a.eval)
    df.to_csv(out / "per_basin.csv", index=False)
    # check: the sweep medians recomputed here must match the brief's (same catchments, same model run)
    gap = (df.s_valid - df.kge_valid_after).abs().max()
    print(f"{len(df)} basins; sweep median check max |diff| vs eval.json = {gap:.4f}; "
          f"kernel-vs-model max = {df.kernel_check.max():.2e}")
    fig1(df, a.label, out)
    r = fig2(df, a.label, out)
    fig3(cat, df, a.label, out)
    fig4(df, a.label, out)
    print(table(df, a.label, out, r).to_string())


if __name__ == "__main__":
    main()
