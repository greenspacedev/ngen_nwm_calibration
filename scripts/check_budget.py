"""Target QA, water-budget check: flag catchments whose NWM targets don't close the budget.

NWM's budget closes at the basin scale (P - ET - Q is 1-7% of P across the test basins:
storage change, deep loss, forcing differences). Per catchment it can be far off when the
crosswalk hands one catchment's runoff to its neighbour: at Greenbrier the 40 catchments that
passed the runoff-ratio check were +10% of P, the 18 flagged ones strongly negative (found
2026-11-25, runs/et_diag_03180500). A catchment whose target is short of water can't match NWM
flow and ET together; the excess has to leave as ET in the model.

For each catchment, over the whole record common to the forcing, the NWM target and LDASOUT:
    resid_frac = (P - ET_nwm - Q_nwm) / P
and it is flagged when |resid_frac - basin resid_frac| > tol (default 0.10), the basin value
being the area-weighted residual of all catchments with a target. Needs fetch_nwm.py's
target_check.csv and chrtout, and fetch_nwm_land.py's ldasout (with ET_3h).

Usage (from the repo root):
    uv run --no-project --with "pandas,numpy,xarray,netcdf4" python scripts/check_budget.py \
        basins/gage-03180500_5yr data/nwm/gage-03180500 [--tol 0.10]
Adds to target_check.csv: precip_mm_yr (if missing), nwm_et_mm_yr, budget_resid_frac,
basin_resid_frac, flag_budget. `flag` (the runoff-ratio check that evaluate.py excludes) is left
as it is: at Greenbrier and Vermont the budget check fails most catchments, so it's a diagnostic of
the crosswalk, not an exclusion rule, until the crosswalk is fixed. Rerunning is safe.
"""

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import xarray as xr

sys.path.insert(0, str(Path(__file__).resolve().parent))
from calibrate import load_precip, load_target  # noqa: E402


def check_budget(basin: Path, nwm_dir: Path, tol: float = 0.10) -> pd.DataFrame:
    tc_path = nwm_dir / "target_check.csv"
    tc = pd.read_csv(tc_path, index_col=0)
    has = tc.index[tc.target_m3s.notna()]
    cats = list(has)

    land = xr.open_dataset(next(nwm_dir.glob("nwm_ldasout_*.nc")))
    chrt = xr.open_dataset(next(nwm_dir.glob("nwm_chrtout_*.nc")))
    with xr.open_dataset(basin / "forcings" / "forcings.nc") as f:
        ft = pd.to_datetime(f["Time"].isel({f["Time"].dims[0]: 0}).values, unit="s")
    # whole hours covered by all three, on hourly steps; ET_3h is stamped at the step end
    t0 = max(pd.Timestamp(str(land.time.values[0])), pd.Timestamp(str(chrt.time.values[0])), ft[0]).ceil("D")
    t1 = min(pd.Timestamp(str(land.time.values[-1])), pd.Timestamp(str(chrt.time.values[-1])), ft[-1]).floor("D")
    idx = pd.date_range(t0, t1, freq="h")
    years = (t1 - t0).total_seconds() / (365.25 * 86400)

    p = load_precip(basin, cats, idx)
    et = land["ET_3h"].sel(cat_id=cats, time=slice(idx[0] + pd.Timedelta("1s"), idx[-1])).sum("time").values
    area = tc.loc[cats, "area_km2"].to_numpy()
    q = load_target(nwm_dir, cats, idx)[1:].sum(0) * 3600 / (area * 1e3)
    resid = (p - et - q) / p
    basin_frac = float(np.sum((p - et - q) * area) / np.sum(p * area))

    tc["precip_mm_yr"] = pd.Series(p / years, index=cats).reindex(tc.index)
    tc["nwm_et_mm_yr"] = pd.Series(et / years, index=cats).reindex(tc.index)
    tc["budget_resid_frac"] = pd.Series(resid, index=cats).reindex(tc.index)
    tc["basin_resid_frac"] = basin_frac
    tc["flag_budget"] = (tc.budget_resid_frac - basin_frac).abs() > tol
    tc.attrs = {}
    tc.to_csv(tc_path)
    print(f"{nwm_dir.name}: {t0:%Y-%m-%d}..{t1:%Y-%m-%d}, basin residual {basin_frac:+.1%}; "
          f"budget flags {int(tc.flag_budget.sum())} of {len(tc)}, runoff flags {int(tc.flag.astype(bool).sum())}, "
          f"either {int((tc.flag.astype(bool) | tc.flag_budget).sum())}")
    return tc


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("basin", type=Path)
    ap.add_argument("nwm_dir", type=Path)
    ap.add_argument("--tol", type=float, default=0.10)
    a = ap.parse_args()
    check_budget(a.basin, a.nwm_dir, a.tol)


if __name__ == "__main__":
    main()
