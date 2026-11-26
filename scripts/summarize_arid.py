"""Summarize the arid-objective study (run 2, Susie Ck NV): which calibration objective holds up?

    python scripts/summarize_arid.py runs/run2_mac [--out results/arid_objectives]

Reads <runs>/run2_<variant>_s<seed>_<gage>/eval_native.csv and eval_native_basin.csv
(scripts/eval_native.py). Every variant is scored on every metric vs the unscaled NWM target, plus
basin totals vs NWM and the USGS gauge. Writes <out>/summary.md and <out>/by_run.csv.
"""
import argparse
import re
from pathlib import Path

import pandas as pd

LABELS = {"a_kge": "a: hourly KGE (reference)", "b_logkge": "b: log-flow KGE", "c_monthly": "c: monthly KGE",
          "d_fdc": "d: flow-duration KGE", "e_usgsvol": "e: hourly KGE, USGS volume"}
CAT_METRICS = ["flow_kge", "logkge", "monthly_kge", "fdc_kge", "vol_ratio", "et_ratio"]


def load(runs: Path):
    cat, basin = [], []
    for d in sorted(runs.glob("run2_*_s*_*")):
        m = re.match(r"run2_(\w+?)_s(\d+)_(\d+)$", d.name)
        if not m or not (d / "eval_native.csv").exists():
            continue
        v, seed = m[1], int(m[2])
        e = pd.read_csv(d / "eval_native.csv")
        g = e.groupby("window")[CAT_METRICS].median().reset_index()
        cat.append(g.assign(variant=v, seed=seed))
        if (d / "eval_native_basin.csv").exists():
            basin.append(pd.read_csv(d / "eval_native_basin.csv").assign(variant=v, seed=seed))
    return (pd.concat(cat, ignore_index=True) if cat else pd.DataFrame(),
            pd.concat(basin, ignore_index=True) if basin else pd.DataFrame())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("runs", type=Path)
    ap.add_argument("--out", type=Path, default=Path("results/arid_objectives"))
    a = ap.parse_args()
    cat, basin = load(a.runs)
    if cat.empty:
        raise SystemExit(f"no finished run2 runs under {a.runs}")
    a.out.mkdir(parents=True, exist_ok=True)
    cat.to_csv(a.out / "by_run.csv", index=False)
    if not basin.empty:
        basin.to_csv(a.out / "basin_by_run.csv", index=False)

    lines = ["# Arid objectives at Susie Ck NV (run 2)", "",
             "Cold-start stage-2 calibration, 500 iterations, three seeds per variant; variants differ only in the",
             "flow score inside the objective (and e: targets rescaled to the USGS outlet volume). Every run is",
             "scored on every metric against the UNSCALED NWM target. Catchment medians, mean over seeds.",
             "Held-out = WY2020-21 (a drought: a third of the calibration years' flow).", "",
             f"Finished runs: {cat.seed.groupby(cat.variant).nunique().sum()} of 15.", ""]
    for w in ("validation", "calibration"):
        t = cat[cat.window == w].groupby("variant")[CAT_METRICS].mean()
        lines += [f"## Catchments vs NWM, {w}", "",
                  "| Variant | hourly KGE | log KGE | monthly KGE | FDC KGE | volume ratio | ET ratio |",
                  "|---|---|---|---|---|---|---|"]
        for v, r in t.iterrows():
            lines.append(f"| {LABELS.get(v, v)} | " + " | ".join(f"{r[m]:.3f}" for m in CAT_METRICS) + " |")
        lines.append("")
    if not basin.empty:
        for w in ("validation", "calibration"):
            b = basin[(basin.window == w) & (basin.step == "monthly")]
            t = b.groupby(["variant", "pair"])[["kge", "vol_ratio"]].mean().unstack("pair")
            lines += [f"## Basin total (unrouted), monthly, {w}", "",
                      "| Variant | KGE vs NWM | KGE vs USGS | volume vs NWM | volume vs USGS |", "|---|---|---|---|---|"]
            for v, r in t.iterrows():
                lines.append(f"| {LABELS.get(v, v)} | {r[('kge', 'sim_vs_nwm')]:.3f} | {r[('kge', 'sim_vs_usgs')]:.3f} | "
                             f"{r[('vol_ratio', 'sim_vs_nwm')]:.2f} | {r[('vol_ratio', 'sim_vs_usgs')]:.2f} |")
            ref = b[b.pair == "nwm_vs_usgs"].iloc[0]
            lines += [f"| NWM itself (reference) | | {ref.kge:.3f} | | {ref.vol_ratio:.2f} |", ""]
    (a.out / "summary.md").write_text("\n".join(lines))
    print("\n".join(lines))


if __name__ == "__main__":
    main()
