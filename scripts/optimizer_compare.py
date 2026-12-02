"""Compare variant_sweep.py optimizer variants per catchment (calibration and held-out flow KGE vs NWM).

    python scripts/optimizer_compare.py --variants <dir> [<dir> ...] --ref <dir> --groups split.csv --out report.md

Each <dir> is one variant folder of variant_sweep.py (<dir>/<gage>/score_{calib,valid}.csv). Only
QA-passing catchments (target_check.csv flag False) of basins present in every variant are used.
Reports pooled medians, the median paired difference against --ref, the share of catchments where
the variant beats --ref by more than 0.01, and medians per basin group.

With --pareto, also summarizes multi-objective variants' pareto.csv (seed1): per catchment, the
best flow KGE on the front against the flow KGE of the front point the scalar kge_et rule picks.
"""

import argparse
import json
import tomllib
from pathlib import Path

import numpy as np
import pandas as pd


def pegged_share(vdir: Path) -> float:
    """Share of calibrated parameter values within 1% of a range bound (in search space: log10 for
    log parameters), over all catchments and parameters of the variant."""
    n = hit = 0
    for gd in sorted(p for p in vdir.iterdir() if p.is_dir()):
        f = gd / "best_params.csv"
        if not f.exists():
            continue
        cfe = tomllib.loads((gd / "config.toml").read_text())["params"]["CFE"]
        bp = pd.read_csv(f)
        for name, spec in cfe.items():
            col = f"CFE.{name}"
            if col not in bp or not isinstance(spec, list):
                continue
            lo, hi, log = spec[0], spec[1], len(spec) > 2 and spec[2] == "log"
            v = bp[col].astype(float).values
            if log:
                v, lo, hi = np.log10(np.maximum(v, 1e-300)), np.log10(lo), np.log10(hi)
            u = (v - lo) / (hi - lo)
            n += len(u)
            hit += int(((u <= 0.01) | (u >= 0.99)).sum())
    return hit / n if n else float("nan")


def basin_paired(d: pd.Series, r: pd.Series, n_boot: int = 2000, seed: int = 0):
    """Methodology protocol: per-catchment paired difference, median per basin, median across
    basins, with a basin-block bootstrap 90% CI."""
    diff = (d - r).groupby(level="gage").median()
    rng = np.random.default_rng(seed)
    vals = diff.values
    boots = np.median(rng.choice(vals, size=(n_boot, len(vals)), replace=True), axis=1)
    return float(np.median(vals)), float(np.quantile(boots, 0.05)), float(np.quantile(boots, 0.95)), \
        float((diff > 0).mean())


