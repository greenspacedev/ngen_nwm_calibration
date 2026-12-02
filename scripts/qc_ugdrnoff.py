"""Target QC on an area basis: NWM's underground runoff from the 1 km land grid, per catchment.

NWM's qBucket is fed by the land model's UGDRNOFF (underground runoff), which NWM hands to each
NHDPlus catchment's bucket by area. Taking UGDRNOFF straight off the 1 km grid by the same cell
overlap weights we use for ET (land_weights.csv) gives what each NextGen catchment's bucket inflow
"should" be by area. Comparing it with the qBucket its crosswalk target holds shows where the
ID-based mapping gives a catchment more or less land than it has.

UGDRNOFF is a running accumulation (mm) that the retrospective restarts each quarter (Jan, Apr, Jul,
Oct 1 at 03:00; see fetch_nwm_land.accumulation_to_step), so the total over a period is the sum of
the values at the last step of each quarter. The script checks those reset times on one cell first.

Output: ugdrnoff.csv (cat_id, ugdrnoff_mm_yr, valid_frac) over the cells land_weights.csv lists.

Usage (needs S3; run where the region's land_weights.csv is):
    python scripts/qc_ugdrnoff.py land_weights.csv 2016-10-01 2021-10-01 out.csv
"""

import sys

import numpy as np
import pandas as pd
import xarray as xr

ZARR = "s3://noaa-nwm-retrospective-3-0-pds/CONUS/zarr/ldasout.zarr"


def main():
    lw_path, start, end, out = sys.argv[1:5]
    check = "--skip-check" not in sys.argv[5:]  # the restart check reads a whole cell series: slow
    w = pd.read_csv(lw_path)
    ds = xr.open_zarr(ZARR, storage_options={"anon": True}, consolidated=True)
    v = ds["UGDRNOFF"]
    t = pd.DatetimeIndex(ds.time.values)

    # quarter ends inside the period: the last step before each Jan/Apr/Jul/Oct 1 03:00 restart
    qs = pd.date_range(start, end, freq="QS-JAN") + pd.Timedelta(hours=3)
    qs = qs[(qs > pd.Timestamp(start) + pd.Timedelta(hours=3)) & (qs <= pd.Timestamp(end) + pd.Timedelta(hours=3))]
    ends = [t[t < q][-1] for q in qs]
    # the period must start at a restart too
    assert pd.Timestamp(start) + pd.Timedelta(hours=3) in t, "start is not a 3-hourly step"

    # check: on one cell inside the region the value drops at the restarts. A dry or frozen cell can
    # gain < 0.5 mm in a quarter and show no drop there; verified 2026-12-02 on a wet Greenbrier cell
    # (x 3756, y 1932) that every quarter restarts (e.g. 32.85 -> 0.05 mm at 2017-01-01 03:00)
    if check:
        iy0, ix0 = int(w.iy.iloc[0]), int(w.ix.iloc[0])
        s = v.isel(y=iy0, x=ix0).sel(time=slice(start, end)).load().to_series()
        drops = s.index[1:][np.diff(s.values) < -0.5]
        print("restarts seen on one cell:", [str(x) for x in drops][:8], "... total", len(drops))
    print("quarter ends used:", len(ends), str(ends[0]), "...", str(ends[-1]))

    y0, y1 = int(w.iy.min()), int(w.iy.max()) + 1
    x0, x1 = int(w.ix.min()), int(w.ix.max()) + 1
    tot = np.zeros((y1 - y0, x1 - x0))
    nan = np.zeros_like(tot, dtype=bool)
    for i, te in enumerate(ends):
        a = v.sel(time=te).isel(y=slice(y0, y1), x=slice(x0, x1)).load().values.astype("float64")
        nan |= ~np.isfinite(a)
        tot += np.nan_to_num(a)
        print(f"  {i + 1}/{len(ends)} {te}", flush=True)
    tot[nan] = np.nan
    years = (pd.Timestamp(end) - pd.Timestamp(start)).days / 365.25
    rate = tot / years

    val = rate[w.iy.values - y0, w.ix.values - x0]
    w = w.assign(val=val, ok=np.isfinite(val))
    w["wv"] = np.where(w.ok, w.val * w.frac_of_cat, 0.0)
    w["wf"] = np.where(w.ok, w.frac_of_cat, 0.0)
    g = w.groupby("cat_id")
    res = pd.DataFrame({"ugdrnoff_mm_yr": g.wv.sum() / g.wf.sum(), "valid_frac": g.wf.sum() / g.frac_of_cat.sum()})
    res.to_csv(out)
    print(res.describe().round(2))


if __name__ == "__main__":
    main()
