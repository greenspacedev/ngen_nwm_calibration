"""Build a NextGen-to-NWM crosswalk from an NGIAB geopackage and pull NWM Retrospective v3.0
CHRTOUT data for every NWM reach inside the subset.

Usage:
    uv run --no-project --with "xarray,zarr>=3,s3fs,dask,netcdf4,pandas" python fetch_nwm.py \
        <ngiab_data_dir> <start YYYY-MM-DD> <end YYYY-MM-DD> <out_dir>

Writes to <out_dir>:
    crosswalk.csv  one row per NWM reach: nwm_feature_id, wb_id, cat_id, hf_hydroseq,
                   is_wb_outlet (True for the most downstream NWM reach of that flowpath)
    nwm_chrtout_<start>_<end>.nc  (time, feature_id) for the subset's NWM reaches

Notes:
    - The network table's hf_id is the NOAA reference fabric / NHDPlus COMID, which is NWM's
      feature_id. The lowest hf_hydroseq on a flowpath is its downstream end.
    - Per-catchment NWM lateral inflow = sum of qSfcLatRunoff + qBucket over all rows with that
      cat_id (weighted by the crosswalk). Not q_lateral: the retrospective zarr packs q_lateral at
      0.1 m3/s, so small reaches read 0 and it sums ~23% low (docs/target_qc_findings.md section 7).
    - NWM times are the model valid time (end of the hour), as stored in the zarr. No shift
      is applied here; alignment with t-route output is checked separately.
"""

import sqlite3
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import xarray as xr

ZARR = "s3://noaa-nwm-retrospective-3-0-pds/CONUS/zarr/chrtout.zarr"
VARS = ["streamflow", "q_lateral", "qSfcLatRunoff", "qBucket"]


def build_crosswalk(gpkg: Path) -> pd.DataFrame:
    con = sqlite3.connect(gpkg)
    df = pd.read_sql(
        "SELECT id AS wb_id, divide_id AS cat_id, hf_id, hf_hydroseq, hydroseq, lengthkm FROM network "
        "WHERE hf_id IS NOT NULL AND id LIKE 'wb-%'",
        con,
    )
    gages = pd.read_sql(
        "SELECT id AS wb_id, gage FROM 'flowpath-attributes' WHERE gage IS NOT NULL AND gage != ''",
        con,
    )
    con.close()
    return crosswalk_from(df, gages)


def crosswalk_from(df: pd.DataFrame, gages: pd.DataFrame) -> pd.DataFrame:
    """The crosswalk from network rows (wb_id, cat_id, hf_id, hf_hydroseq, hydroseq, lengthkm) and
    flowpath gages (wb_id, gage). fetch_nwm_vpu.py passes every network row that shares an NWM reach
    with its region, so reaches split across a region boundary get their true length shares."""
    # a flowpath can carry several gages (gage 12020000's flowpath also has 12020525); merging them
    # row by row would duplicate that flowpath's reaches and double its target
    gages = gages.groupby("wb_id")["gage"].agg(lambda g: ";".join(sorted({str(x) for x in g}))).reset_index()
    df = df.drop_duplicates(["wb_id", "hf_id"])
    df["nwm_feature_id"] = df["hf_id"].astype("int64")
    # Usually each NWM reach lies in one flowpath (weight 1). The hydrofabric sometimes splits one
    # long NWM reach into several flowpaths (found at gage 04296000: an 11 km reach split into two
    # 5.5 km flowpaths). Its inflow is then shared by flowpath length, and only the most
    # downstream piece counts as the place where the reach's streamflow applies.
    share = df.groupby("nwm_feature_id")["lengthkm"].transform("sum")
    df["weight"] = (df["lengthkm"] / share).where(df.groupby("nwm_feature_id")["wb_id"].transform("size") > 1, 1.0)
    downstream_piece = df["hydroseq"] == df.groupby("nwm_feature_id")["hydroseq"].transform("min")
    outlet = df.loc[df.groupby("wb_id")["hf_hydroseq"].idxmin()]
    df["is_wb_outlet"] = df.set_index(["wb_id", "nwm_feature_id"]).index.isin(
        outlet.set_index(["wb_id", "nwm_feature_id"]).index) & downstream_piece
    df = df.merge(gages, on="wb_id", how="left")
    cols = ["nwm_feature_id", "wb_id", "cat_id", "hf_hydroseq", "is_wb_outlet", "weight", "gage"]
    return df[cols].sort_values(["wb_id", "hf_hydroseq"]).reset_index(drop=True)


