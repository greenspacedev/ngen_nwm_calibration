"""NWM targets with each lake's missing local inflow added (ngencal --lakes; D1.7, docs/layers/L1_target.md).

NWM lakes release more water than reaches them: in VPU 09, outflow - inflow is 60.6 m3/s over 305
lakes, of which the lateral inflow of the lake reaches (already in our targets) is 24.0 m3/s, and
lake levels barely move over 5 years (target_qc_findings.md section 4). The rest most likely
reaches the lake cells over NWM's 250 m grid and appears in no reach's qSfcLatRunoff, so the
catchments around lakes get targets that are too dry and routed flow below lakes runs short. Per
lake and hour:

    residual = outflow - inflow - lake-reach (qSfcLatRunoff + qBucket) + LkArea * d(water_sfc_elev)/dt

from the retrospective LAKEOUT (inflow = the streamflow entering the lake) and the lake-reach
CHRTOUT. The hourly residual is noisy (lake level is stored as float32), so the added series is its
24 h centred mean, clipped at 0 and rescaled to the residual's record mean (exact volume, NWM's
own timing). A lake whose mean residual is <= 0 adds nothing. The series enters as one pseudo-reach
per lake (feature_id = -lake_id; qSfcLatRunoff = series, qBucket = 0; it is surface water, so the
D1.6 surface flag sees it), shared among the catchments that hold the lake's reaches by
crosswalk weight x reach length. Only the share of the lake's reach length inside the basin is
added.

Builds <nwm_dir>_lake from nwm_dir (the fetched folder or its _orph copy): crosswalk.csv with the
pseudo-reach rows (column lake), CHRTOUT with the pseudo-reaches (and any lake reaches outside the
basin, needed for the lake balance, kept out of the crosswalk), target_check.csv redone,
lakes.csv (per lake) and lake_flags.csv (per catchment). Other files are symlinks to nwm_dir.

Usage: python scripts/lake_targets.py <nwm_dir> <ngiab_basin_dir> <start> <end>
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import sqlite3
import xarray as xr

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fetch_nwm import VARS, ZARR, check_targets  # noqa: E402

LAKE_REACHES = Path(__file__).resolve().parent.parent / "ngencal" / "data" / "lake_reaches.csv.gz"
LAKEOUT = "s3://noaa-nwm-retrospective-3-0-pds/CONUS/zarr/lakeout.zarr"
SMOOTH_H = 24


def lake_shares(xw: pd.DataFrame, lr: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(per lake: total and in-basin reach length; per lake x catchment: share of the lake)."""
    w = xw.assign(weight=xw["weight"] if "weight" in xw else 1.0)
    w = w[~w.get("lake", pd.Series(False, index=w.index)).astype(bool)]
    m = w.merge(lr, left_on="nwm_feature_id", right_on="link")
    m["wlen"] = m.weight * m.length_m
    tot = lr.groupby("lake_id").length_m.sum()
    per = m.groupby(["lake_id", "cat_id"]).wlen.sum().reset_index()
    per["share"] = per.wlen / per.lake_id.map(tot)
    lakes = pd.DataFrame({"length_m": tot.reindex(per.lake_id.unique()),
                          "in_basin_frac": per.groupby("lake_id").share.sum()})
    return lakes, per[["lake_id", "cat_id", "share"]]


def residual(lakeout: xr.Dataset, qlat: pd.DataFrame, area_km2: pd.Series, idx: pd.DatetimeIndex) -> pd.DataFrame:
    """Hourly residual per lake (m3/s) on idx; qlat: time x lake, lake-reach sfc + bucket."""
    inflow = lakeout.inflow.to_pandas().reindex(idx)
    outflow = lakeout.outflow.to_pandas().reindex(idx)
    h = lakeout.water_sfc_elev.to_pandas().astype("float64").reindex(idx)
    a = area_km2.reindex(h.columns).fillna(0.0) * 1e6
    ds = h.diff().fillna(0.0) * a / 3600.0
    return outflow - inflow - qlat.reindex(index=idx, columns=outflow.columns).fillna(0.0) + ds


def added_series(r: pd.DataFrame) -> pd.DataFrame:
    """24 h centred mean, clipped at 0, rescaled to the record mean; 0 where the mean is <= 0."""
    mean = r.mean()
    s = r.rolling(SMOOTH_H, center=True, min_periods=1).mean().clip(lower=0.0)
    k = (mean / s.mean()).where((mean > 0) & (s.mean() > 0), 0.0)
    return s * k


