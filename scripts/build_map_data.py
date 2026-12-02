"""Build one region's data bundle for the target-QC map (map/index.html).

Writes to --out (e.g. map/data/gage-03180500/):
    divides.json      NextGen divides (lon/lat), one feature per catchment; feature id = the N
                         of cat-N (OmniMap's `divides` ids); QC and calibration stats as properties
    flowpaths.json    NextGen flowpaths; id = the N of wb-N (OmniMap's `flowpaths` ids)
    nwm_reaches.json  NWM reaches (NHDPlus flowlines from the reference fabric) for every COMID
                         the region's crosswalk maps, plus orphan reaches; id = COMID (OmniMap's
                         `nwm-flowlines` ids); properties: wb_id it is mapped to (or none), orphan
    nwm_catchments.json  NHDPlus catchment polygons of those COMIDs (reference fabric), the
                         area NWM's bucket inflow is computed over
    land_cells.json      per catchment: the 1 km NWM land cells it overlaps ([ix, iy, frac_of_cat])
    meta.json            region name, bounds, stat descriptions, grid definitions (1 km, 250 m)

Inputs are the files the pipeline already makes; --qc is scripts/qc_crosswalk.py's output.

Usage (from the repo root):
    uv run --no-project --with "geopandas,pyogrio,pandas,numpy,shapely" python scripts/build_map_data.py \
        --name "Greenbrier R. WV (03180500)" \
        --gpkg basins/gage-03180500_5yr/config/gage-03180500_5yr_subset.gpkg \
        --qc results/target_qc/gage-03180500 --land-weights data/nwm/gage-03180500/land_weights.csv \
        --eval brief_build/.../eval_per_catchment.csv [--reference data/reference/conus_reference.gpkg] \
        --out map/data/gage-03180500
"""

import argparse
import json
from pathlib import Path

import sys

import geopandas as gpd
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))

# NWM grids (WRF-Hydro LCC on a 6,370 km sphere). The 1 km land (LDASOUT) grid and the 250 m
# terrain-routing (RTOUT / Fulldom) grid share an origin; each 1 km cell holds 4 x 4 routing cells.
# From RTOUT's crs variable (GeoTransform) and the LDASOUT zarr's x/y.
LCC = ("+proj=lcc +lat_1=30 +lat_2=60 +lat_0=40 +lon_0=-97 +x_0=0 +y_0=0 "
       "+a=6370000 +b=6370000 +units=m +no_defs")
GRIDS = {
    "land_1km": {"x0": -2303999.17655, "y0": 1919999.66329, "dx": 1000.0, "nx": 4608, "ny": 3840,
                 "label": "NWM land model grid (LDASOUT, 1 km)"},
    "routing_250m": {"x0": -2303999.17655, "y0": 1919999.66329, "dx": 250.0, "nx": 18432, "ny": 15360,
                     "label": "NWM terrain routing grid (RTOUT / Fulldom, 250 m)"},
}

STATS = {  # property -> (label, description); shown in the map's colour menu and popups
    "area_ratio": ("Area ratio", "NextGen divide area / NHDPlus area of its mapped NWM reaches (1 = match)"),
    "tot_da_ratio": ("Drainage-area ratio", "NextGen total drainage area / NHDPlus total drainage area at the outlet reach"),
    "n_comids": ("NWM reaches", "NWM reaches mapped to this catchment"),
    "exit_to": ("Topology", "where the mapped reaches drain in NWM: ds = into NextGen's downstream flowpath"),
    "n_orphan_in": ("Orphan reaches", "NWM reaches in no NextGen catchment that drain into this one"),
    "runoff_ratio": ("Runoff / P", "NWM target runoff over AORC precipitation"),
    "budget_resid_frac": ("Budget residual", "(P - ET - Q) / P from NWM; near the basin value is good"),
    "flag": ("Runoff QA flag", "target runoff outside 1/3-3x the basin median, or above P"),
    "flag_budget": ("Budget QA flag", "budget residual off the basin's by more than 0.10"),
    "sfc_mm": ("Surface inflow (mm/yr)", "NWM qSfcLatRunoff assigned to the catchment, as depth over its area"),
    "bkt_mm": ("Bucket inflow (mm/yr)", "NWM qBucket assigned to the catchment, as depth over its area"),
    "ugdrnoff_mm_yr": ("Grid underground runoff (mm/yr)", "NWM land-model UGDRNOFF averaged over the catchment by 1 km cell overlap"),
    "bucket_ratio_k2": ("Bucket / grid ratio ÷ k²", "bucket_ratio / k2: what is left after NWM's map-projection area loss"),
    "k2": ("NWM area factor k²", "LCC areal scale at the catchment centroid; NWM channel inflow = k2 x land runoff"),
    "bucket_ratio": ("Bucket / grid ratio", "qBucket target / UGDRNOFF from the 1 km grid over the catchment (1 = the crosswalk gives the catchment the land NWM's buckets drain)"),
    "kge_valid": ("Held-out KGE", "calibrated CFE vs NWM target, held-out years"),
    "kge_valid_base": ("Held-out KGE, uncalibrated", "template CFE vs NWM target, held-out years"),
}