def cat_inflow(inflow: pd.DataFrame, xw: pd.DataFrame) -> pd.DataFrame:
    """NWM inflow per NextGen catchment: (time x NWM reach) -> (time x catchment), using the
    crosswalk weights (older crosswalks without a weight column count every reach once)."""
    inflow = inflow.loc[:, ~inflow.columns.duplicated()]  # files fetched before ids were de-duplicated
    w = xw.assign(weight=xw["weight"] if "weight" in xw else 1.0)
    w = w[w["nwm_feature_id"].isin(inflow.columns)]
    mat = w.pivot_table(index="nwm_feature_id", columns="cat_id", values="weight", aggfunc="sum", fill_value=0.0)
    # plain arrays: DataFrame @ DataFrame needs identical label dtypes, which NWM's int ids and the
    # crosswalk's don't always have
    return pd.DataFrame(inflow[mat.index].to_numpy() @ mat.to_numpy(), index=inflow.index, columns=mat.columns)


def main():
    data_dir, start, end, out_dir = Path(sys.argv[1]), sys.argv[2], sys.argv[3], Path(sys.argv[4])
    out_dir.mkdir(parents=True, exist_ok=True)
    gpkg = next((data_dir / "config").glob("*_subset.gpkg"))

    xw = build_crosswalk(gpkg)
    xw.to_csv(out_dir / "crosswalk.csv", index=False)
    print(f"crosswalk: {xw.wb_id.nunique()} flowpaths, {len(xw)} NWM reaches -> {out_dir/'crosswalk.csv'}")

    ds = xr.open_zarr(ZARR, storage_options={"anon": True}, consolidated=True)
    ids = np.unique(xw["nwm_feature_id"].values)  # a reach shared by two flowpaths is listed twice
    missing = np.setdiff1d(ids, ds.feature_id.values)
    if len(missing):
        # hydrofabric ids NWM doesn't have (seen near the Canadian border): their share of a target
        # is absent, as in fetch_nwm_vpu.py's missing_reaches.csv
        print(f"WARNING: {len(missing)} crosswalk reaches not in the zarr (left out): {missing}")
        xw[xw.nwm_feature_id.isin(missing)].to_csv(out_dir / "missing_reaches.csv", index=False)
        ids = np.setdiff1d(ids, missing)

    sub = ds[VARS].sel(feature_id=ids, time=slice(start, end))
    t0 = time.time()
    sub = sub.load()
    print(f"downloaded {sub.sizes} in {time.time() - t0:.0f} s")

    sub = sub.assign_coords(gage_id=sub.gage_id.astype(str).str.strip())
    for v in sub.data_vars:
        sub[v].encoding = {"zlib": True, "complevel": 4, "dtype": "float32"}
    out = out_dir / f"nwm_chrtout_{start}_{end}.nc"
    sub.attrs = {"source": ZARR, "note": "subset for NGIAB folder " + str(data_dir)}
    sub.drop_vars(["crs"], errors="ignore").to_netcdf(out)
    print(f"wrote {out}")

    check = check_targets(sub, xw, gpkg, forcings=data_dir / "forcings" / "forcings.nc")
    check.to_csv(out_dir / "target_check.csv")
    flagged = check[check.flag]
    print(f"target check: {len(flagged)} of {len(check)} catchments flagged -> {out_dir / 'target_check.csv'}")
    if len(flagged):
        print(flagged.round(2).to_string())


