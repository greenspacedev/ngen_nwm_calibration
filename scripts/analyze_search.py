"""Summarize search_matrix.py output: held-out skill by DDS budget and number of seeds, paired per
catchment against the short-budget control (single seed), QA-passing catchments only.

usage: analyze_search.py search_matrix.csv --split-file split.csv --control short:b1_control --out folder

Budgets (calls per catchment): long:seedK@N = N iterations x 1 seed (3 replicates, averaged);
long:best3 = 3 x N_long; short:<replicate> = N_short x 1; short:best3 = 3 x N_short.
"""

import argparse
import re
from pathlib import Path

import numpy as np
import pandas as pd

ARID = {"arid (snowmelt)", "arid (rain-fed)", "arid-like"}


def bk(k):
    return k / (2 - k)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("matrix")
    ap.add_argument("--split-file", required=True)
    ap.add_argument("--control", default="short:b1_control")
    ap.add_argument("--short-iterations", type=int, default=500)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    m = pd.read_csv(a.matrix, dtype={"gage": str})
    m = m[~m.qa_flag]
    sp = pd.read_csv(a.split_file, dtype=str).set_index("gage")
    m["band"] = np.where(m.gage.map(sp.group).isin(ARID), "arid", "non-arid")

    def cfg(s):
        if (x := re.match(r"long:seed(\d+)@(\d+)", s)):
            return f"{int(x.group(2))} x 1", int(x.group(2))
        if s == "long:best3":
            return "long x best of 3", None
        if s == "short:best3":
            return f"{a.short_iterations} x best of 3", 3 * a.short_iterations
        return f"{a.short_iterations} x 1", a.short_iterations
    m["config"] = m["set"].map(lambda s: cfg(s)[0])
    long_n = max(int(re.match(r"long:seed\d+@(\d+)", s).group(1)) for s in m["set"].unique() if s.startswith("long:seed"))
    m["config"] = m.config.replace("long x best of 3", f"{long_n} x best of 3")
    calls = {f"{long_n} x best of 3": 3 * long_n}
    rows = []
    for w in ("calib", "valid"):
        mw = m[m.window == w]
        ctl = mw[mw["set"] == a.control].set_index(["gage", "cat_id"]).kge
        # replicate-averaged score per catchment and config (single-seed configs have 3 replicates)
        per = mw.groupby(["config", "band", "gage", "cat_id"]).kge.apply(lambda k: bk(k).mean()).rename("b").reset_index()
        per["d"] = per.b - bk(ctl.reindex(pd.MultiIndex.from_frame(per[["gage", "cat_id"]]))).values
        for (c, band), g in list(per.groupby(["config", "band"])) + [((c, "all"), g) for c, g in per.groupby("config")]:
            n_it = int(c.split(" x ")[0])
            rows.append({"window": w, "config": c, "band": band,
                         "calls": calls.get(c, n_it * (3 if "best" in c else 1)),
                         "median_bkge": round(g.b.median(), 3), "median_d_bkge_vs_control": round(g.d.median(), 4), "mean_d_bkge": round(g.d.mean(), 4),
                         "share_better": round((g.d > 0.05).mean(), 3), "share_worse": round((g.d < -0.05).mean(), 3)})
    t = pd.DataFrame(rows).sort_values(["window", "band", "calls", "config"])
    t.to_csv(out / "search_effort.csv", index=False)
    pd.set_option("display.width", 200)
    print(t.to_string(index=False))


if __name__ == "__main__":
    main()
