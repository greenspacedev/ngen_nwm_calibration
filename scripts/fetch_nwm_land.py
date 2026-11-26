"""Average NWM Retrospective v3.0 land-model output (LDASOUT, 1 km grid) onto NextGen catchments.

Usage:
    uv run --no-project --with "geopandas,pyogrio,xarray,zarr>=3,s3fs,dask,netcdf4" python \
        fetch_nwm_land.py <ngiab_data_dir> <start YYYY-MM-DD> <end YYYY-MM-DD> <out_dir> [--vars V,V,...]

Writes to <out_dir>:
    land_weights.csv    one row per (catchment, grid cell) overlap: cat_id, iy, ix, x, y,
                        overlap_km2, frac_of_cat (sums to 1 per catchment), frac_of_cell
    nwm_ldasout_<start>_<end>.nc   (time, cat_id): area-weighted catchment means of each variable,
                        plus ET_3h (mm per 3 h step, from differencing ACCET) when ACCET is pulled
    land_check.csv      per catchment: area, cells touched, valid-weight fraction, WY peak SWE, ET/yr

Method:
    - The LDASOUT grid is WRF-Hydro's 1 km Lambert conformal conic on a 6,370 km sphere (proj4
      from the zarr attrs). Catchment polygons (gpkg `divides`, EPSG:5070) are reprojected onto
      it and intersected with the cell squares; each cell's weight is overlap area / catchment
      area. LCC isn't equal-area, but the scale change within one basin is far below 1%, and the
      weights are ratios taken in the same projection.
    - Cells with fill values (water/no-data) are dropped and the remaining weights renormalised
      per time step; the valid fraction is reported in land_check.csv.
    - Times are the LDASOUT valid times (3-hourly, end of step). SNEQV/SNOWH are states at that
      time; ACCET/ACSNOM are running accumulations that restart at model segment boundaries
      (see accumulation_to_step). ET_3h can be slightly negative (dew).
    - Units as stored: SNEQV kg m-2 (= mm), SNOWH m, ACCET mm, ACSNOM mm.
"""

import argparse
import time
from pathlib import Path

import dask
import geopandas as gpd
import numpy as np
import pandas as pd
import pyproj
import xarray as xr
from shapely.geometry import box

ZARR = "s3://noaa-nwm-retrospective-3-0-pds/CONUS/zarr/ldasout.zarr"
DEFAULT_VARS = ["SNEQV", "SNOWH", "ACCET", "ACSNOM"]
DX = 1000.0  # m


def grid_weights(divides: gpd.GeoDataFrame, ds: xr.Dataset) -> pd.DataFrame:
    """Overlap of every catchment with every 1 km cell it touches."""
    lcc = pyproj.CRS.from_proj4(ds.attrs["proj4"])
    cats = divides[["divide_id", "geometry"]].to_crs(lcc)
    minx, miny, maxx, maxy = cats.total_bounds
    xs, ys = ds.x.values, ds.y.values
    ix = np.where((xs + DX / 2 > minx) & (xs - DX / 2 < maxx))[0]
    iy = np.where((ys + DX / 2 > miny) & (ys - DX / 2 < maxy))[0]
    gx, gy = np.meshgrid(ix, iy)
    gx, gy = gx.ravel(), gy.ravel()
    cells = gpd.GeoDataFrame(
        {"ix": gx, "iy": gy, "x": xs[gx], "y": ys[gy]},
        geometry=[box(x - DX / 2, y - DX / 2, x + DX / 2, y + DX / 2) for x, y in zip(xs[gx], ys[gy])],
        crs=lcc,
    )
    cat_area = cats.set_index("divide_id").area
    ov = gpd.overlay(cats, cells, how="intersection", keep_geom_type=True)
    ov["overlap_km2"] = ov.area / 1e6
    ov = ov[ov.overlap_km2 > 0]
    w = pd.DataFrame(ov.drop(columns="geometry")).rename(columns={"divide_id": "cat_id"})
    w["frac_of_cat"] = w.overlap_km2 / (w.cat_id.map(cat_area) / 1e6)
    w["frac_of_cell"] = w.overlap_km2 / (DX * DX / 1e6)
    return w[["cat_id", "iy", "ix", "x", "y", "overlap_km2", "frac_of_cat", "frac_of_cell"]].sort_values(
        ["cat_id", "iy", "ix"]).reset_index(drop=True)


def catchment_means(grid: xr.Dataset, w: pd.DataFrame, iy0: int, ix0: int) -> tuple[xr.Dataset, pd.Series]:
    """Weighted mean per catchment for each variable; returns the dataset and valid-weight fraction."""
    cat_ids = np.array(sorted(w.cat_id.unique()))
    cat_pos = {c: i for i, c in enumerate(cat_ids)}
    ny, nx = grid.sizes["y"], grid.sizes["x"]
    W = np.zeros((len(cat_ids), ny * nx))
    W[w.cat_id.map(cat_pos).values, (w.iy.values - iy0) * nx + (w.ix.values - ix0)] = w.frac_of_cat.values
    out, valid = {}, None
    for v in grid.data_vars:
        a = grid[v].transpose("time", "y", "x").values.reshape(grid.sizes["time"], ny * nx)
        ok = np.isfinite(a)
        num = np.where(ok, a, 0.0) @ W.T
        den = ok.astype(float) @ W.T
        with np.errstate(invalid="ignore", divide="ignore"):
            out[v] = (("time", "cat_id"), np.where(den > 0, num / den, np.nan), grid[v].attrs)
        vf = den.min(axis=0)
        valid = vf if valid is None else np.minimum(valid, vf)
    ds = xr.Dataset(out, coords={"time": grid.time.values, "cat_id": cat_ids})
    return ds, pd.Series(valid, index=cat_ids, name="valid_weight_min")


