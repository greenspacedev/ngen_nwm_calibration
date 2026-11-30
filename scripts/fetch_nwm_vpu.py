"""NWM Retrospective v3.0 targets for a whole VPU (or any set of catchments): pulled once, in reads
aligned to the zarr chunks, then cut into folders in the per-basin format that fetch_nwm.py and
fetch_nwm_land.py write. calibrate.py, evaluate.py and rust/validation/make_bundle.py read those
folders unchanged.

Usage (repo root):
    PKGS="xarray,zarr>=3,s3fs,dask,netcdf4,pandas,geopandas,pyogrio,pyproj,scipy"
    uv run --no-project --with "$PKGS" python scripts/fetch_nwm_vpu.py region  <region_dir> (--vpu 16 | --basin basins/<b> | --cats ids.csv)
        [--gpkg ~/.ngiab/hydrofabric/v2.2/conus_nextgen.gpkg] [--start 2016-10-01] [--end 2021-10-01]
    ... fetch_nwm_vpu.py pull-flow <region_dir> [--threads 32]      # CHRTOUT, resumable
    ... fetch_nwm_vpu.py pull-land <region_dir> [--threads 16]      # LDASOUT catchment means, resumable
    ... fetch_nwm_vpu.py extract   <region_dir> <out_dir> (--basin basins/<b> | --cats ids.csv | --all)
        [--forcings basins/<b>/forcings/forcings.nc]

Region folder (<region_dir>):
    region.json        what was selected, window, source stores, counts
    crosswalk.csv      fetch_nwm.py's crosswalk for every catchment in the region
    divides.csv        cat_id, area_km2 (hydrofabric areasqkm)
    missing_reaches.csv  crosswalk reaches the CHRTOUT zarr doesn't have (their share of a target is absent)
    land_weights.csv   fetch_nwm_land.py's catchment x 1 km cell overlaps
    flow.zarr          streamflow, q_lateral, qSfcLatRunoff, qBucket: (time, reach) float32, exactly the
                       decoded zarr value rounded to float32, as fetch_nwm.py stores it
    flow_reaches.nc    reach coordinates (feature_id, gage_id, latitude, longitude, elevation, order)
    land.zarr          SNEQV, SNOWH, ACCET, ACSNOM catchment means (time, cat) float64, and
                       valid (time chunk, cat): lowest valid-weight fraction in that chunk
    progress/          one marker per finished time chunk; a rerun skips them

How it pulls:
    - CHRTOUT chunks are 672 h x 30,000 reaches. Each step loads one 672 h time chunk for all the
      region's reaches, so every touched chunk is read once (VPU 16: 25 reach chunks x 66 time chunks).
    - LDASOUT chunks are 224 steps (28 days) x 350 x 350 cells. Each step loads one time chunk, tile
      by tile, and reduces it at once to catchment means with a sparse weight matrix (the same
      method as fetch_nwm_land.catchment_means: fill cells dropped, weights renormalised per step).
      Only the catchment means are kept.

Differences from the per-basin scripts (both deliberate):
    - Crosswalk weights for an NWM reach split across several flowpaths use every flowpath that
      shares it, also outside the region. The per-basin crosswalk only sees the basin's pieces.
    - Land means sum cell contributions in a different order (sparse, by tile), so values can
      differ from fetch_nwm_land.py's in the last bits of float64; stored float32 values almost
      always agree exactly.
"""

import argparse
import json
import sqlite3
import sys
import time
from pathlib import Path

import dask
import geopandas as gpd
import numpy as np
import pandas as pd
import scipy.sparse as sp
import xarray as xr
import zarr

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fetch_nwm import check_targets, crosswalk_from  # noqa: E402
from fetch_nwm import VARS as FLOW_VARS  # noqa: E402
from fetch_nwm import ZARR as FLOW_ZARR  # noqa: E402
from fetch_nwm_land import DEFAULT_VARS as LAND_VARS  # noqa: E402
from fetch_nwm_land import ZARR as LAND_ZARR  # noqa: E402
from fetch_nwm_land import accumulation_to_step, grid_weights, land_check  # noqa: E402

