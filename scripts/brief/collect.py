"""Collect ngencal run results into one table for the brief's figures and tables.

A results folder holds copies of ngencal run folders (sync_sweep.sh): <root>/<run>/{state.json,
classify.json, eval.json, eval_per_catchment.csv, best_params.csv, screen/...} and
<root>/_targets/<gage>/target_check.csv (the QA flag behind the medians).

    basins(root)      one row per basin (T1 and per-basin dots)
    catchments(root)  one row per catchment x variant x window, with the QA flag
"""

import json
from pathlib import Path

import pandas as pd

CLASS_ORDER = ["snow", "mixed snow/rain", "rain", "flat/ag", "arid (snowmelt)", "arid-like", "arid (rain-fed)"]
# Display groups that override the classifier for the brief (the class column keeps the classifier's label).
# Martin Ck: NWM runoff is 17% of P (classifier: mixed), but NWM's inflow there is 91% bucket and it
# fails calibration exactly like Susie Ck (results/arid_mechanism/summary.md section 3). Decided 2026-11-30.
GROUP_OVERRIDE = {"10329500": "arid-like"}
EPHEMERAL_ZERO_DAYS = 0.9
# Subset area vs the gage's USGS drainage area (CAMELS area_gages2). Outside this band the NGIAB subset
# doesn't drain to the gage as USGS defines it (2026-11-30: West Canyon UT 0.19, Corral Gulch CO 0.56),
# so NWM-vs-USGS and model-vs-USGS comparisons are invalid: those columns are blanked. Catchment-level
# comparisons vs NWM stay valid (NWM's target is per catchment via the crosswalk), so the basin stays in
# the KGE-vs-NWM figures and medians. Only ephemeral gages are excluded outright.
AREA_RATIO_OK = (0.8, 1.25)
CLASS_SHORT = {"snow": "snow", "mixed snow/rain": "mixed", "rain": "rain", "flat/ag": "flat/ag",
               "arid (snowmelt)": "arid snowmelt", "arid-like": "arid-like", "arid (rain-fed)": "arid rain-fed"}
NAMES = {"02450250": "Sipsey Fk AL", "03180500": "Greenbrier WV", "04296000": "Black R VT",
         "05592050": "Robinson Ck IL", "10154200": "Provo R UT", "12020000": "Chehalis WA",
         "10321590": "Susie Ck NV", "10329500": "Martin Ck NV", "09512280": "Cave Ck AZ",
         "03340800": "Big Raccoon Ck IN"}
ORIGINAL_TEST = set(NAMES) - {"03340800"}


def short_name(n: str) -> str:
    """'LITTLE RIVER NEAR MARYVILLE, TN' -> 'Little River TN'."""
    n = n.replace(".", "")
    if "," in n:
        state = n.rsplit(",", 1)[-1].strip().split()[0][:2].upper()
    else:  # e.g. 'LOS GATOS C AB NUNEZ CYN NR COALINGA CA': state code as the last word
        last = n.split()[-1]
        state = last.upper() if len(last) == 2 and last.isalpha() else ""
    head = n
    for sep in (" NEAR ", " NR ", " AT ", " AB ", " ABV ", " BLW ", " BL ", " BELOW ", " ABOVE "):
        i = head.upper().find(sep)
        if i > 0:
            head = head[:i]
    head = head.title().replace("River", "R").replace("Creek", "Ck").replace(" C ", " Ck ").replace("Fork", "Fk").replace(" Rv", " R").replace(" Cr ", " Ck ")
    if head.endswith(" C") or head.endswith(" Cr"):
        head = head.rsplit(" ", 1)[0] + " Ck"
    return f"{head} {state}".strip()


def names(sweep_csv: Path | None) -> dict:
    out = dict(NAMES)
    if sweep_csv and Path(sweep_csv).exists():
        n = pd.read_csv(sweep_csv, dtype={"gauge_id": str})
        for g, nm in zip(n.gauge_id, n.gauge_name):
            out.setdefault(g, short_name(nm))
    return out


def run_dirs(root: Path, exclude=()):
    for d in sorted(Path(root).glob("sweep-*")):
        st = json.loads((d / "state.json").read_text())
        if st["steps"].get("evaluate", {}).get("status") != "done":
            continue  # unfinished run
        if st["gage"] in exclude:
            continue
        yield d, st