def main():
    src, basin, start, end = Path(sys.argv[1]).resolve(), Path(sys.argv[2]), sys.argv[3], sys.argv[4]
    dst = src.with_name(f"{src.name}_lake")
    dst.mkdir(exist_ok=True)
    xw = pd.read_csv(src / "crosswalk.csv")
    lr = pd.read_csv(LAKE_REACHES)
    lakes, per = lake_shares(xw, lr)
    chrt = next(src.glob("nwm_chrtout_*.nc"))
    base = xr.open_dataset(chrt).load()
    base = base.isel(feature_id=np.sort(np.unique(base.feature_id.values, return_index=True)[1]))
    idx = pd.DatetimeIndex(base.time.values)
    gpkg = next((basin / "config").glob("*_subset.gpkg"))
    if "lake" not in xw:
        xw["lake"] = False

    if lakes.empty:
        print("no NWM lake reaches in this basin: targets unchanged")
        merged = base
        pd.DataFrame(columns=["lake_id"]).to_csv(dst / "lakes.csv", index=False)
        pd.DataFrame(columns=["cat_id"]).to_csv(dst / "lake_flags.csv", index=False)
    else:
        ids = lakes.index.to_numpy()
        print(f"{len(ids)} lakes with reaches in the basin ({len(per)} lake x catchment pairs)")
        # lake-reach inflow over the whole lake (reaches outside the basin are fetched)
        reach = lr[lr.lake_id.isin(ids)]
        need = np.setdiff1d(reach.link.unique(), base.feature_id.values)
        q = (base.qSfcLatRunoff + base.qBucket).to_pandas()
        if len(need):
            z = xr.open_zarr(ZARR, storage_options={"anon": True}, consolidated=True)
            have = np.intersect1d(need, z.feature_id.values)
            print(f"fetching {len(have)} lake reaches outside the basin for the lake balance")
            ex = z[["qSfcLatRunoff", "qBucket"]].sel(feature_id=have, time=slice(idx[0], idx[-1])).load()
            q = pd.concat([q, (ex.qSfcLatRunoff + ex.qBucket).to_pandas().reindex(idx)], axis=1)
        q = q.loc[:, ~q.columns.duplicated()]
        link_lake = reach.set_index("link").lake_id
        cols = [c for c in q.columns if c in link_lake.index]
        qlat = q[cols].T.groupby(link_lake.reindex(cols).to_numpy()).sum().T
        lo = xr.open_zarr(LAKEOUT, storage_options={"anon": True}, consolidated=True)
        lo = lo[["inflow", "outflow", "water_sfc_elev"]].sel(feature_id=ids, time=slice(idx[0], idx[-1])).load()
        con = sqlite3.connect(gpkg)
        try:
            area = pd.read_sql("select lake_id, LkArea from lakes", con).dropna().drop_duplicates("lake_id")
            area = area.set_index(area.lake_id.astype("int64")).LkArea
        except Exception:
            area = pd.Series(dtype=float)
        con.close()
        no_area = np.setdiff1d(ids, area.index)
        if len(no_area):
            print(f"WARNING: {len(no_area)} lakes without LkArea in the hydrofabric: no storage term for them")
        r = residual(lo, qlat, area, idx)
        add = added_series(r) * lakes.in_basin_frac.reindex(r.columns).to_numpy()
        lakes = lakes.assign(
            inflow_m3s=lo.inflow.mean("time").to_pandas(), outflow_m3s=lo.outflow.mean("time").to_pandas(),
            lake_reach_qlat_m3s=qlat.mean().reindex(lakes.index), area_km2=area.reindex(lakes.index),
            residual_m3s=r.mean(), added_m3s=add.mean())
        lakes.index.name = "lake_id"
        lakes.to_csv(dst / "lakes.csv")
        print(lakes[["outflow_m3s", "inflow_m3s", "lake_reach_qlat_m3s", "residual_m3s", "added_m3s"]].sum().round(3).to_dict())

        # pseudo-reaches: one per lake that adds water
        keep = add.columns[add.mean() > 0]
        fid = -keep.to_numpy().astype("int64")
        z = np.zeros((len(idx), len(keep)), dtype="float64")
        pseudo = xr.Dataset({v: (("time", "feature_id"), add[keep].to_numpy() if v in ("qSfcLatRunoff", "q_lateral") else z)
                             for v in VARS}, coords={"time": base.time.values, "feature_id": fid})
        for c in base.coords:
            if c not in ("time", "feature_id") and base[c].dims == ("feature_id",):
                pseudo = pseudo.assign_coords({c: ("feature_id", np.full(len(fid), "" if base[c].dtype.kind in "US" else 0,
                                                                            dtype=base[c].dtype))})
        merged = xr.concat([base[VARS], pseudo], dim="feature_id")
        rows = per[per.lake_id.isin(keep)].assign(
            nwm_feature_id=lambda d: -d.lake_id.astype("int64"),
            wb_id=lambda d: d.cat_id.str.replace("cat-", "wb-", regex=False),
            weight=lambda d: d.share / d.lake_id.map(lakes.in_basin_frac),
            is_wb_outlet=False, lake=True)
        rows = rows.drop(columns=["lake_id", "share"])
        xw = pd.concat([xw, rows], ignore_index=True)
        for c in ("orphan",):
            if c in xw:
                xw[c] = xw[c].fillna(False).astype(bool)
        fl = per.assign(added_m3s=per.lake_id.map(add.mean()) * per.share / per.lake_id.map(lakes.in_basin_frac))
        flags = fl.groupby("cat_id").agg(lakes=("lake_id", lambda s: ";".join(map(str, s))), added_m3s=("added_m3s", "sum"))
        flags.to_csv(dst / "lake_flags.csv")
        print(f"added {add[keep].mean().sum():.3f} m3/s to {flags.added_m3s.gt(0).sum()} catchments "
              f"({len(keep)} lakes add water, {len(ids) - len(keep)} don't)")

    for v in merged.data_vars:
        merged[v].encoding = {"zlib": True, "complevel": 4, "dtype": "float32"}
    merged.drop_vars(["crs"], errors="ignore").to_netcdf(dst / chrt.name)
    xw.to_csv(dst / "crosswalk.csv", index=False)
    check_targets(merged, xw, gpkg, forcings=basin / "forcings" / "forcings.nc").to_csv(dst / "target_check.csv")
    own = {"crosswalk.csv", chrt.name, "target_check.csv", "lakes.csv", "lake_flags.csv"}
    for f in src.iterdir():
        if f.name not in own and not (dst / f.name).exists():
            (dst / f.name).symlink_to(f)
    print(f"wrote {dst}")


if __name__ == "__main__":
    main()
