"""Cross-basin table from results/basins/<gage>.json (written by run_basin.py).

Usage: uv run --no-project --with pandas python scripts/summarize_basins.py
Writes results/basins/summary.md and prints it.
"""

import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
NAMES = {
    "10154200": "Provo R, UT (snowmelt)",
    "02450250": "Sipsey Fork, AL (humid, flashy)",
    "04296000": "Black R, VT (snow/rain)",
    "03180500": "Greenbrier R, WV (Appalachian)",
    "05592050": "Robinson Ck, IL (Midwest ag)",
    "12020000": "Chehalis R, WA (Pacific NW rain)*",
}


def gap_closed(before, after):
    """Share of the gap to a perfect KGE (1.0) that calibration closed."""
    return (after - before) / (1 - before) if before < 1 else float("nan")


def main():
    rows = []
    for f in sorted((ROOT / "results" / "basins").glob("*.json")):
        s = json.loads(f.read_text())
        o = s.get("outlet_kge", {})
        # one exclusion rule for every basin: ratio flag OR target runoff above precipitation
        tc = pd.read_csv(ROOT / "data" / "nwm" / f"gage-{s['gage']}" / "target_check.csv", index_col=0)
        bad = tc.flag | (tc["runoff_over_precip"] > 1 if "runoff_over_precip" in tc else False)
        pc = pd.read_csv(ROOT / "runs" / f"calib15_{s['gage']}" / "eval" / "per_catchment.csv")
        pc = pc[~pc.cat_id.isin(tc.index[bad])]
        k = {f"{p}_{q}": v for (p, q), v in pc.groupby(["period", "params"]).KGE.median().items()}
        s["flagged_targets"] = sorted(tc.index[bad])
        rows.append({
            "Basin": NAMES.get(s["gage"], s["gage"]),
            "Gage": s["gage"],
            "Catch.": s["catchments"],
            "km2": round(s["area_km2"]),
            "Flagged": len(s.get("flagged_targets", [])),
            "Catchment KGE train": f"{k.get('calibration_baseline', float('nan')):.2f} -> {k.get('calibration_calibrated', float('nan')):.2f}",
            "Catchment KGE unseen": f"{k.get('validation_baseline', float('nan')):.2f} -> {k.get('validation_calibrated', float('nan')):.2f}",
            "Gap closed unseen": f"{gap_closed(k.get('validation_baseline', 1), k.get('validation_calibrated', 1)):.0%}",
            "Outlet KGE vs NWM unseen": f"{o.get('validation_baseline_vs_NWM', float('nan')):.2f} -> {o.get('validation_calibrated_vs_NWM', float('nan')):.2f}",
            "Outlet vs USGS unseen (NWM)": f"{o.get('validation_calibrated_vs_USGS', float('nan')):.2f} ({o.get('validation_NWM_vs_USGS', float('nan')):.2f})",
            "Routing ceiling unseen": (f"{s['routing_ceiling_kge']['validation']:.2f} ({s.get('routing_lag_h', 0):+d} h)"
                                       if "routing_ceiling_kge" in s else ""),
            "Top 3 screened": ", ".join(p.split(".")[1] for p in s.get("screen_top10", [])[:3]),
            "Minutes": s.get("total_minutes"),
        })
    df = pd.DataFrame(rows)
    md = ["# Cross-basin results: per-catchment calibration of NextGen to NWM", "",
          "Catchment KGE: median over catchments, inflow vs NWM, excluding catchments whose NWM target is "
          "implausible (Flagged: implied runoff outside 1/3-3x the basin median, or above the catchment's "
          "precipitation; a crosswalk boundary mismatch). "
          "Train = WY2018-19, unseen = WY2020-21. Gap closed = share of the distance to KGE 1 "
          "removed by calibration. Outlet: routed with t-route, vs NWM streamflow; USGS for reference "
          "(NWM's own KGE vs USGS in parentheses). Routing ceiling = NWM's own inflow routed by "
          "t-route vs NWM's outlet (timing offset in parentheses): the best the outlet can do with perfect "
          "catchments. Same 15 parameters and ranges everywhere; "
          "bmi-driver engine for screening and calibration, ngen + t-route for evaluation.", "",
          df.to_markdown(index=False), "",
          "\\* Gage 12020000 in the hydrofabric sits on the flowpath of upstream gage 12020525 (NWM agrees: "
          "its 12020000 reach is further downstream), so the subset drains to 12020525 (141 km2) and the USGS "
          "column uses 12020525, whose record covers 58% of the period."]
    out = ROOT / "results" / "basins" / "summary.md"
    out.write_text("\n".join(md) + "\n")
    print("\n".join(md))


if __name__ == "__main__":
    main()
