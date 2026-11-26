"""Summarize run 3 (target options a/b and arid tests 1/3, Rust cfe-calib + distributed C CFE rerun).

    python scripts/summarize_run3.py <runs dir> [--out results/target_options] [--prefix run3_]

Reads <runs>/<prefix><variant>_s<seed>_<gage>/eval_run3*.csv (scripts/eval_run3.py). Medians over
catchments or clusters, then mean over seeds (seed range in the CSVs). Writes <out>/summary.md,
by_run.csv (catchment/cluster medians per run) and basin_by_run.csv.
"""
import argparse
import re
from pathlib import Path

import pandas as pd

NAMES = {"02450250": "Sipsey AL", "03180500": "Greenbrier WV", "04296000": "Vermont", "05592050": "Illinois",
         "10154200": "Provo UT", "12020000": "Chehalis WA", "10321590": "Susie Ck NV"}
ORDER = ["ref", "budget", "clusters", "basin", "swap"]
LABEL = {"ref": "ref: per catchment, NWM targets", "budget": "(b) per catchment, budget-scaled targets",
         "clusters": "(a) one set per upstream cluster", "basin": "one set per basin", "swap": "ref, windows swapped"}


def load(runs: Path, prefix: str):
    rows, basin = [], []
    for d in sorted(runs.glob(f"{prefix}*_s*_*")):
        m = re.match(rf"{prefix}(\w+?)_s(\d+)_(\d+)$", d.name)
        if not m or not (d / "eval_run3.csv").exists():
            continue
        v, seed, g = m[1], int(m[2]), m[3]
        e = pd.read_csv(d / "eval_run3.csv")
        gr = pd.read_csv(d / "eval_run3_group.csv")
        for w in ("calibration", "validation"):
            s, t = e[e.window == w], gr[gr.window == w]
            r = {"variant": v, "seed": seed, "gage": g, "basin": NAMES.get(g, g), "window": w,
                 "start": s.start.iloc[0], "cat_kge": s.flow_kge.median(), "cat_logkge": s.logkge.median(),
                 "cat_vol": s.vol_ratio.median(), "et_ratio": s.et_ratio.median(),
                 "cat_kge_pos": (s.flow_kge > 0).mean(), "grp_kge": t.flow_kge.median(),
                 "grp_kge_daily": t.flow_kge_daily.median(), "grp_vol": t.vol_ratio.median()}
            if "flow_kge_own" in s:
                r["cat_kge_own"] = s.flow_kge_own.median()
            rows.append(r)
        b = pd.read_csv(d / "eval_run3_basin.csv").assign(variant=v, seed=seed, gage=g, basin=NAMES.get(g, g))
        basin.append(b)
    return pd.DataFrame(rows), pd.concat(basin, ignore_index=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("runs", type=Path)
    ap.add_argument("--out", type=Path, default=Path("results/target_options"))
    ap.add_argument("--prefix", default="run3_")
    ap.add_argument("--title", default="Run 3: target options (a)/(b) and arid tests")
    a = ap.parse_args()
    df, bas = load(a.runs, a.prefix)
    if df.empty:
        raise SystemExit("no evaluated runs")
    a.out.mkdir(parents=True, exist_ok=True)
    df.to_csv(a.out / "by_run.csv", index=False)
    bas.to_csv(a.out / "basin_by_run.csv", index=False)
    variants = [v for v in ORDER if v in set(df.variant)]
    basins = [NAMES[g] for g in NAMES if g in set(df.gage)]
    n = df[df.window == "validation"].groupby("variant").seed.count().to_dict()

    L = [f"# {a.title}", "",
         "Rust cfe-calib (DDS, kge_et, ET band 10%, 500 its, cold start), 3 seeds; then every run's best",
         "parameters rerun per catchment with the distributed C CFE (native engine) and scored at three",
         "scales against the UNSCALED NWM target. Lumped variants give each member its cluster's (or the",
         "basin's) parameter set. Held-out = the two water years not calibrated on (WY2020-21 except swap).",
         "Means over seeds of medians over catchments / clusters.", "",
         "Runs evaluated: " + ", ".join(f"{v} {n.get(v, 0)}" for v in variants), ""]

    def table(sub, col, title, fmt="{:.3f}", note=None):
        t = sub.groupby(["variant", "basin"])[col].mean().unstack("basin").reindex(index=variants, columns=basins)
        L.extend([f"## {title}", ""] + ([note, ""] if note else []) +
                 ["| Variant | " + " | ".join(basins) + " |", "|---|" + "---|" * len(basins)])
        for v, r in t.iterrows():
            L.append(f"| {LABEL[v]} | " + " | ".join("" if pd.isna(x) else fmt.format(x) for x in r) + " |")
        L.append("")

    v = df[df.window == "validation"]
    c = df[df.window == "calibration"]
    table(v, "cat_kge", "Held-out catchment flow KGE vs NWM (median)")
    table(v, "cat_kge_pos", "Held-out: share of catchments with KGE > 0", "{:.0%}")
    table(v, "grp_kge_daily", "Held-out cluster daily KGE vs summed NWM (median over clusters)",
          note="Same upstream clusters for every variant, so this compares like with like.")
    table(v, "grp_vol", "Held-out cluster volume ratio vs NWM (median)", "{:.2f}")
    table(v, "et_ratio", "Held-out catchment ET ratio vs NWM (median)", "{:.2f}")
    table(c, "cat_kge", "Calibration-window catchment flow KGE vs NWM (median)")
    if "cat_kge_own" in v:
        b_only = v[v.variant == "budget"]
        variants_all, variants[:] = list(variants), ["budget"]
        table(b_only, "cat_kge_own", "Budget variant: held-out catchment KGE vs its own scaled targets")
        variants[:] = variants_all

    hv = bas[(bas.window == "validation")]
    for step in ("daily", "monthly"):
        s = hv[(hv.step == step) & (hv.pair == "sim_vs_usgs")]
        if s.empty:
            continue
        L.extend([f"## Held-out basin total (unrouted), {step} KGE vs USGS", "",
                  "| Variant | " + " | ".join(basins) + " |", "|---|" + "---|" * len(basins)])
        t = s.groupby(["variant", "basin"]).kge.mean().unstack("basin").reindex(index=variants, columns=basins)
        for vv, r in t.iterrows():
            L.append(f"| {LABEL[vv]} | " + " | ".join("" if pd.isna(x) else f"{x:.3f}" for x in r) + " |")
        ref = hv[(hv.step == step) & (hv.pair == "nwm_vs_usgs") & (hv.variant == "ref")].groupby("basin").kge.first()
        ref_swap = hv[(hv.step == step) & (hv.pair == "nwm_vs_usgs") & (hv.variant == "swap")].groupby("basin").kge.first()
        L.append("| NWM itself vs USGS (WY2020-21) | " + " | ".join("" if pd.isna(ref.get(b)) else f"{ref.get(b):.3f}" for b in basins) + " |")
        if not ref_swap.empty:
            L.append("| NWM itself vs USGS (WY2018-19) | " + " | ".join("" if pd.isna(ref_swap.get(b)) else f"{ref_swap.get(b):.3f}" for b in basins) + " |")
        L.append("")

    if "swap" in variants:
        L.extend(["## Arid test 1: swap the windows (catchment flow KGE vs NWM, median)", "",
                  "| Basin | ref: calib WY18-19 | ref: held-out WY20-21 | swap: calib WY20-21 | swap: held-out WY18-19 |",
                  "|---|---|---|---|---|"])
        for b in basins:
            def g(var, w):
                x = df[(df.variant == var) & (df.window == w) & (df.basin == b)].cat_kge
                return f"{x.mean():.3f}" if len(x) else ""
            L.append(f"| {b} | {g('ref', 'calibration')} | {g('ref', 'validation')} | {g('swap', 'calibration')} | "
                     f"{g('swap', 'validation')} |")
        L.append("")
    (a.out / "summary.md").write_text("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