GPKG = Path.home() / ".ngiab" / "hydrofabric" / "v2.2" / "conus_nextgen.gpkg"
FLOW_T, LAND_T, TILE = 672, 224, 350  # zarr chunk sizes: CHRTOUT time; LDASOUT time and y/x
COL_CHUNK = 2048
ENC = {"zlib": True, "complevel": 4, "dtype": "float32"}


def open_store(url):
    return xr.open_zarr(url, storage_options={"anon": True}, consolidated=True)


def time_window(ds, start, end):
    """Index slice of [start, end] (end date inclusive, as xarray's sel(time=slice(start, end)))."""
    return ds.indexes["time"].slice_indexer(start, end)


def chunk_units(sl: slice, size: int):
    """(chunk number, global start, global stop) of every zarr time chunk overlapping sl."""
    for k in range(sl.start // size, (sl.stop - 1) // size + 1):
        yield k, max(sl.start, k * size), min(sl.stop, (k + 1) * size)


def retry(fn, what):
    for attempt in range(1, 6):  # S3 occasionally resets a connection mid-chunk
        try:
            return fn()
        except Exception as e:  # aiohttp ClientPayloadError, ConnectionResetError, ...
            if attempt == 5:
                raise
            print(f"  {what}: attempt {attempt} failed ({type(e).__name__}: {e}); retrying in {10 * attempt} s",
                  flush=True)
            time.sleep(10 * attempt)


def sql_in(con, table_sql, ids):
    """Run table_sql (with a {ids} placeholder) against a temp table of ids (too many for IN (...))."""
    con.execute("DROP TABLE IF EXISTS temp._ids")
    con.execute("CREATE TEMP TABLE _ids (v)")
    con.executemany("INSERT INTO temp._ids VALUES (?)", [(i,) for i in ids])
    return pd.read_sql(table_sql.format(ids="(SELECT v FROM temp._ids)"), con)


# ---------------------------------------------------------------------------------------------
def cmd_region(a):
    out = Path(a.region_dir)
    out.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(a.gpkg)
    if a.vpu:
        divs = pd.read_sql("SELECT divide_id AS cat_id, areasqkm AS area_km2 FROM divides WHERE vpuid = ?",
                           con, params=[a.vpu])
        selector = {"vpu": a.vpu}
    else:
        if a.cats:  # a partial VPU (scripts/select_cats.py)
            ids = pd.read_csv(a.cats, dtype=str)["cat_id"].tolist()
        else:
            bg = next((Path(a.basin) / "config").glob("*_subset.gpkg"))
            bcon = sqlite3.connect(bg)
            ids = pd.read_sql("SELECT divide_id FROM divides", bcon).divide_id.tolist()
            bcon.close()
        divs = sql_in(con, "SELECT divide_id AS cat_id, areasqkm AS area_km2 FROM divides WHERE divide_id IN {ids}", ids)
        if len(divs) != len(ids):
            sys.exit(f"{len(ids) - len(divs)} of the basin's divides are not in {a.gpkg}")
        selector = {"cats": str(a.cats)} if a.cats else {"basin": str(a.basin)}
    divs = divs.sort_values("cat_id").reset_index(drop=True)
    cats = divs.cat_id.tolist()

    # every network row in the region, then every row (anywhere) sharing an NWM reach with it
    cols = "id AS wb_id, divide_id AS cat_id, hf_id, hf_hydroseq, hydroseq, lengthkm"
    net = sql_in(con, f"SELECT {cols} FROM network WHERE hf_id IS NOT NULL AND id LIKE 'wb-%' "
                      "AND divide_id IN {ids}", cats)
    hf = sorted(net.hf_id.dropna().unique().tolist())
    net_all = sql_in(con, f"SELECT {cols} FROM network WHERE id LIKE 'wb-%' AND hf_id IN {{ids}}", hf)
    gages = sql_in(con, "SELECT id AS wb_id, gage FROM 'flowpath-attributes' WHERE gage IS NOT NULL AND gage != '' "
                        "AND id IN {ids}", net_all.wb_id.unique().tolist())
    con.close()
    xw = crosswalk_from(net_all, gages)
    xw = xw[xw.cat_id.isin(set(cats))].reset_index(drop=True)
    outside = len(net_all.drop_duplicates(["wb_id", "hf_id"])) - len(net.drop_duplicates(["wb_id", "hf_id"]))
    xw.to_csv(out / "crosswalk.csv", index=False)
    divs.to_csv(out / "divides.csv", index=False)

    flow = open_store(FLOW_ZARR)
    fid = flow.feature_id.values
    reaches = np.unique(xw.nwm_feature_id.values)
    have = np.isin(reaches, fid)
    pd.DataFrame({"nwm_feature_id": reaches[~have]}).to_csv(out / "missing_reaches.csv", index=False)
    reaches = reaches[have]
    fsl, lsl = time_window(flow, a.start, a.end), None

    # land weights, a batch of catchments per LDASOUT tile (by centroid) so each overlay is small
    land = open_store(LAND_ZARR)
    lsl = time_window(land, a.start, a.end)
    gdf = gpd.read_file(a.gpkg, layer="divides", where=f"vpuid = '{a.vpu}'" if a.vpu else
                        "divide_id IN ({})".format(",".join(f"'{c}'" for c in cats)), columns=["divide_id"])
    gdf = gdf[gdf.divide_id.isin(set(cats))]
    import pyproj
    lcc = pyproj.CRS.from_proj4(land.attrs["proj4"])
    cen = gdf.to_crs(lcc).geometry.centroid
    x0, y0, dx = land.x.values[0], land.y.values[0], land.x.values[1] - land.x.values[0]
    dy = land.y.values[1] - land.y.values[0]
    tile = ((np.round((cen.y.values - y0) / dy) // TILE).astype(int) * 1000
            + (np.round((cen.x.values - x0) / dx) // TILE).astype(int))
    t0, parts = time.time(), []
    for i, t in enumerate(np.unique(tile)):
        parts.append(grid_weights(gdf[tile == t], land))
        print(f"  land weights: tile batch {i + 1}/{len(np.unique(tile))}, {(tile == t).sum()} catchments", flush=True)
    w = pd.concat(parts).sort_values(["cat_id", "iy", "ix"]).reset_index(drop=True)
    w.to_csv(out / "land_weights.csv", index=False)
    cover = w.groupby("cat_id").frac_of_cat.sum().reindex(cats)

    meta = {
        "selector": selector, "gpkg": str(a.gpkg), "start": a.start, "end": a.end,
        "created": time.strftime("%Y-%m-%d %H:%M"),
        "n_cats": len(cats), "n_reaches": int(len(reaches)), "missing_reaches": int((~have).sum()),
        "reach_rows_outside_region": int(outside),
        "flow": {"source": FLOW_ZARR, "vars": FLOW_VARS, "i0": fsl.start, "i1": fsl.stop,
                 "time0": str(flow.time.values[fsl.start]), "n_time": fsl.stop - fsl.start, "step_h": 1,
                 "attrs": {v: jsonable(flow[v].attrs) for v in FLOW_VARS}},
        "land": {"source": LAND_ZARR, "vars": LAND_VARS, "i0": lsl.start, "i1": lsl.stop,
                 "time0": str(land.time.values[lsl.start]), "n_time": lsl.stop - lsl.start, "step_h": 3,
                 "attrs": {v: jsonable(land[v].attrs) for v in LAND_VARS}},
    }
    (out / "region.json").write_text(json.dumps(meta, indent=1, default=lambda o: o.item() if hasattr(o, "item") else str(o)))
    print(f"region {selector}: {len(cats)} catchments, {len(xw)} crosswalk rows, {len(reaches)} NWM reaches "
          f"({(~have).sum()} not in the zarr), {outside} reach pieces outside the region; land weights "
          f"{len(w)} overlaps, coverage {cover.min():.4f}-{cover.max():.4f} ({time.time() - t0:.0f} s) -> {out}")
    missing = set(cats) - set(w.cat_id)
    if missing:
        print(f"WARNING: {len(missing)} catchments have no land weights: {sorted(missing)[:5]} ...")


def jsonable(attrs):
    return {k: (v.tolist() if hasattr(v, "tolist") else v) for k, v in attrs.items()}


def load_region(d):
    d = Path(d)
    return d, json.loads((d / "region.json").read_text())


# ---------------------------------------------------------------------------------------------
def cmd_pull_flow(a):
    d, meta = load_region(a.region_dir)
    m = meta["flow"]
    ds = open_store(FLOW_ZARR)
    xw = pd.read_csv(d / "crosswalk.csv")
    reaches = np.unique(xw.nwm_feature_id.values)
    fid = ds.feature_id.values
    reaches = reaches[np.isin(reaches, fid)]
    pos = np.searchsorted(fid, reaches)
    n_t, n_r = m["n_time"], len(reaches)
    g = zarr.open_group(d / "flow.zarr", mode="a")
    arrs = {v: g[v] if v in g else g.create_array(v, shape=(n_t, n_r), chunks=(FLOW_T, min(COL_CHUNK, n_r)),
                                                  dtype="float32", fill_value=np.nan) for v in m["vars"]}
    if not (d / "flow_reaches.nc").exists():
        c = ds.isel(feature_id=pos).drop_vars(list(ds.data_vars)).drop_dims("time").load()
        c = c.assign_coords(gage_id=c.gage_id.astype(str).str.strip())
        c.to_netcdf(d / "flow_reaches.nc")
    prog = d / "progress"
    prog.mkdir(exist_ok=True)
    units = list(chunk_units(slice(m["i0"], m["i1"]), FLOW_T))
    t_all = time.time()
    for n, (k, g0, g1) in enumerate(units):
        mark = prog / f"flow_{k}.done"
        if mark.exists():
            continue
        t0 = time.time()
        sub = ds[m["vars"]].isel(time=slice(g0, g1), feature_id=pos)

        def load():
            with dask.config.set(scheduler="threads", num_workers=a.threads):
                return sub.load()
        sub = retry(load, f"flow chunk {k}")
        for v in m["vars"]:
            arrs[v][g0 - m["i0"]:g1 - m["i0"], :] = sub[v].values.astype(np.float32)
        mark.touch()
        print(f"flow chunk {k} ({n + 1}/{len(units)}): {g1 - g0} h x {n_r} reaches in {time.time() - t0:.0f} s "
              f"(total {(time.time() - t_all) / 60:.1f} min)", flush=True)
    print(f"flow done: {n_r} reaches x {n_t} h -> {d / 'flow.zarr'}")


# ---------------------------------------------------------------------------------------------
def cmd_pull_land(a):
    d, meta = load_region(a.region_dir)
    m = meta["land"]
    ds = open_store(LAND_ZARR)
    cats = pd.read_csv(d / "divides.csv").cat_id.tolist()
    ci = {c: i for i, c in enumerate(cats)}
    w = pd.read_csv(d / "land_weights.csv")
    w["c"] = w.cat_id.map(ci)
    w["ty"], w["tx"] = w.iy // TILE, w.ix // TILE
    tiles = []  # per tile: read window, local catchments, sparse (cells x local cats) weights
    for (ty, tx), wt in w.groupby(["ty", "tx"]):
        iy0, iy1, ix0, ix1 = wt.iy.min(), wt.iy.max() + 1, wt.ix.min(), wt.ix.max() + 1
        local = np.unique(wt.c.values)
        li = np.searchsorted(local, wt.c.values)
        cell = (wt.iy.values - iy0) * (ix1 - ix0) + (wt.ix.values - ix0)
        W = sp.csr_matrix((wt.frac_of_cat.values, (cell, li)), shape=((iy1 - iy0) * (ix1 - ix0), len(local)))
        tiles.append((slice(iy0, iy1), slice(ix0, ix1), local, W.T.tocsr()))
    n_t, n_c = m["n_time"], len(cats)
    units = list(chunk_units(slice(m["i0"], m["i1"]), LAND_T))
    g = zarr.open_group(d / "land.zarr", mode="a")
    arrs = {v: g[v] if v in g else g.create_array(v, shape=(n_t, n_c), chunks=(LAND_T, min(COL_CHUNK, n_c)),
                                                  dtype="float64", fill_value=np.nan) for v in m["vars"]}
    valid = g["valid"] if "valid" in g else g.create_array("valid", shape=(len(units), n_c),
                                                            chunks=(len(units), min(COL_CHUNK, n_c)),
                                                            dtype="float64", fill_value=np.nan)
    prog = d / "progress"
    prog.mkdir(exist_ok=True)
    print(f"land: {n_c} catchments over {len(tiles)} tiles, {len(units)} time chunks", flush=True)
    t_all = time.time()
    for n, (k, g0, g1) in enumerate(units):
        mark = prog / f"land_{k}.done"
        if mark.exists():
            continue
        t0 = time.time()
        vmin = np.full(n_c, np.inf)
        for v in m["vars"]:
            parts = [ds[v].isel(time=slice(g0, g1), y=ys, x=xs).data for ys, xs, _, _ in tiles]

            def load():
                with dask.config.set(scheduler="threads", num_workers=a.threads):
                    return dask.compute(*parts)
            blocks = retry(load, f"land chunk {k} {v}")
            num, den = np.zeros((g1 - g0, n_c)), np.zeros((g1 - g0, n_c))
            for (ys, xs, local, WT), blk in zip(tiles, blocks):
                arr = np.asarray(blk).reshape(g1 - g0, -1)
                ok = np.isfinite(arr)
                num[:, local] += (WT @ np.where(ok, arr, 0.0).T).T
                den[:, local] += (WT @ ok.astype(float).T).T
            with np.errstate(invalid="ignore", divide="ignore"):
                arrs[v][g0 - m["i0"]:g1 - m["i0"], :] = np.where(den > 0, num / den, np.nan)
            vmin = np.minimum(vmin, den.min(axis=0))
        valid[n, :] = vmin
        mark.touch()
        print(f"land chunk {k} ({n + 1}/{len(units)}): {g1 - g0} steps in {time.time() - t0:.0f} s "
              f"(total {(time.time() - t_all) / 60:.1f} min)", flush=True)
    print(f"land done -> {d / 'land.zarr'}")


# ---------------------------------------------------------------------------------------------
def cmd_extract(a):
    d, meta = load_region(a.region_dir)
    out = Path(a.out_dir)
    divs = pd.read_csv(d / "divides.csv")
    if a.all:
        cats = divs.cat_id.tolist()
    elif a.basin:
        con = sqlite3.connect(next((Path(a.basin) / "config").glob("*_subset.gpkg")))
        cats = sorted(pd.read_sql("SELECT divide_id FROM divides", con).divide_id)
        con.close()
    else:
        cats = sorted(pd.read_csv(a.cats).iloc[:, 0].astype(str))
    pos_c = {c: i for i, c in enumerate(divs.cat_id)}
    unknown = [c for c in cats if c not in pos_c]
    if unknown:
        sys.exit(f"{len(unknown)} catchments are not in the region: {unknown[:5]}")
    for p in ("progress",):
        need = list(chunk_units(slice(meta["flow"]["i0"], meta["flow"]["i1"]), FLOW_T))
        missing = [k for k, _, _ in need if not (d / p / f"flow_{k}.done").exists()]
        if missing:
            sys.exit(f"flow pull unfinished: {len(missing)} time chunks left (run pull-flow)")
    out.mkdir(parents=True, exist_ok=True)
    tag = f"{meta['start']}_{meta['end']}"
    note = "extracted by fetch_nwm_vpu.py from " + str(d) + (f" for NGIAB folder {a.basin}" if a.basin else "")
    area = divs.set_index("cat_id").area_km2.reindex(cats)
    area.index.name = "divide_id"

    # flow: crosswalk rows and reaches of these catchments
    xw = pd.read_csv(d / "crosswalk.csv")
    xw = xw[xw.cat_id.isin(set(cats))].reset_index(drop=True)
    xw.to_csv(out / "crosswalk.csv", index=False)
    rc = xr.open_dataset(d / "flow_reaches.nc").load()
    r_all = rc.feature_id.values
    want = np.unique(xw.nwm_feature_id.values)
    want = want[np.isin(want, r_all)]
    cols = np.searchsorted(r_all, want)
    m = meta["flow"]
    t = pd.date_range(m["time0"], periods=m["n_time"], freq=f"{m['step_h']}h")
    g = zarr.open_group(d / "flow.zarr", mode="r")
    fl = xr.Dataset({v: (("time", "feature_id"), g[v].get_orthogonal_selection((slice(None), cols)),
                         m["attrs"][v]) for v in m["vars"]},
                    coords={"time": t, **{c: rc[c].isel(feature_id=cols) for c in rc.coords}})
    for v in m["vars"]:
        fl[v].attrs.pop("_FillValue", None)
        fl[v].attrs.pop("missing_value", None)
        fl[v].attrs.pop("scale_factor", None)
        fl[v].attrs.pop("add_offset", None)
        fl[v].encoding = dict(ENC)
    fl.attrs = {"source": m["source"], "note": note}
    fl.to_netcdf(out / f"nwm_chrtout_{tag}.nc")
    check = check_targets(fl, xw, None, area=area,
                          forcings=Path(a.forcings) if a.forcings else
                          (Path(a.basin) / "forcings" / "forcings.nc" if a.basin else None))
    check.to_csv(out / "target_check.csv")

    # land
    w = pd.read_csv(d / "land_weights.csv")
    w = w[w.cat_id.isin(set(cats))].reset_index(drop=True)
    w.to_csv(out / "land_weights.csv", index=False)
    ci = np.array([pos_c[c] for c in cats])
    m = meta["land"]
    gl = zarr.open_group(d / "land.zarr", mode="r")
    need = list(chunk_units(slice(m["i0"], m["i1"]), LAND_T))
    missing = [k for k, _, _ in need if not (d / "progress" / f"land_{k}.done").exists()]
    if missing:
        sys.exit(f"land pull unfinished: {len(missing)} time chunks left (run pull-land)")
    t = pd.date_range(m["time0"], periods=m["n_time"], freq=f"{m['step_h']}h")
    attrs = {v: {k: x for k, x in m["attrs"][v].items()
                 if k not in ("_FillValue", "missing_value", "scale_factor", "add_offset")} for v in m["vars"]}
    means = xr.Dataset({v: (("time", "cat_id"), gl[v].get_orthogonal_selection((slice(None), ci)), attrs[v])
                        for v in m["vars"]}, coords={"time": t, "cat_id": np.array(cats)})
    means["valid_weight_min"] = ("cat_id", gl["valid"].get_orthogonal_selection((slice(None), ci)).min(axis=0), {
        "long_name": "lowest fraction of catchment weight on valid (non-fill) cells over all steps"})
    if "ACCET" in means:
        means["ET_3h"] = accumulation_to_step(means["ACCET"]).assign_attrs(
            long_name="ET over the 3 h step ending at time (diff of ACCET; negative = dew)", units="mm")
    if "ACSNOM" in means:
        means["MELT_3h"] = accumulation_to_step(means["ACSNOM"]).assign_attrs(
            long_name="snowmelt over the 3 h step ending at time (diff of ACSNOM)", units="mm")
    for v in means.data_vars:
        means[v].encoding = dict(ENC)
    means.attrs = {"source": m["source"], "method": "area-weighted mean of 1 km LDASOUT cells over gpkg divides",
                   "note": note}
    means.to_netcdf(out / f"nwm_ldasout_{tag}.nc")
    land_check(means, w, area, meta["start"], meta["end"]).to_csv(out / "land_check.csv")
    print(f"extracted {len(cats)} catchments, {len(want)} reaches -> {out} "
          f"({int(check.flag.sum())} targets flagged)")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("region")
    r.add_argument("region_dir")
    sel = r.add_mutually_exclusive_group(required=True)
    sel.add_argument("--vpu")
    sel.add_argument("--basin")
    sel.add_argument("--cats", help="CSV with a cat_id column (scripts/select_cats.py)")
    r.add_argument("--gpkg", type=Path, default=GPKG)
    r.add_argument("--start", default="2016-10-01")
    r.add_argument("--end", default="2021-10-01")
    for name, thr in (("pull-flow", 32), ("pull-land", 16)):
        p = sub.add_parser(name)
        p.add_argument("region_dir")
        p.add_argument("--threads", type=int, default=thr)
    e = sub.add_parser("extract")
    e.add_argument("region_dir")
    e.add_argument("out_dir")
    sel = e.add_mutually_exclusive_group(required=True)
    sel.add_argument("--basin")
    sel.add_argument("--cats")
    sel.add_argument("--all", action="store_true")
    e.add_argument("--forcings")
    a = ap.parse_args()
    {"region": cmd_region, "pull-flow": cmd_pull_flow, "pull-land": cmd_pull_land, "extract": cmd_extract}[a.cmd](a)


if __name__ == "__main__":
    main()
