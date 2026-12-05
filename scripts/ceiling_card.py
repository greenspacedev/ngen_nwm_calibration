"""X2.8 ceiling card (Q2.1, gate G2): where does held-out skill go, per catchment and by basin class?

Held-out (WY2020-21) nMAE vs the T2 target of the production method (M4) splits into three gaps:
  structure  oracle (C1o: calibrated on WY2020-21 itself) scored on WY2020-21. What CFE can't do even with
             the answer in hand: model structure plus forcing/target mismatch.
  transfer   ceiling (C1: calibrated on WY2018-19, heavy search, wide ranges) on WY2020-21, minus structure.
             Skill lost moving to other years with the best parameters we can find.
  search     M4 on WY2020-21 minus the ceiling: what M4's lighter search and narrower ranges leave behind.
total = structure + transfer + search = M4's held-out nMAE, per catchment. The same split is given for
1 - KGE, and low flows are compared by log NSE (Q2.4). Catchments that fail target QA (D1.8-D1.10) and
giant divides are left out, as in the scorecard.

usage: ceiling_card.py --m4 SCORE/t2m4 --ceil SCORE/ceil --oracle SCORE/oracle --ranges C1.toml --out DIR
(each score dir is a scorecard.py arm folder: <arm>/<gage>/score_{calib,valid}.csv + info.json)
"""

import argparse
import sys
import tomllib
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import scorecard as SC  # noqa: E402


def arm(d: Path) -> pd.DataFrame:
    """Per catchment x gage rows of one scorecard arm folder (held-out window, plus calib columns)."""
    df, info = SC.load(d.parent)
    df = df[df.arm == d.name].copy()
    calib = []
    for g in df.gage.unique():
        c = pd.read_csv(d / g / "score_calib.csv").set_index("cat_id")
        calib.append(c.add_suffix("_cw").assign(gage=g).reset_index())
    df = df.merge(pd.concat(calib), on=["cat_id", "gage"], how="left")
    return df.set_index(["gage", "cat_id"]), info


HELD_OUT = ("2019-10-01", "2021-09-30")  # WY2020-21: M4's and the ceiling's held-out window, the oracle's calibration window