def load(vdir: Path) -> pd.DataFrame:
    rows = []
    for gd in sorted(p for p in vdir.iterdir() if p.is_dir()):
        fv, fc = gd / "score_valid.csv", gd / "score_calib.csv"
        if not (fv.exists() and fc.exists()):
            continue
        cfg = tomllib.loads((gd / "config.toml").read_text())
        tc = pd.read_csv(Path(cfg["run"]["nwm_dir"]) / "target_check.csv").set_index("divide_id")["flag"]
        v = pd.read_csv(fv).set_index("cat_id")
        c = pd.read_csv(fc).set_index("cat_id")
        ok = [k for k in v.index if not bool(tc.get(k, True))]
        rows.append(pd.DataFrame({"gage": gd.name, "cat_id": ok, "calib": c.loc[ok, "kge"].values,
                                  "valid": v.loc[ok, "kge"].values, "et_valid": v.loc[ok, "et_ratio_cfe"].values}))
    return pd.concat(rows, ignore_index=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--variants", nargs="+", required=True)
    ap.add_argument("--ref", required=True)
    ap.add_argument("--groups", help="CSV gage,group")
    ap.add_argument("--pareto", nargs="*", default=[])
    ap.add_argument("--out", required=True)
    a = ap.parse_args()

    data = {Path(v).name: load(Path(v)) for v in a.variants}
    ref = Path(a.ref).name
    if ref not in data:
        data[ref] = load(Path(a.ref))
    gages = set.intersection(*(set(d.gage) for d in data.values()))
    groups = {}
    if a.groups:
        g = pd.read_csv(a.groups, dtype=str)
        groups = dict(zip(g.gage, g.group))
    key = ["gage", "cat_id"]
    r = data[ref][data[ref].gage.isin(gages)].set_index(key)
    lines = [f"# Optimizer comparison\n", f"{len(gages)} basins, {len(r)} QA-passing catchments; reference `{ref}`.\n",
             "Basin diff: median over basins of each basin's median paired held-out difference vs ref, with a "
             "basin-block bootstrap 90% CI. Pegged: share of calibrated values within 1% of a range bound.\n",
             "| variant | calib KGE | held-out KGE | catchment diff (median) | basin diff [90% CI] | basins better | beats ref >0.01 | worse by >0.01 | ET ratio held-out | pegged |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    vdirs = {Path(v).name: Path(v) for v in a.variants}
    vdirs.setdefault(ref, Path(a.ref))
    out = {}
    for name, d in data.items():
        d = d[d.gage.isin(gages)].set_index(key).loc[r.index]
        diff = d.valid - r.valid
        out[name] = d
        bm, blo, bhi, bshare = basin_paired(d.valid, r.valid)
        lines.append(f"| {name} | {d.calib.median():.3f} | {d.valid.median():.3f} | {diff.median():+.4f} | "
                     f"{bm:+.4f} [{blo:+.4f}, {bhi:+.4f}] | {bshare:.0%} | "
                     f"{(diff > 0.01).mean():.0%} | {(diff < -0.01).mean():.0%} | {d.et_valid.median():.2f} | "
                     f"{pegged_share(vdirs[name]):.0%} |")
    if groups:
        lines += ["", "## Held-out median KGE by basin group", ""]
        gs = sorted({groups.get(g, "?") for g in gages})
        lines.append("| variant | " + " | ".join(gs) + " |")
        lines.append("|---" * (len(gs) + 1) + "|")
        for name, d in out.items():
            dd = d.reset_index()
            dd["group"] = dd.gage.map(lambda g: groups.get(g, "?"))
            med = dd.groupby("group").valid.median()
            lines.append(f"| {name} | " + " | ".join(f"{med.get(g, float('nan')):.3f}" for g in gs) + " |")
        n = pd.Series([groups.get(g, "?") for g in gages]).value_counts()
        lines.append("\nBasins per group: " + ", ".join(f"{k} {v}" for k, v in n.items()))
    for p in a.pareto:
        fr = []
        for gd in sorted(Path(p).iterdir()):
            f = gd / "seed1" / "pareto.csv"
            if f.exists():
                fr.append(pd.read_csv(f).assign(gage=gd.name))
        if not fr:
            continue
        fr = pd.concat(fr, ignore_index=True)
        fr = fr[fr.set_index(key).index.isin(r.index)]
        g = fr.groupby(key)
        best_flow = g.flow_kge.max()
        pick = fr.loc[g.score.idxmax()].set_index(key)
        within = fr[(fr.et_ratio - 1).abs() <= 0.1].groupby(key).flow_kge.max()
        lines += ["", f"## Front of `{Path(p).name}` (calibration period)", "",
                  f"- points per front: median {g.size().median():.0f}",
                  f"- best flow KGE on the front: median {best_flow.median():.3f}; at that point ET ratio median "
                  f"{fr.loc[g.flow_kge.idxmax()].et_ratio.median():.2f}",
                  f"- best flow KGE with ET within ±10%: median {within.median():.3f} "
                  f"({len(within)}/{len(best_flow)} catchments have such a point)",
                  f"- flow KGE given up for ET (best on front − best within ±10%): median "
                  f"{(best_flow - within).median():.3f}, 90th pct {(best_flow - within).quantile(0.9):.3f}",
                  f"- the scalar kge_et pick: flow KGE median {pick.flow_kge.median():.3f}, ET ratio median {pick.et_ratio.median():.2f}"]
    Path(a.out).write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
