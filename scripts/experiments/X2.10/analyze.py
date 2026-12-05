#!/usr/bin/env python3
"""X2.10 analysis: arms vs a reference arm on held-out WY2020-21, from scorecard `score --series` output.

Per QA-passing catchment: nMAE, KGE, log NSE (scorecard), event / base-flow nMAE (whole-window mean as the
denominator, X0.7 mask), flashiness (std of hourly differences on event hours, sim / NWM), and the big-storm
volume ratio (runs of >= 12 event hours; top quartile by NWM volume; sim / NWM). Paired differences vs the
reference: per catchment -> basin median -> median over basins, with a basin-block bootstrap 90% CI.

    analyze.py --scored <dir with <arm>/<gage>/> --masks <X0.7 mask dir> --ref M4r --arms M4rb,G \
               [--param giuh_scale] [--out results/x210_giuh/summary_tables.md]
"""
import argparse
import ast
import json
from pathlib import Path

import numpy as np
import pandas as pd


def catchment_rows(scored: Path, masks: Path, arm: str) -> pd.DataFrame:
    rows = []
    for gd in sorted((scored / arm).iterdir()):
        g = gd.name
        info = json.loads((gd / "info.json").read_text())
        qa = info.get("qa_flag", {})
        qa = ast.literal_eval(qa) if isinstance(qa, str) else qa
        sv = pd.read_csv(gd / "score_valid.csv").set_index("cat_id")
        sd = gd / "series_valid"
        h = json.loads((sd / "series.json").read_text())
        mh = json.loads((masks / g / "baseflow_mask.json").read_text())
        n, cats = h["n_steps"], h["catchments"]
        x = np.fromfile(sd / "series.f32", np.float32).reshape(len(cats), 2, n).astype(float)
        m = np.fromfile(masks / g / "baseflow_mask.u8", np.uint8).reshape(len(mh["catchments"]), mh["n_steps"])
        m = m[:, h["k0"]:h["k1"] + 1]
        mi = {c: i for i, c in enumerate(mh["catchments"])}
        for i, c in enumerate(cats):
            if qa.get(c, False):
                continue
            q, s = x[i]
            mk = m[mi[c]]
            ok = np.isfinite(q) & (mk != 255)
            ev, bf = ok & (mk == 0), ok & (mk == 1)
            mu = q[ok].mean()
            r = {"arm": arm, "gage": g, "cat_id": c, "group": info.get("class"),
                 "nmae": sv.loc[c, "nmae"], "kge": sv.loc[c, "kge"], "log_nse": sv.loc[c, "log_nse"],
                 "nmae_ev": np.abs(s - q)[ev].mean() / mu, "nmae_bf": np.abs(s - q)[bf].mean() / mu}
            d_ev = ev[1:] & ev[:-1]
            r["flash"] = np.std(np.diff(s)[d_ev]) / max(np.std(np.diff(q)[d_ev]), 1e-12) if d_ev.sum() > 10 else np.nan
            e = np.flatnonzero(np.diff(np.r_[0, ev.astype(np.int8), 0]))
            segs = [(a, b) for a, b in zip(e[::2], e[1::2]) if b - a >= 12]
            if len(segs) >= 8:
                vq = np.array([q[a:b].sum() for a, b in segs])
                vs = np.array([s[a:b].sum() for a, b in segs])
                t = vq >= np.quantile(vq, 0.75)
                r["big"] = vs[t].sum() / vq[t].sum()
            rows.append(r)
    return pd.DataFrame(rows)


def paired(d: pd.DataFrame, arm: str, ref: str, col: str, rng) -> tuple:
    a = d[d.arm == arm].set_index(["gage", "cat_id"])[col]
    b = d[d.arm == ref].set_index(["gage", "cat_id"])[col]
    diff = (a - b.reindex(a.index)).dropna()
    bm = diff.groupby(level=0).median()
    if len(bm) == 0:
        return np.nan, np.nan, np.nan
    boots = [np.median(rng.choice(bm.values, len(bm))) for _ in range(2000)]
    return float(np.median(bm)), float(np.quantile(boots, 0.05)), float(np.quantile(boots, 0.95))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--scored", required=True)
    ap.add_argument("--masks", required=True)
    ap.add_argument("--ref", default="M4r")
    ap.add_argument("--arms", required=True)
    ap.add_argument("--param", help="extra calibrated parameter to summarize (CFE.<name> in params.csv)")
    ap.add_argument("--out")
    a = ap.parse_args()
    scored, masks = Path(a.scored), Path(a.masks)
    arms = [a.ref] + a.arms.split(",")
    d = pd.concat([catchment_rows(scored, masks, arm) for arm in arms])
    cols = ["nmae", "kge", "log_nse", "nmae_ev", "nmae_bf", "flash", "big"]
    L = [f"# held-out WY2020-21, QA-passing catchments, ref {a.ref}", "",
         "## Medians", "", d.groupby("arm")[cols].median().round(3).to_markdown(), ""]
    d["nonarid"] = ~d.group.str.startswith("arid")
    L += ["## Medians by class", "", d.groupby(["group", "arm"])[cols].median().round(3).to_markdown(), ""]
    rng = np.random.default_rng(0)
    L += [f"## Paired diff vs {a.ref} (basin median, 90% CI)", ""]
    hdr = "| arm | subset | basins | " + " | ".join(cols) + " |"
    L += [hdr, "|" + "---|" * (len(cols) + 3)]
    subsets = {"all": d, "non-arid": d[d.nonarid], "arid": d[~d.nonarid]}
    subsets |= {g: d[d.group == g] for g in sorted(d.group.unique())}
    for arm in arms[1:]:
        for name, sub in subsets.items():
            cells = []
            for c in cols:
                m, lo, hi = paired(sub, arm, a.ref, c, rng)
                cells.append(f"{m:+.3f} [{lo:+.3f}, {hi:+.3f}]")
            L.append(f"| {arm} | {name} | {sub[sub.arm == arm].gage.nunique()} | " + " | ".join(cells) + " |")
    if a.param:
        vals = []
        for arm in arms[1:]:
            for gd in sorted((scored / arm).iterdir()):
                p = pd.read_csv(gd / "params.csv")
                col = f"CFE.{a.param}"
                if col in p:
                    info = json.loads((gd / "info.json").read_text())
                    vals.append(pd.DataFrame({"arm": arm, "group": info.get("class"), a.param: p[col]}))
        if vals:
            v = pd.concat(vals)
            q = v.groupby(["arm", "group"])[a.param].describe(percentiles=[0.1, 0.5, 0.9])
            L += ["", f"## Fitted {a.param}", "", q.round(3).to_markdown(), ""]
    text = "\n".join(L) + "\n"
    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text(text)
        d.to_csv(Path(a.out).with_name("per_catchment.csv.gz"), index=False)
    print(text)


if __name__ == "__main__":
    main()
