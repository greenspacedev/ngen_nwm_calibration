"""Summarise the orphan-absorption test: paired runs orphtest-k2-<gage> and orphtest-orph-<gage>.

Per gauge, held-out (WY2020-21) numbers from each run's eval.json, unrouted outlet sums:
USGS daily KGE and volume ratio of the calibrated model and of the summed NWM targets, plus the
median catchment KGE against the run's own targets. Prints a table and writes it as csv.

Usage: python scripts/orphan_test_summary.py <workspace> <out.csv>
"""

import json
import sys
from pathlib import Path

import pandas as pd


def main():
    ws, out = Path(sys.argv[1]), Path(sys.argv[2])
    rows = []
    for d in sorted((ws / "runs").glob("orphtest-k2-*")):
        g = d.name.rsplit("-", 1)[1]
        r = {"gage": g}
        for arm in ("k2", "orph"):
            f = ws / "runs" / f"orphtest-{arm}-{g}" / "state.json"
            if not f.exists():
                continue
            st = json.loads(f.read_text())["steps"]
            ev = st.get("evaluate", {}).get("eval")
            if not ev:
                continue
            r[f"{arm}_usgs_kge"] = ev.get("usgs_daily_kge_valid", {}).get("calibrated")
            r[f"{arm}_usgs_vol"] = ev.get("usgs_volume_ratio_valid", {}).get("calibrated")
            r[f"{arm}_nwm_usgs_kge"] = ev.get("usgs_daily_kge_valid", {}).get("nwm")
            r[f"{arm}_nwm_usgs_vol"] = ev.get("usgs_volume_ratio_valid", {}).get("nwm")
            r[f"{arm}_cat_kge"] = ev["catchment_kge_median"]["valid_calibrated"]
            r[f"{arm}_cats_scored"] = ev["catchments_scored"]
            if arm == "orph":
                r["orphans_added"] = st.get("targets", {}).get("orphan_reaches")
        rows.append(r)
    t = pd.DataFrame(rows)
    t.to_csv(out, index=False)
    pd.set_option("display.width", 200)
    print(t.to_string(index=False))
    both = t.dropna(subset=["k2_usgs_kge", "orph_usgs_kge"])
    if len(both):
        dk = both.orph_usgs_kge - both.k2_usgs_kge
        vol_err = lambda v: (v - 1).abs()  # noqa: E731
        closer = (vol_err(both.orph_usgs_vol) < vol_err(both.k2_usgs_vol)).sum()
        print(f"\n{len(both)} gauges: USGS daily KGE median {both.k2_usgs_kge.median():.3f} -> "
              f"{both.orph_usgs_kge.median():.3f} (better in {(dk > 0).sum()}); volume median "
              f"{both.k2_usgs_vol.median():.3f} -> {both.orph_usgs_vol.median():.3f} (closer to 1 in {closer}); "
              f"NWM-target volume {both.k2_nwm_usgs_vol.median():.3f} -> {both.orph_nwm_usgs_vol.median():.3f}")


if __name__ == "__main__":
    main()