def accumulation_to_step(acc: xr.DataArray, reset_mm: float = 2.0) -> xr.DataArray:
    """Per-step amounts from a running accumulation that restarts from 0 at model segment starts.

    The retrospective restarts its accumulations at segment boundaries (seen at Provo around
    Jan/Apr/Jul/Oct 1 03:00: drops of 130-200 mm). Dew/frost gives real small negative steps
    (99% of them under 0.07 mm per 3 h), so only drops larger than `reset_mm` count as resets.
    At a reset the step's amount is the new accumulated value (accumulated since 0).
    """
    d = acc.diff("time")
    reset = d < -reset_mm
    step = xr.where(reset, acc.isel(time=slice(1, None)), d)
    return step.reindex(time=acc.time)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("data_dir", type=Path)
    ap.add_argument("start")
    ap.add_argument("end")
    ap.add_argument("out_dir", type=Path)
    ap.add_argument("--vars", default=",".join(DEFAULT_VARS))
    ap.add_argument("--threads", type=int, default=32)
    ap.add_argument("--reuse", action="store_true", help="recompute derived fields from an existing output file")
    a = ap.parse_args()
    vars_ = a.vars.split(",")
    a.out_dir.mkdir(parents=True, exist_ok=True)

    gpkg = next((a.data_dir / "config").glob("*_subset.gpkg"))
    divides = gpd.read_file(gpkg, layer="divides")
    ds = xr.open_zarr(ZARR, storage_options={"anon": True}, consolidated=True)

    w = grid_weights(divides, ds)
    w.to_csv(a.out_dir / "land_weights.csv", index=False)
    cover = w.groupby("cat_id").frac_of_cat.sum()
    print(f"weights: {w.cat_id.nunique()} catchments, {len(w[['iy', 'ix']].drop_duplicates())} cells, "
          f"coverage {cover.min():.4f}-{cover.max():.4f} -> {a.out_dir / 'land_weights.csv'}")

    out = a.out_dir / f"nwm_ldasout_{a.start}_{a.end}.nc"
    if a.reuse and out.exists():
        means = xr.load_dataset(out)
        means = means[[v for v in vars_ + ["valid_weight_min"] if v in means]]
        print(f"reusing {out}")
    else:
        iy0, iy1, ix0, ix1 = w.iy.min(), w.iy.max(), w.ix.min(), w.ix.max()
        sub = ds[vars_].isel(y=slice(iy0, iy1 + 1), x=slice(ix0, ix1 + 1)).sel(time=slice(a.start, a.end))
        t0 = time.time()
        for attempt in range(1, 5):  # S3 occasionally resets a connection mid-chunk
            try:
                with dask.config.set(scheduler="threads", num_workers=a.threads):  # S3 reads are I/O-bound
                    sub = sub.load()
                break
            except Exception as e:  # aiohttp ClientPayloadError, ConnectionResetError, ...
                if attempt == 4:
                    raise
                print(f"download attempt {attempt} failed ({type(e).__name__}); retrying in {10 * attempt} s")
                time.sleep(10 * attempt)
        print(f"downloaded {dict(sub.sizes)} x {len(vars_)} vars in {time.time() - t0:.0f} s")
        means, valid = catchment_means(sub, w, iy0, ix0)
        means["valid_weight_min"] = ("cat_id", valid.reindex(means.cat_id.values).values, {
            "long_name": "lowest fraction of catchment weight on valid (non-fill) cells over all steps"})

    if "ACCET" in means:
        means["ET_3h"] = accumulation_to_step(means["ACCET"]).assign_attrs(
            long_name="ET over the 3 h step ending at time (diff of ACCET; negative = dew)", units="mm")
    if "ACSNOM" in means:
        means["MELT_3h"] = accumulation_to_step(means["ACSNOM"]).assign_attrs(
            long_name="snowmelt over the 3 h step ending at time (diff of ACSNOM)", units="mm")
    for v in means.data_vars:
        means[v].encoding = {"zlib": True, "complevel": 4, "dtype": "float32"}
    means.attrs = {"source": ZARR, "method": "area-weighted mean of 1 km LDASOUT cells over gpkg divides",
                   "note": "subset for NGIAB folder " + str(a.data_dir)}
    means.to_netcdf(out)
    print(f"wrote {out}")

    check = land_check(means, w, divides.set_index("divide_id")["areasqkm"], a.start, a.end)
    check.to_csv(a.out_dir / "land_check.csv")
    print(check.describe().round(2).T.to_string())


def land_check(means: xr.Dataset, w: pd.DataFrame, area: pd.Series, start: str, end: str) -> pd.DataFrame:
    """Per catchment: area, cells touched, weight coverage, valid fraction, WY peak SWE, ET and melt per year."""
    cover = w.groupby("cat_id").frac_of_cat.sum()
    check = pd.DataFrame({"area_km2": area})
    check["cells"] = w.groupby("cat_id").size()
    check["coverage"] = cover
    if "valid_weight_min" in means:
        check["valid_weight_min"] = means["valid_weight_min"].to_pandas()
    years = (pd.Timestamp(end) - pd.Timestamp(start)).days / 365.25
    if "SNEQV" in means:
        swe = means["SNEQV"].to_pandas()
        wy = swe.index.year + (swe.index.month >= 10)
        full = swe.groupby(wy).size() >= 2900  # >= ~363 days of 3-hourly steps
        peaks = swe.groupby(wy).max()[full]
        for y, row in peaks.iterrows():
            check[f"peak_swe_WY{y}"] = row
    for v, name in [("ET_3h", "et_mm_yr"), ("MELT_3h", "melt_mm_yr")]:
        if v in means:
            check[name] = means[v].sum("time").to_pandas() / years
    return check


if __name__ == "__main__":
    main()
