"""EXPERIMENTAL (opt-in): add orphan NWM reaches to the crosswalk.

Orphans (scripts/qc_crosswalk.py, qc_orphans.csv) are NWM reaches that drain into the NextGen network
but belong to no flowpath: mostly where NextGen lumps cross-border land into one giant divide while
NWM keeps its own reaches (docs/target_qc_findings.md sections 2, 4, 8). Their inflow is missing from
every target. Here each orphan joins the catchment whose divide contains its RouteLink midpoint, or,
outside every divide, the catchment of the flowpath it drains into. Weight 1, never a flowpath outlet.
VPU 09 test: giant border divides go from ~0 to 49-117 mm/yr; accumulation 25th pct 0.70 -> 0.85.

Run before fetching NWM data (the fetch reads the crosswalk's reach ids):
    python scripts/absorb_orphans.py <crosswalk.csv> <qc_orphans.csv> <gpkg> <RouteLink.nc> <out.csv>
Adds a column `orphan` (True for added rows).
"""

import sys

import geopandas as gpd
import pandas as pd
import xarray as xr


def absorb(xw: pd.DataFrame, orphans: pd.DataFrame, gpkg, routelink) -> pd.DataFrame:
    rl = xr.open_dataset(routelink)
    pos = pd.DataFrame({"lat": rl.lat.values, "lon": rl.lon.values}, index=rl.link.values.astype("int64"))
    o = orphans[~orphans.comid.isin(xw.nwm_feature_id)].drop_duplicates("comid").join(pos, on="comid")
    pts = gpd.GeoDataFrame(o, geometry=gpd.points_from_xy(o.lon, o.lat), crs="EPSG:4326")
    div = gpd.read_file(gpkg, layer="divides", columns=["divide_id"])
    hit = gpd.sjoin(pts.to_crs(div.crs), div, how="left", predicate="within").drop_duplicates("comid")
    fallback = hit.enters_wb.str.replace("wb-", "cat-", regex=False)
    hit["cat_id"] = hit.divide_id.fillna(fallback)
    hit = hit[hit.cat_id.notna()]
    wb_of = xw.drop_duplicates("cat_id").set_index("cat_id").wb_id
    add = pd.DataFrame({"nwm_feature_id": hit.comid.astype("int64"), "wb_id": hit.cat_id.map(wb_of),
                        "cat_id": hit.cat_id, "hf_hydroseq": pd.NA, "is_wb_outlet": False, "weight": 1.0,
                        "gage": pd.NA, "orphan": True})
    add = add[add.wb_id.notna()]
    out = pd.concat([xw.assign(orphan=False), add], ignore_index=True)
    inside = int(hit.divide_id.notna().sum())
    print(f"orphans {len(o)}: {inside} inside a divide, {len(hit) - inside} by downstream flowpath, "
          f"{len(add)} added to {add.cat_id.nunique()} catchments")
    return out


def main():
    xw_f, orph_f, gpkg, rl, out = sys.argv[1:6]
    absorb(pd.read_csv(xw_f), pd.read_csv(orph_f), gpkg, rl).to_csv(out, index=False)


if __name__ == "__main__":
    main()