def basins(root: Path, sweep_csv: Path | None = None, exclude=()) -> pd.DataFrame:
    nm = names(sweep_csv)
    usgs_area = {}
    if sweep_csv and Path(sweep_csv).exists():
        s = pd.read_csv(sweep_csv, dtype={"gauge_id": str})
        usgs_area = dict(zip(s.gauge_id, s.area_gages2))
    rows = []
    for d, st in run_dirs(root, exclude):
        g = st["gage"]
        c = json.loads((d / "classify.json").read_text())
        e = json.loads((d / "eval.json").read_text())
        k = e["catchment_kge_median"]
        rows.append({
            "gage": g, "basin": nm.get(g, g), "class": c["class"], "group": GROUP_OVERRIDE.get(g, c["class"]), "origin": "test basin" if g in ORIGINAL_TEST else "CAMELS",
            "catchments": c["catchments"], "area_km2": c["area_km2"], "scored": e["catchments_scored"],
            "runoff_ratio": c["runoff_ratio"], "usgs_zero_days": c.get("usgs_zero_flow_days"),
            # ephemeral: the gage is dry almost always, so KGE (vs USGS, and vs NWM's near-zero target)
            # is undefined or meaningless; such basins are tabled but left out of KGE figures/medians
            "ephemeral": bool((c.get("usgs_zero_flow_days") or 0) >= EPHEMERAL_ZERO_DAYS), "peak_swe_mm": c["nwm_peak_swe_mm"],
            "kge_calib_before": k["calib_baseline"], "kge_calib_after": k["calib_calibrated"],
            "kge_valid_before": k["valid_baseline"], "kge_valid_after": k["valid_calibrated"],
            "et_ratio_valid": e.get("et_ratio_valid_median"),
            "usgs_valid_nwm": e.get("usgs_daily_kge_valid", {}).get("nwm"),
            "usgs_valid_after": e.get("usgs_daily_kge_valid", {}).get("calibrated"),
            "usgs_calib_nwm": e.get("usgs_daily_kge_calib", {}).get("nwm"),
            "usgs_calib_after": e.get("usgs_daily_kge_calib", {}).get("calibrated"),
            "usgs_coverage_valid": e.get("usgs_coverage_valid"),
            # hourly KGE vs USGS (hourly mean of 15-min discharge), held-out; only in variant results
            # (overlay_variant.py from rerun_eval.py)
            "usgs_hourly_valid_nwm": e.get("usgs_hourly_kge_valid", {}).get("nwm"),
            "usgs_hourly_valid_after": e.get("usgs_hourly_kge_valid", {}).get("calibrated"),
            "screen_selected": len(st["steps"].get("screen", {}).get("selected", [])),
        })
    df = pd.DataFrame(rows)
    if len(df):
        df["usgs_area_km2"] = df.gage.map(usgs_area)
        df["area_ratio"] = df.area_km2 / df.usgs_area_km2
        df["bad_subset"] = df.area_ratio.notna() & ~df.area_ratio.between(*AREA_RATIO_OK)
        for c in ("usgs_valid_nwm", "usgs_valid_after", "usgs_calib_nwm", "usgs_calib_after",
                  "usgs_hourly_valid_nwm", "usgs_hourly_valid_after"):
            df.loc[df.bad_subset, c] = float("nan")
        df["excluded"] = df.ephemeral
    if len(df):
        df["class_k"] = df["group"].map(lambda c: CLASS_ORDER.index(c) if c in CLASS_ORDER else 99)
        df = df.sort_values(["class_k", "basin"]).drop(columns="class_k").reset_index(drop=True)
    return df


def catchments(root: Path, exclude=()) -> pd.DataFrame:
    out = []
    for d, st in run_dirs(root, exclude):
        g = st["gage"]
        p = pd.read_csv(d / "eval_per_catchment.csv")
        tc = pd.read_csv(Path(root) / "_targets" / g / "target_check.csv").set_index("divide_id")["flag"]
        p["flag"] = p.cat_id.map(tc).fillna(True).astype(bool)
        p["gage"] = g
        p["class"] = json.loads((d / "classify.json").read_text())["class"]
        p["group"] = GROUP_OVERRIDE.get(g, p["class"].iat[0] if len(p) else None)
        out.append(p)
    return pd.concat(out, ignore_index=True) if out else pd.DataFrame()
