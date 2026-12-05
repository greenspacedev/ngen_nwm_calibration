"""Basin class from cheap diagnostics, before any calibration (the methodology's calibration strategy §2).

Rules (thresholds in the method's [classify]; first guesses, not tuned):
    arid     NWM runoff / precipitation < arid_runoff_ratio, or NWM ET / precipitation > arid_et_ratio
             subclass snowmelt-arid when NWM peak SWE >= mixed_mm, else rain-fed
    snow     NWM mean water-year peak SWE >= snow_mm
    mixed    peak SWE >= mixed_mm
    rain     everything else (humid rain)
    giant    divide area > giant_km2 (default 1000; D1.5): overrides the above per catchment. Mostly
             cross-border land lumped into one divide; calibrated to its (orphan-absorbed) target but
             reported apart in the scorecard and never used as a regionalization donor
Applied to the basin (area-weighted means) and to each catchment. Flat/agricultural is not
detected yet (needs hydrofabric slope and land-cover attributes).
"""

import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd


def _class(peak, ro, et, c):
    if ro < c["arid_runoff_ratio"] or et > c["arid_et_ratio"]:
        return "arid (snowmelt)" if peak >= c["mixed_mm"] else "arid (rain-fed)"
    if peak >= c["snow_mm"]:
        return "snow"
    if peak >= c["mixed_mm"]:
        return "mixed snow/rain"
    return "rain"


def classify(basin: Path, nwm: Path, usgs_daily: Path, method: dict) -> dict:
    c = method["classify"]
    tc = pd.read_csv(nwm / "target_check.csv").set_index("divide_id")
    land = pd.read_csv(nwm / "land_check.csv").set_index("divide_id")
    peak_cols = [k for k in land.columns if k.startswith("peak_swe_WY")]
    peak = land[peak_cols].mean(axis=1)  # NWM mean water-year peak SWE per catchment
    df = tc.join(peak.rename("peak_swe_mm"), how="left")
    a = df["area_km2"]
    w = lambda s: float(np.nansum(s * a) / np.nansum(a[s.notna()]))  # noqa: E731
    P, Q, ET = w(df["precip_mm_yr"]), w(df["runoff_mm_yr"]), w(df["nwm_et_mm_yr"])
    pk = w(df["peak_swe_mm"])
    basin_class = _class(pk, Q / P, ET / P, c)
    giant_km2 = c.get("giant_km2", 1000.0)
    per = ["giant" if r.area_km2 > giant_km2 else
           _class(r.peak_swe_mm, r.runoff_mm_yr / r.precip_mm_yr, r.nwm_et_mm_yr / r.precip_mm_yr, c)
           for r in df.itertuples()]
    counts = pd.Series(per).value_counts().to_dict()
    gpkg = next((basin / "config").glob("*_subset.gpkg"))
    con = sqlite3.connect(gpkg)
    try:
        lakes = con.execute("select count(*) from lakes").fetchone()[0]
    except sqlite3.Error:
        lakes = 0
    con.close()
    zero = None
    if usgs_daily.exists():
        u = pd.read_csv(usgs_daily, index_col=0)["q_cms"]
        zero = float((u <= 0.001).mean()) if len(u) else None
    flagged = int(df["flag"].sum())
    budget_frac = float(df["flag_budget"].mean()) if "flag_budget" in df else float("nan")

    warnings, suggestions = [], []
    if basin_class.startswith("arid"):
        warnings.append(f"{basin_class} basin: the standard method failed in all three arid test basins "
                        "(held-out catchment KGE below 0); running as normal")
    if budget_frac >= c["budget_fail_warn"]:
        suggestions.append(f"{budget_frac:.0%} of catchments fail the NWM budget check: per-catchment targets are "
                           "unreliable here; consider --targets budget (clusters: planned)")
    giants = df.index[df["area_km2"] > giant_km2].tolist()
    if giants:
        warnings.append(f"{len(giants)} giant divide(s) > {giant_km2:.0f} km2 (class 'giant', D1.5): calibrated, "
                        "reported apart: " + ", ".join(giants[:5]) + (" ..." if len(giants) > 5 else ""))
    if lakes:
        warnings.append(f"{lakes} lake/reservoir feature(s): not a tested class yet")
    return {
        "class": basin_class,
        "catchments": len(df),
        "area_km2": round(float(a.sum()), 1),
        "precip_mm_yr": round(P), "nwm_runoff_mm_yr": round(Q), "nwm_et_mm_yr": round(ET),
        "runoff_ratio": round(Q / P, 3), "et_ratio": round(ET / P, 3),
        "nwm_peak_swe_mm": round(pk, 1),
        "usgs_zero_flow_days": None if zero is None else round(zero, 3),
        "lakes": int(lakes),
        "flagged_targets": flagged,
        "budget_fail_frac": round(budget_frac, 3),
        "catchment_classes": counts,
        "giant_divides": giants,
        "warnings": warnings,
        "suggestions": suggestions,
    }


def describe(c: dict) -> list:
    """Lines for `ngencal classify`."""
    zero = "n/a" if c["usgs_zero_flow_days"] is None else f"{c['usgs_zero_flow_days']:.0%}"
    lines = [
        f"class            {c['class']}",
        f"size             {c['catchments']} catchments, {c['area_km2']} km2, {c['lakes']} lakes",
        f"water (NWM)      P {c['precip_mm_yr']} mm/yr, runoff {c['nwm_runoff_mm_yr']} ({c['runoff_ratio']:.0%} of P), "
        f"ET {c['nwm_et_mm_yr']} ({c['et_ratio']:.0%} of P)",
        f"snow (NWM)       mean water-year peak SWE {c['nwm_peak_swe_mm']} mm",
        f"USGS zero days   {zero}",
        f"target checks    {c['flagged_targets']} flagged, {c['budget_fail_frac']:.0%} fail the budget check",
        "catchments       " + ", ".join(f"{k} {v}" for k, v in c["catchment_classes"].items()),
    ]
    lines += [f"! {w}" for w in c["warnings"]] + [f"> {s}" for s in c["suggestions"]]
    return lines