def num(id_str):
    return int(str(id_str).split("-")[1])


DECIMALS = 5  # lon/lat decimals; 4 (~10 m) keeps VPU-size bundles small


def to_geojson(gdf: gpd.GeoDataFrame, path: Path, id_col: str, tol_m: float):
    g = gdf.copy()
    g["geometry"] = g.geometry.simplify(tol_m, preserve_topology=True)
    g = g.to_crs(4326)
    feats = json.loads(g.to_json(drop_id=True, na="drop"))
    for f in feats["features"]:
        f["id"] = int(f["properties"][id_col])
        for k, v in list(f["properties"].items()):
            if isinstance(v, float):
                if not np.isfinite(v):  # JSON has no Infinity/NaN (e.g. KGE of a flat simulation)
                    del f["properties"][k]
                else:
                    f["properties"][k] = round(v, 4)
        for ring in _rings(f["geometry"]):
            ring[:] = [[round(x, DECIMALS), round(y, DECIMALS)] for x, y in ring]
    path.write_text(json.dumps(feats, separators=(",", ":"), allow_nan=False))
    return path.stat().st_size


def _rings(geom):
    t, c = geom["type"], geom["coordinates"]
    if t == "LineString":
        return [c]
    if t in ("MultiLineString", "Polygon"):
        return c
    if t == "MultiPolygon":
        return [r for p in c for r in p]
    return []


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--name", required=True)
    ap.add_argument("--gpkg", type=Path, required=True)
    ap.add_argument("--qc", type=Path, required=True)
    ap.add_argument("--land-weights", type=Path)
    ap.add_argument("--eval", type=Path, help="eval_per_catchment.csv (variant,window,cat_id,kge)")
    ap.add_argument("--reference", type=Path)
    ap.add_argument("--extra", type=Path, nargs="*", default=[],
                    help="CSVs with a cat_id/divide_id column whose stat columns are joined in")
    ap.add_argument("--crosswalk", type=Path)
    ap.add_argument("--routelink", type=Path, help="NWM RouteLink, to place reaches the reference fabric lacks")
    ap.add_argument("--simplify", type=float, default=15.0, help="metres")
    ap.add_argument("--decimals", type=int, default=5, help="lon/lat decimals (4 = ~10 m)")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    global DECIMALS
    DECIMALS = a.decimals

    qc = pd.read_csv(a.qc / "qc_catchments.csv")
    if "runoff_mm_yr" in qc and "precip_mm_yr" in qc:
        qc["runoff_ratio"] = qc.runoff_mm_yr / qc.precip_mm_yr
    if a.eval:
        ev = pd.read_csv(a.eval)
        v = ev[ev.window == "valid"].pivot_table(index="cat_id", columns="variant", values="kge")
        qc["kge_valid"] = qc.divide_id.map(v.get("calibrated"))
        base = v["baseline"] if "baseline" in v else v.get("baseline_cfe")  # basin runs / VPU runs
        qc["kge_valid_base"] = qc.divide_id.map(base)
    for x in a.extra:
        e = pd.read_csv(x)
        key = "divide_id" if "divide_id" in e else ("cat_id" if "cat_id" in e else e.columns[0])
        e = e.rename(columns={key: "divide_id"})
        e = e[["divide_id"] + [k for k in STATS if k in e and k not in qc]]
        qc = qc.merge(e, on="divide_id", how="left")
    keep = ["divide_id", "wb_id", "areasqkm", "tot_drainage_areasqkm", "has_flowline", "nwm_area_km2"] + \
        [k for k in STATS if k in qc]
    qc = qc[[c for c in dict.fromkeys(keep) if c in qc]]
    for c in ("flag", "flag_budget"):
        if c in qc:
            qc[c] = qc[c].map({True: 1, False: 0, "True": 1, "False": 0})

    div = gpd.read_file(a.gpkg, layer="divides", columns=["divide_id"])
    div = div.merge(qc, on="divide_id", how="left")
    div["nid"] = div.divide_id.map(num)
    sizes = {"divides": to_geojson(div, a.out / "divides.json", "nid", a.simplify)}

    fp = gpd.read_file(a.gpkg, layer="flowpaths", columns=["id", "order", "tot_drainage_areasqkm"])
    fp["nid"] = fp.id.map(num)
    sizes["flowpaths"] = to_geojson(fp, a.out / "flowpaths.json", "nid", a.simplify / 2)

    if a.reference:
        from qc_crosswalk import REF_FLOWLINES, REF_CATCHMENTS  # noqa: F401 (schema lives there)
        xw = pd.read_csv(a.crosswalk) if a.crosswalk else None
        orph = pd.read_csv(a.qc / "qc_orphans.csv")
        mapped = xw.groupby("nwm_feature_id")["wb_id"].agg(lambda s: ";".join(sorted(set(s))))
        ids = sorted(set(mapped.index.astype("int64")) | set(orph.comid.astype("int64")))
        fl = read_ref(a.reference, REF_FLOWLINES, ids)
        if a.routelink:  # reaches outside the reference fabric (e.g. Canada): points at RouteLink midpoints
            import xarray as xr
            rl = xr.open_dataset(a.routelink)
            pos = pd.Series(range(rl.sizes["feature_id"]), index=rl.link.values.astype("int64"))
            miss = [c for c in ids if c not in set(fl.comid) and c in pos.index]
            if miss:
                p = pos[miss].values
                pts = gpd.GeoDataFrame({"comid": miss}, crs=4326, geometry=gpd.points_from_xy(
                    rl.lon.values[p], rl.lat.values[p])).to_crs(fl.crs)
                fl = pd.concat([fl, pts], ignore_index=True)
                print(f"{len(miss)} NWM reaches without reference geometry drawn as points")
        fl["wb_id"] = fl.comid.map(mapped).fillna("")
        fl["orphan"] = fl.comid.isin(orph.comid).astype(int)
        sizes["nwm_reaches"] = to_geojson(fl, a.out / "nwm_reaches.json", "comid", a.simplify / 2)
        ca = read_ref(a.reference, REF_CATCHMENTS, ids)
        ca["wb_id"] = ca.comid.map(mapped).fillna("")
        ca["orphan"] = ca.comid.isin(orph.comid).astype(int)
        sizes["nwm_catchments"] = to_geojson(ca, a.out / "nwm_catchments.json", "comid", a.simplify)

    if a.land_weights:
        w = pd.read_csv(a.land_weights)
        cells = {str(num(c)): g[["ix", "iy", "frac_of_cat"]].round(4).values.tolist()
                 for c, g in w.groupby("cat_id")}
        (a.out / "land_cells.json").write_text(json.dumps(cells, separators=(",", ":")))

    b = div.to_crs(4326).total_bounds
    meta = {"name": a.name, "bounds": [round(x, 4) for x in b], "lcc": LCC, "grids": GRIDS,
            "stats": {k: {"label": v[0], "description": v[1]} for k, v in STATS.items() if k in div},
            "layers": [n for n in ("divides", "flowpaths", "nwm_reaches", "nwm_catchments") if (a.out / f"{n}.json").exists()],
            "summary": json.loads((a.qc / "qc_summary.json").read_text())}
    (a.out / "meta.json").write_text(json.dumps(meta, indent=1))
    print({k: f"{v / 1e6:.2f} MB" for k, v in sizes.items()})


def read_ref(ref: Path, spec, ids) -> gpd.GeoDataFrame:
    layer, idcol = spec
    g = gpd.read_file(ref, layer=layer, where=f"{idcol} IN ({','.join(map(str, ids))})")
    return g.rename(columns={idcol: "comid"})[["comid", "geometry"]].assign(comid=lambda d: d.comid.astype("int64"))


if __name__ == "__main__":
    main()