LOW_YIELD_MM = 1.0  # Q1.10 / D1.10: mean target runoff below this (mm/yr) is "unreliable"
GIANT_KM2 = 1000.0  # D1.5: divides above this are the "giant" class (108 in CONUS, mostly cross-border)


def check_targets(nwm: xr.Dataset, xw: pd.DataFrame, gpkg: Path, low=1 / 3, high=3.0,
                  forcings: Path = None, area: pd.Series = None) -> pd.DataFrame:
    """Flag catchments whose NWM target is implausible for their area.

    The target is NWM inflow from the NWM reaches mapped to a catchment, but NextGen and NWM
    boundaries don't always line up: a tiny NextGen sliver can inherit a whole NWM reach's
    inflow (found at Provo: 0.01 km2 catchment, 7.6x the basin's runoff depth). Implied runoff
    depth = mean inflow / catchment area. Flag anything below `low` or above `high` times the
    basin's median depth, or (given the forcing file) above the catchment's own precipitation. Such catchments can't be calibrated to a meaningful target.
    """
    if area is None:  # fetch_nwm_vpu.py passes the areas of the catchments it extracts
        con = sqlite3.connect(gpkg)
        area = pd.read_sql("SELECT divide_id, areasqkm FROM divides", con).set_index("divide_id")["areasqkm"]
        con.close()
    inflow = (nwm["qSfcLatRunoff"] + nwm["qBucket"]).mean("time").to_pandas()
    per_cat = cat_inflow(inflow.to_frame().T, xw).iloc[0]
    out = pd.DataFrame({"area_km2": area})
    out["nwm_reaches"] = xw.groupby("cat_id").size()
    out["target_m3s"] = per_cat
    out["runoff_mm_yr"] = out.target_m3s * 3.15576e7 / (out.area_km2 * 1e3)
    out["ratio_to_median"] = out.runoff_mm_yr / out.runoff_mm_yr.median()
    out["flag"] = (out.ratio_to_median < low) | (out.ratio_to_median > high) | out.target_m3s.isna()
    # giant (cross-border) divides are their own class (D1.5): calibrated, reported apart, not a donor
    out["giant"] = out.area_km2 > GIANT_KM2
    # partial targets (Q1.7, decided 2026-12-04: option A): some of the catchment's NWM reaches aren't in
    # the retrospective, so its target is low. "Unreliable" as in D1.8: calibrated to NWM as it is, QA-flagged
    # (reported apart), never a donor. 244 of 828,288 CONUS catchments, mostly border VPUs.
    miss = ~xw["nwm_feature_id"].isin(nwm["feature_id"].values)
    out["missing_reaches"] = miss.groupby(xw["cat_id"]).sum().reindex(out.index).fillna(0).astype(int)
    out["partial"] = (out.missing_reaches > 0) & (out.missing_reaches < out.nwm_reaches)
    out["flag"] |= out.partial
    # near-zero targets (Q1.10, decided 2026-12-04: option A): below LOW_YIELD_MM mm/yr the nMAE normalizer is
    # ~0 and scores are meaningless; "unreliable" as in D1.8 (calibrated, reported apart, never a donor)
    out["low_yield"] = out.runoff_mm_yr.fillna(0) < LOW_YIELD_MM
    out["flag"] |= out.low_yield
    # physically impossible: more runoff than precipitation (AORC forcing, catchment mean)
    if forcings is not None and Path(forcings).exists():
        f = xr.open_dataset(forcings)
        years = (pd.Timestamp(str(nwm.time.values[-1])) - pd.Timestamp(str(nwm.time.values[0]))).days / 365.25
        p = pd.Series(f["APCP_surface"].values.sum(axis=1) / years, index=[str(i) for i in f["ids"].values])
        out["precip_mm_yr"] = p.reindex(out.index)
        out["runoff_over_precip"] = out.runoff_mm_yr / out.precip_mm_yr
        out["flag"] |= out.runoff_over_precip > 1
    return out.sort_values("ratio_to_median")


if __name__ == "__main__":
    main()
