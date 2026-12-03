"""Orphan NWM reaches: give each one a NextGen catchment ("home"), and add them to crosswalks.

Orphans (scripts/qc_crosswalk.py, qc_orphans.csv) are NWM reaches that drain into the NextGen network
but belong to no flowpath: mostly where NextGen lumps cross-border land into one giant divide while
NWM keeps its own reaches (docs/target_qc_findings.md sections 2, 4, 8). Their inflow is missing from
every target. Each orphan's home is the catchment whose divide contains its RouteLink midpoint
(how = inside). Weight 1, never a flowpath outlet. VPU 09 test: giant border divides go from ~0 to
49-117 mm/yr; accumulation 25th pct 0.70 -> 0.85. Adopted as D1.4 (2026-12-02), inside homes only.

The homes table also lists, for orphans outside every divide, the catchment of the flowpath they drain
into (how = downstream), but `apply` leaves those out: 99% of that water is Canada's Great Lakes
drainage, which enters NextGen at four tiny lake-outlet catchments (St. Marys, St. Clair, Niagara,
St. Lawrence; up to 3.5M mm/yr). It is real water with no NextGen land, a routing boundary inflow, not
a calibration target (scripts/orphan_coverage.py; results/target_qc/conus/orphan_coverage/).

Only CONUS orphans (reaches in no flowpath of the whole hydrofabric) are homed. A basin subset has
more "orphans" by qc_crosswalk's definition: NWM reaches that NextGen puts in a neighbouring basin
but that RouteLink drains into this one. Those already belong to a catchment elsewhere and are not
added (docs/target_qc_findings.md section 10).

Two uses:
    # once: CONUS table of orphan homes (CONUS qc_orphans.csv from qc_crosswalk.py on the full fabric)
    python scripts/absorb_orphans.py homes <conus qc_orphans.csv> <conus_nextgen.gpkg> <RouteLink.nc> <out.csv>
    # per crosswalk: add the orphans whose home is one of its catchments (column `orphan` marks them)
    python scripts/absorb_orphans.py apply <crosswalk.csv> <orphan_homes.csv> <out.csv>
"""

import sys

import pandas as pd


def homes(orphans: pd.DataFrame, gpkg, routelink) -> pd.DataFrame:
    """comid -> cat_id (+ how: 'inside' a divide or 'downstream' flowpath's catchment)."""
    import geopandas as gpd
    import xarray as xr
    rl = xr.open_dataset(routelink)
    pos = pd.DataFrame({"lat": rl.lat.values, "lon": rl.lon.values}, index=rl.link.values.astype("int64"))
    o = orphans.drop_duplicates("comid").join(pos, on="comid")
    o = o[o.lat.notna()]
    pts = gpd.GeoDataFrame(o, geometry=gpd.points_from_xy(o.lon, o.lat), crs="EPSG:4326")
    div = gpd.read_file(gpkg, layer="divides", columns=["divide_id"])
    hit = gpd.sjoin(pts.to_crs(div.crs), div, how="left", predicate="within").drop_duplicates("comid")
    fallback = hit.enters_wb.str.replace("wb-", "cat-", regex=False)
    out = pd.DataFrame({"comid": hit.comid.astype("int64"), "cat_id": hit.divide_id.fillna(fallback),
                        "how": hit.divide_id.notna().map({True: "inside", False: "downstream"})})
    out = out[out.cat_id.notna()]
    print(f"orphans {len(o)}: {(out.how == 'inside').sum()} inside a divide, "
          f"{(out.how == 'downstream').sum()} by downstream flowpath, {out.cat_id.nunique()} catchments")
    return out


def apply(xw: pd.DataFrame, home: pd.DataFrame) -> pd.DataFrame:
    """The crosswalk plus the orphans homed inside its catchments' divides (orphan=True)."""
    if "how" in home:
        home = home[home.how == "inside"]
    h = home[home.cat_id.isin(xw.cat_id) & ~home.comid.isin(xw.nwm_feature_id)]
    wb_of = xw.drop_duplicates("cat_id").set_index("cat_id").wb_id
    add = pd.DataFrame({"nwm_feature_id": h.comid.astype("int64"), "wb_id": h.cat_id.map(wb_of),
                        "cat_id": h.cat_id, "hf_hydroseq": pd.NA, "is_wb_outlet": False, "weight": 1.0,
                        "gage": pd.NA, "orphan": True})
    return pd.concat([xw.assign(orphan=False), add], ignore_index=True)


def main():
    cmd, args = sys.argv[1], sys.argv[2:]
    if cmd == "homes":
        orph, gpkg, rl, out = args
        homes(pd.read_csv(orph), gpkg, rl).to_csv(out, index=False)
    elif cmd == "apply":
        xw_f, home_f, out = args
        xw = apply(pd.read_csv(xw_f), pd.read_csv(home_f))
        n = int(xw.orphan.sum())
        print(f"added {n} orphan reaches to {xw[xw.orphan].cat_id.nunique()} catchments")
        xw.to_csv(out, index=False)
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
