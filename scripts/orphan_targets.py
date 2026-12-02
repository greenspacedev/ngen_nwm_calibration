"""NWM targets with orphan reaches added (ngencal --orphans; docs/target_qc_findings.md section 10).

Builds <nwm_dir>_orph from a fetched basin NWM folder: the crosswalk plus the orphan reaches homed in
the basin's catchments (absorb_orphans.apply with the CONUS table ngencal/data/orphan_homes.csv.gz),
CHRTOUT for the added reaches pulled from the retrospective zarr and merged into one file, and
target_check.csv redone for the new targets. Every other file is a symlink to nwm_dir (land data,
land weights: they don't depend on the crosswalk).

Usage: python scripts/orphan_targets.py <nwm_dir> <ngiab_basin_dir> <start> <end>
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import xarray as xr

sys.path.insert(0, str(Path(__file__).resolve().parent))
from absorb_orphans import apply  # noqa: E402
from fetch_nwm import VARS, ZARR, check_targets  # noqa: E402

HOMES = Path(__file__).resolve().parent.parent / "ngencal" / "data" / "orphan_homes.csv.gz"


def main():
    src, basin, start, end = Path(sys.argv[1]).resolve(), Path(sys.argv[2]), sys.argv[3], sys.argv[4]
    dst = src.with_name(f"{src.name}_orph")
    dst.mkdir(exist_ok=True)
    xw = apply(pd.read_csv(src / "crosswalk.csv"), pd.read_csv(HOMES))
    added = xw[xw.orphan]
    print(f"added {len(added)} orphan reaches to {added.cat_id.nunique()} catchments")

    chrt = next(src.glob("nwm_chrtout_*.nc"))
    base = xr.open_dataset(chrt)
    new = np.setdiff1d(added.nwm_feature_id.unique(), base.feature_id.values)
    if len(new):
        ds = xr.open_zarr(ZARR, storage_options={"anon": True}, consolidated=True)
        have = np.intersect1d(new, ds.feature_id.values)
        if len(have) < len(new):
            print(f"{len(new) - len(have)} orphan reaches not in the zarr (left out)")
            xw = xw[~xw.nwm_feature_id.isin(np.setdiff1d(new, have))]
        extra = ds[VARS].sel(feature_id=have, time=slice(start, end)).load()
        extra = extra.assign_coords(gage_id=extra.gage_id.astype(str).str.strip())
        keep = [c for c in base.coords if c in extra.coords]
        merged = xr.concat([base.drop_vars([c for c in base.coords if c not in keep and c != "feature_id"]),
                            extra.drop_vars([c for c in extra.coords if c not in keep and c != "feature_id"])],
                           dim="feature_id")
    else:
        merged = base
    for v in merged.data_vars:
        merged[v].encoding = {"zlib": True, "complevel": 4, "dtype": "float32"}
    merged = merged.load()
    base.close()
    merged.drop_vars(["crs"], errors="ignore").to_netcdf(dst / chrt.name)
    xw.to_csv(dst / "crosswalk.csv", index=False)

    gpkg = next((basin / "config").glob("*_subset.gpkg"))
    check_targets(merged, xw, gpkg, forcings=basin / "forcings" / "forcings.nc").to_csv(dst / "target_check.csv")
    own = {"crosswalk.csv", chrt.name, "target_check.csv"}
    for f in src.iterdir():
        link = dst / f.name
        if f.name not in own and not link.exists():
            link.symlink_to(f)
    print(f"{dst}: {merged.sizes['feature_id']} reaches")


if __name__ == "__main__":
    main()
