"""Check figure for fetch_nwm_land.py: the NWM 1 km land grid over a basin's NextGen catchments,
catchments shaded by mean water-year peak SWE, plus the basin-mean SWE series.

Usage:
    uv run --no-project --with "geopandas,pyogrio,xarray,netcdf4,matplotlib,pyproj" python \
        plot_land_grid.py <ngiab_data_dir> <nwm_dir> <out.png>
"""

import sys
from pathlib import Path

import geopandas as gpd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd
import pyproj
import xarray as xr
from matplotlib.colors import LinearSegmentedColormap
from shapely.geometry import box

PROJ4 = ("+proj=lcc +units=m +a=6370000.0 +b=6370000.0 +lat_1=30.0 +lat_2=60.0 +lat_0=40.0 "
         "+lon_0=-97.0 +x_0=0 +y_0=0 +k_0=1.0 +nadgrids=@null +wktext +no_defs")
BLUES = LinearSegmentedColormap.from_list("seq", ["#cde2fb", "#6da7ec", "#256abf", "#0d366b"])
INK, MUTED, GRID = "#1f1f1e", "#6b6a66", "#c9c7c1"


def main():
    data_dir, nwm_dir, out = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
    gpkg = next((data_dir / "config").glob("*_subset.gpkg"))
    lcc = pyproj.CRS.from_proj4(PROJ4)
    cats = gpd.read_file(gpkg, layer="divides")[["divide_id", "geometry"]].to_crs(lcc)
    w = pd.read_csv(nwm_dir / "land_weights.csv")
    cells = w[["ix", "iy", "x", "y"]].drop_duplicates()
    grid = gpd.GeoSeries([box(x - 500, y - 500, x + 500, y + 500) for x, y in zip(cells.x, cells.y)], crs=lcc)
    check = pd.read_csv(nwm_dir / "land_check.csv", index_col=0)
    peak = check.filter(like="peak_swe_WY").mean(axis=1)
    cats["peak"] = cats.divide_id.map(peak)
    nc = next(nwm_dir.glob("nwm_ldasout_*.nc"))
    ds = xr.open_dataset(nc)
    area = w.groupby("cat_id").overlap_km2.sum()
    swe = (ds["SNEQV"].to_pandas() * area.reindex(ds.cat_id.values).values).sum(axis=1) / area.sum()

    fig, (a, b) = plt.subplots(1, 2, figsize=(12, 4.6), gridspec_kw={"width_ratios": [1, 1.5]})
    cats.plot(ax=a, column="peak", cmap=BLUES, edgecolor="white", linewidth=0.8, legend=True,
              legend_kwds={"label": "mean WY peak SWE (mm)", "shrink": 0.8})
    grid.boundary.plot(ax=a, color=INK, linewidth=0.3, alpha=0.5)
    a.set_title(f"{len(cats)} NextGen catchments\non {len(cells)} NWM 1 km cells", color=INK, fontsize=10)
    a.set_axis_off()
    b.plot(swe.index, swe.values, color="#256abf", linewidth=2)
    b.set_title("Basin-mean NWM SWE (mm), area-weighted", color=INK, fontsize=10, loc="left")
    b.grid(axis="y", color=GRID, linewidth=0.5)
    for s in ["top", "right"]:
        b.spines[s].set_visible(False)
    b.tick_params(colors=MUTED, labelsize=8)
    b.set_ylim(bottom=0)
    fig.suptitle(data_dir.name, color=INK, fontsize=11, x=0.01, ha="left")
    fig.tight_layout()
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=150)
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
