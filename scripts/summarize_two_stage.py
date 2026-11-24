"""Two-stage vs flow-only (calib15) calibration on the six basins.

Reads runs/calib15_<id>/eval, runs/stage2_<id>/eval (evaluate.py) and runs/noah_swe2_<id>
(compare_noah_swe.py with variants calib15 and two_stage). Flagged targets (results/basins/<id>.json)
are left out of catchment medians. Writes results/two_stage/summary.csv and prints the tables.

Usage: python scripts/summarize_two_stage.py
"""

import json
import re
from pathlib import Path

import numpy as np
import pandas as pd
import xarray as xr

ROOT = Path(__file__).resolve().parent.parent
BASINS = {"10154200": "Provo UT", "04296000": "Black R VT", "12020000": "Chehalis WA",
          "03180500": "Greenbrier WV", "05592050": "Robinson Ck IL", "02450250": "Sipsey AL"}


def outlet_kge(summary_txt: Path) -> dict:
    """Validation-period outlet KGE vs NWM from evaluate.py's summary.txt (calibrated row)."""
    txt = summary_txt.read_text().split("== 3.")[1].split("== 4.")[0]
    per, out = None, {}
    for line in txt.splitlines():
        parts = line.split()
        if parts and parts[0] in ("calibration", "validation"):
            per, parts = parts[0], parts[1:]
        if per and len(parts) >= 4 and parts[1] == "vs":
            out[f"{per}_{parts[0]}_vs_{parts[2]}"] = float(parts[3])
    return out


def main():
    rows = []
    for g, name in BASINS.items():
        flagged = json.loads((ROOT / "results" / "basins" / f"{g}.json").read_text()).get("flagged_targets", [])
        r = {"basin": name}
        for tag, run in [("flow_only", f"calib15_{g}"), ("two_stage", f"stage2_{g}")]:
            pc = pd.read_csv(ROOT / "runs" / run / "eval" / "per_catchment.csv")
            pc = pc[(pc.params == "calibrated") & ~pc.cat_id.isin(flagged)]
            for per in ("calibration", "validation"):
                r[f"cat_kge_{per[:5]}_{tag}"] = pc[pc.period == per].KGE.median()
            o = outlet_kge(ROOT / "runs" / run / "eval" / "summary.txt")
            r[f"outlet_kge_valid_{tag}"] = o.get("validation_calibrated_vs_NWM", np.nan)
            r[f"outlet_kge_valid_usgs_{tag}"] = o.get("validation_calibrated_vs_USGS", np.nan)
        m = pd.read_csv(ROOT / "runs" / f"noah_swe2_{g}" / "metrics.csv")
        m = m[~m.cat_id.isin(flagged)]
        for v in ("baseline", "calib15", "two_stage"):
            mv = m[m.variant == v]
            tag = {"calib15": "flow_only"}.get(v, v)
            r[f"et_ratio_{tag}"] = (mv.et_cfe_mm_yr / mv.et_nwm_mm_yr).median()
            r[f"swe_kge_{tag}"] = mv.swe_kge.median()
            r[f"meltout_days_{tag}"] = mv.meltout_days.median()
            # perpetual snow: Aug-Sep SWE above 50 mm in a catchment where NWM has none
            s = xr.open_dataset(ROOT / "runs" / f"noah_swe2_{g}" / f"{v}.nc")["SNEQV"]
            late = s.sel(time=s.time.dt.month.isin([8, 9])).sel(time=slice("2019-08-01", None)).max("time")
            r[f"glaciers_{tag}"] = int((late > 50).sum())
        st1 = ROOT / "runs" / f"stage1_{g}" / "best_params.csv"
        r["stage1_catchments"] = len(pd.read_csv(st1)) if st1.exists() else 0
        rows.append(r)
    d = pd.DataFrame(rows).set_index("basin")
    out = ROOT / "results" / "two_stage"
    out.mkdir(parents=True, exist_ok=True)
    d.to_csv(out / "summary.csv")
    pd.set_option("display.width", 200)
    groups = {
        "Catchment KGE vs NWM (median, flagged targets excluded)":
            ["cat_kge_valid_flow_only", "cat_kge_valid_two_stage", "cat_kge_calib_flow_only", "cat_kge_calib_two_stage"],
        "Outlet KGE, validation (WY2020-21)":
            ["outlet_kge_valid_flow_only", "outlet_kge_valid_two_stage", "outlet_kge_valid_usgs_flow_only",
             "outlet_kge_valid_usgs_two_stage"],
        "CFE ET / NWM ET (median)": ["et_ratio_baseline", "et_ratio_flow_only", "et_ratio_two_stage"],
        "Snow": ["stage1_catchments", "swe_kge_baseline", "swe_kge_two_stage", "meltout_days_baseline",
                 "meltout_days_two_stage", "glaciers_flow_only", "glaciers_two_stage"],
    }
    for title, cols in groups.items():
        print(f"\n== {title}")
        print(d[cols].round(2).to_string())
    print(f"\nwrote {out / 'summary.csv'}")


if __name__ == "__main__":
    main()
