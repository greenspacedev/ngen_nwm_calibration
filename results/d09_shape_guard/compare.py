#!/usr/bin/env python3
"""D0.9 regression: scorecard.py `baseflow` flash / big vs the reference implementation
(scripts/experiments/X2.10/analyze.py) on the X2.9 arms, held-out window.

    compare.py <scorecard baseflow out dir> <analyze per_catchment.csv.gz> [--ref S --arm X]
"""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

ap = argparse.ArgumentParser()
ap.add_argument("card")
ap.add_argument("analyze")
ap.add_argument("--ref", default="S")
ap.add_argument("--arm", default="X")
a = ap.parse_args()
card_dir = Path(a.card)
pc = next(p for p in (card_dir / "per_catchment_baseflow.csv.gz", card_dir / "per_catchment_baseflow.csv") if p.exists())
sc = pd.read_csv(pc, dtype={"gage": str})
sc = sc[(sc.window == "valid") & (sc.cat_id != "_basin") & sc.qa_ok.fillna(False).astype(bool)]
an = pd.read_csv(a.analyze, dtype={"gage": str})
card = json.loads((card_dir / "baseflow.json").read_text())["windows"]["valid"]
L = ["# D0.9 regression: scorecard `baseflow` vs X2.10/analyze.py (X2.9 arms, held-out WY2020-21)", ""]

k = ["arm", "gage", "cat_id"]
j = sc[k + ["flash", "big", "group"]].merge(an[k + ["flash", "big", "group"]], on=k, how="outer",
                                            suffixes=("_sc", "_an"), indicator=True)
L += ["## Per catchment", "",
      f"- rows: scorecard {len(sc)}, analyze {len(an)}, both {int((j._merge == 'both').sum())}, "
      f"scorecard only {int((j._merge == 'left_only').sum())}, analyze only {int((j._merge == 'right_only').sum())}"]
b = j[j._merge == "both"]
for c in ("flash", "big"):
    x, y = b[f"{c}_sc"], b[f"{c}_an"]
    same_nan = bool((x.isna() == y.isna()).all())
    d = (x - y).abs().max()
    L.append(f"- {c}: NaN in the same catchments: {same_nan} ({int(x.isna().sum())} NaN); "
             f"max |scorecard - analyze| = {d:.3g}")
cls = b[b.group_sc != b.group_an][["gage", "group_sc", "group_an"]].drop_duplicates()
L.append("- class labels that differ: " + (", ".join(f"{r.gage} {r.group_an} -> {r.group_sc}" for r in cls.itertuples())
                                          or "none") + " (scorecard GROUP_OVERRIDE)")

L += ["", "## Medians (QA-passing catchments)", "", "| arm | metric | scorecard card | analyze | match to 3 dp |", "|---|---|---|---|---|"]
ok = True
for x in sorted(card["by_arm"]):
    for c in ("flash", "big"):
        v1 = card["by_arm"][x][c]
        v2 = float(an[an.arm == x][c].median())
        m = round(v1, 3) == round(v2, 3)
        ok &= m
        L.append(f"| {x} | {c} | {v1:.4f} | {v2:.4f} | {m} |")


def paired_point(d, arm, ref, col):
    """analyze.py paired(): point estimate only (its CI depends on a shared RNG stream)."""
    s = d[d.arm == arm].set_index(["gage", "cat_id"])[col]
    r = d[d.arm == ref].set_index(["gage", "cat_id"])[col]
    diff = (s - r.reindex(s.index)).dropna()
    return float(np.median(diff.groupby(level=0).median()))


L += ["", f"## Paired arm - {a.ref}, all basins (per catchment -> basin median -> median over basins)", "",
      "| arm | metric | scorecard [90% CI] | analyze point | match to 3 dp |", "|---|---|---|---|---|"]
for x in sorted(card["paired"]):
    for c in ("flash", "big"):
        p = card["paired"][x][c]
        v2 = paired_point(an, x, a.ref, c)
        m = round(p["basin_diff"], 3) == round(v2, 3)
        ok &= m
        L.append(f"| {x} | {c} | {p['basin_diff']:+.4f} [{p['ci90'][0]:+.3f}, {p['ci90'][1]:+.3f}] | {v2:+.4f} | {m} |")
g = card["guard"]
L += ["", "## D0.9 guard (scorecard)", ""] + [f"- {x} {s}: {v['basin_diff']:+.3f} -> {v['verdict']}"
                                               for x in sorted(g) for s, v in g[x].items()]
L += ["", f"ALL MEDIANS AND PAIRED POINT ESTIMATES MATCH TO 3 DP: {ok}",
      f"guard for {a.arm}: {g[a.arm]['all']['verdict']}", ""]
print("\n".join(L))