def check_window(info: dict, d: Path, key: str):
    """Stop unless every basin of arm folder d was scored with its `key` window ("valid" for M4 and the
    ceiling, "calib" for the oracle) on WY2020-21: catches swapped --ceil / --oracle, or an oracle run whose
    method.toml lacks C1o's swapped period. Read from the run's method.toml, as scorecard.py score did."""
    bad = []
    for (a_, g), i in info.items():
        if a_ != d.name:
            continue
        run = Path(i["bundle"]).parent
        if not (run / "method.toml").exists():
            print(f"warning: {d.name} {g}: no {run / 'method.toml'}; scored window not checked", file=sys.stderr)
            continue
        s, e = SC.windows(run)[key]
        if not (s.startswith(HELD_OUT[0]) and e.startswith(HELD_OUT[1])):
            bad.append(f"{g} ({key} window {s} - {e})")
    if bad:
        raise SystemExit(f"{d}: expected the {key} window to be WY2020-21, but: " + ", ".join(bad))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for k in ("m4", "ceil", "oracle", "ranges", "out"):
        ap.add_argument(f"--{k}", required=True)
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    m4, m4_info = arm(Path(a.m4))
    ce, ce_info = arm(Path(a.ceil))
    orc, orc_info = arm(Path(a.oracle))
    for inf, d, key in ((m4_info, a.m4, "valid"), (ce_info, a.ceil, "valid"), (orc_info, a.oracle, "calib")):
        check_window(inf, Path(d), key)
    idx = m4.index.intersection(ce.index).intersection(orc.index)
    keep = idx[(m4.loc[idx, "qa_ok"] & ce.loc[idx, "qa_ok"]).to_numpy()]
    d = pd.DataFrame(index=keep)
    d["group"] = m4.loc[keep, "group"]
    # oracle: its calibration window is WY2020-21, so its "_cw" scores are the held-out years
    for name, col in (("nmae", "nmae"), ("1-kge", "kge")):
        f = (lambda s: s) if name == "nmae" else (lambda s: 1 - s)
        d[f"{name}_m4"] = f(m4.loc[keep, col])
        d[f"{name}_ceil"] = f(ce.loc[keep, col])
        d[f"{name}_structure"] = f(orc.loc[keep, f"{col}_cw"])
        d[f"{name}_transfer"] = d[f"{name}_ceil"] - d[f"{name}_structure"]
        d[f"{name}_search"] = d[f"{name}_m4"] - d[f"{name}_ceil"]
    # pure search on the calibration window (same years, same objective): M4 vs ceiling
    d["nmae_cw_m4"], d["nmae_cw_ceil"] = m4.loc[keep, "nmae_cw"], ce.loc[keep, "nmae_cw"]
    d["log_nse_m4"], d["log_nse_ceil"] = m4.loc[keep, "log_nse"], ce.loc[keep, "log_nse"]
    d["log_nse_oracle"] = orc.loc[keep, "log_nse_cw"]
    d.to_csv(out / "per_catchment.csv")

    ranges = tomllib.loads(Path(a.ranges).read_text())["calibrate"]["params"]["CFE"]
    peg = {}
    for (arm_name, g), i in ce_info.items():
        # SC.load reads every arm in the folder (the oracle too): only the ceiling's own basins
        if arm_name != Path(a.ceil).name:
            continue
        p = pd.read_csv(Path(a.ceil) / g / "params.csv")
        peg[g] = SC.pegged(p, ranges)

    def card(sel: pd.DataFrame) -> dict:
        r = {"catchments": len(sel), "basins": sel.index.get_level_values(0).nunique()}
        for name in ("nmae", "1-kge"):
            # catchments with all three parts finite, so the parts and the total cover the same catchments
            parts = [f"{name}_{part}" for part in ("structure", "transfer", "search")]
            s = sel[np.isfinite(sel[parts + [f"{name}_m4"]]).all(axis=1)]
            t = s[f"{name}_m4"]
            r[f"{name} catchments"] = len(s)
            for part in ("structure", "transfer", "search"):
                r[f"{name} {part}"] = s[f"{name}_{part}"].median()
                # share of the total gap, from the summed gaps (medians of parts don't add up)
                r[f"{name} {part} share"] = s[f"{name}_{part}"].sum() / t.sum() if t.sum() else np.nan
            r[f"{name} total (M4)"] = t.median()
        r["nmae calib window: M4 / ceiling"] = f"{sel.nmae_cw_m4.median():.3f} / {sel.nmae_cw_ceil.median():.3f}"
        r["log NSE M4 / ceiling / oracle"] = (f"{sel.log_nse_m4.median():.2f} / {sel.log_nse_ceil.median():.2f} / "
                                              f"{sel.log_nse_oracle.median():.2f}")
        gs = sel.index.get_level_values(0).unique()
        r["params at C1 bounds"] = np.nanmedian([peg.get(g, np.nan) for g in gs])
        return r

    rows = {"all": card(d)} | {g: card(s) for g, s in d.groupby("group")}
    t = pd.DataFrame(rows).T
    t.to_csv(out / "card.csv")
    fmt = lambda v: f"{v:.3f}" if isinstance(v, (float, np.floating)) else str(v)
    cols = ["catchments", "nmae catchments", "basins", "nmae total (M4)", "nmae structure", "nmae transfer", "nmae search",
            "nmae structure share", "nmae transfer share", "nmae search share", "nmae calib window: M4 / ceiling",
            "log NSE M4 / ceiling / oracle", "params at C1 bounds"]
    md = ["# X2.8 ceiling card (T2, B-dev)", "",
          "Held-out WY2020-21 nMAE vs the T2 target, split per catchment: structure (oracle C1o on its own years), "
          "transfer (ceiling C1 minus oracle), search (M4 minus ceiling). Medians per class; shares are of the summed "
          "gaps. QA-passing catchments only. 1 - KGE split in `card.csv`.", "",
          "| class | " + " | ".join(cols) + " |", "|---" * (len(cols) + 1) + "|"]
    for k, r in t.iterrows():
        md.append(f"| {k} | " + " | ".join(fmt(r[c]) for c in cols) + " |")
    neg = (d.nmae_search.dropna() < -0.02).mean()
    md += ["", f"Search gap below -0.02 (M4 beats the ceiling held-out; ceiling overfits WY2018-19) in {neg:.0%} of "
               "catchments."]
    (out / "card.md").write_text("\n".join(md) + "\n")
    print("\n".join(md))


if __name__ == "__main__":
    main()
