"""Summarize the iteration-count study (run 1): how much does each DDS budget buy?

    python scripts/summarize_iterations.py runs/run1_mac [--out results/iteration_study]

Reads <runs>/run1_iters<N>_s<seed>_<gage>/eval_native.csv (scripts/eval_native.py) and run.log.
Writes <out>/summary.md and <out>/by_run.csv. Held-out scores are reported for all catchments and
for catchments whose NWM target passed QA (flag False), since flagged targets are unreliable.
"""
import argparse
import re
from pathlib import Path

import numpy as np
import pandas as pd

NAMES = {"02450250": "Sipsey AL", "03180500": "Greenbrier WV", "04296000": "Vermont", "05592050": "Illinois",
         "10154200": "Provo UT", "12020000": "Chehalis WA", "10321590": "Susie Ck NV"}


def load(runs: Path) -> pd.DataFrame:
    rows = []
    for d in sorted(runs.glob("run1_iters*_s*_*")):
        m = re.match(r"run1_iters(\d+)_s(\d+)_(\d+)$", d.name)
        if not m or not (d / "eval_native.csv").exists():
            continue
        it, seed, gage = int(m[1]), int(m[2]), m[3]
        e = pd.read_csv(d / "eval_native.csv")
        ok = ~e["flag"].astype(bool) if "flag" in e else pd.Series(True, index=e.index)
        log = (d / "run.log").read_text() if (d / "run.log").exists() else ""
        model_s = sum(float(x) for x in re.findall(r"model\s+([\d.]+)s", log))
        for w in ("calibration", "validation"):
            s = e[e.window == w]
            rows.append({"gage": gage, "basin": NAMES.get(gage, gage), "iterations": it, "seed": seed, "window": w,
                         "n_cat": len(s), "flow_kge": s.flow_kge.median(),
                         "flow_kge_qa": s[ok[s.index]].flow_kge.median(),
                         "et_ratio": s.et_ratio.median(), "objective": s.objective.median(),
                         "model_hours": model_s / 3600})
    return pd.DataFrame(rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("runs", type=Path)
    ap.add_argument("--out", type=Path, default=Path("results/iteration_study"))
    a = ap.parse_args()
    df = load(a.runs)
    if df.empty:
        raise SystemExit(f"no finished run1 runs under {a.runs}")
    a.out.mkdir(parents=True, exist_ok=True)
    df.to_csv(a.out / "by_run.csv", index=False)

    v = df[df.window == "validation"]
    c = df[df.window == "calibration"]
    budgets = sorted(df.iterations.unique())
    lines = ["# Iteration-count study (run 1)", "",
             "Cold-start stage-2 calibration (13 CFE params, flow KGE + ET band) at each DDS budget, three seeds,",
             "each budget its own run. Medians over catchments, then mean over seeds (range in brackets).",
             "Held-out = WY2020-21. `QA` = catchments whose NWM target passed QA.", "",
             f"Finished runs: {len(v)} of {6 * 5 * 3}.", ""]

    def table(sub: pd.DataFrame, col: str, title: str):
        lines.extend([f"## {title}", "", "| Basin | " + " | ".join(str(b) for b in budgets) + " |",
                      "|---|" + "---|" * len(budgets)])
        for basin, g in sub.groupby("basin"):
            cells = []
            for b in budgets:
                x = g[g.iterations == b][col]
                cells.append("" if x.empty else (f"{x.mean():.3f} [{x.min():.2f}-{x.max():.2f}] n={len(x)}"
                                                 if len(x) > 1 else f"{x.mean():.3f} n=1"))
            lines.append(f"| {basin} | " + " | ".join(cells) + " |")
        lines.append("")

    table(v, "flow_kge_qa", "Held-out flow KGE, QA catchments")
    table(v, "flow_kge", "Held-out flow KGE, all catchments")
    table(c, "objective", "Calibration-window objective (what DDS maximized)")
    table(v, "et_ratio", "Held-out ET ratio vs NWM")
    table(c, "model_hours", "Model time per run, hours (one core each, 16 in parallel)")
    (a.out / "summary.md").write_text("\n".join(lines))
    print("\n".join(lines))


if __name__ == "__main__":
    main()
