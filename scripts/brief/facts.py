"""Key numbers for the brief's prose, computed from the synced sweep runs (collect.py) so the text
never carries a hand-typed number. Writes <out>.json; brief.typ reads it.

usage: facts.py <results folder> --sweep-csv <basin list> --out results/brief/facts
"""

import argparse
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from collect import CLASS_SHORT, basins  # noqa: E402

MEAN_FLOW_KGE = 1 - 2 ** 0.5
ARID = {"arid (snowmelt)", "arid (rain-fed)", "arid-like"}


def r2(x):
    return None if x is None or not np.isfinite(x) else round(float(x), 2)


def summary(d):
    v = d.kge_valid_after
    return {"basins": int(len(d)), "catchments": int(d.scored.sum()),
            "median": r2(v.median()), "min": r2(v.min()), "max": r2(v.max()),
            "beat_benchmark": int((v > MEAN_FLOW_KGE).sum()), "above_half": int((v >= 0.5).sum()),
            "median_before": r2(d.kge_valid_before.median()),
            "nwm_usgs_median": r2(d.usgs_valid_nwm.median()), "ours_usgs_median": r2(d.usgs_valid_after.median())}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("root")
    ap.add_argument("--sweep-csv")
    ap.add_argument("--exclude", nargs="*", default=[])
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    b = basins(Path(a.root), a.sweep_csv, set(a.exclude))
    ok = b[~b.excluded]
    arid = ok[ok.group.isin(ARID)]
    other = ok[~ok.group.isin(ARID)]
    f = {
        "n_run": int(len(b)), "n_scored": int(len(ok)), "n_catchments": int(ok.scored.sum()),
        "excluded": [{"basin": r.basin, "why": "ephemeral gage"} for r in b[b.excluded].itertuples()],
        "no_usgs": [f"{r.basin} ({r.area_ratio:.2f}x)" for r in b[b.bad_subset & ~b.excluded].itertuples()],
        "n_camels": int((ok.origin == "CAMELS").sum()), "n_test": int((ok.origin != "CAMELS").sum()),
        "non_arid": summary(other), "arid": summary(arid),
        "groups": {CLASS_SHORT.get(g, g): summary(d) for g, d in ok.groupby("group", sort=False)},
        # arid basins where NWM itself fits the gage (daily KGE >= 0.5) vs where it doesn't (< 0)
        "arid_nwm_good": [f"{r.basin} ({r.usgs_valid_nwm:.2f})" for r in arid.itertuples()
                          if np.isfinite(r.usgs_valid_nwm) and r.usgs_valid_nwm >= 0.5],
        "arid_nwm_poor": [f"{r.basin} ({r.usgs_valid_nwm:.2f})" for r in arid.itertuples()
                          if np.isfinite(r.usgs_valid_nwm) and r.usgs_valid_nwm < 0],
        "corr_kge_vs_log_runoff": r2(np.corrcoef(np.log(ok.runoff_ratio), ok.kge_valid_after.clip(lower=-1))[0, 1])
        if len(ok) > 2 else None,
    }
    Path(a.out + ".json").write_text(json.dumps(f, indent=1))
    print(json.dumps({k: f[k] for k in ("n_run", "n_scored", "non_arid", "arid")}, indent=1))


if __name__ == "__main__":
    main()
