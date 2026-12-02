"""Per catchment: the target split into surface (qSfcLatRunoff) and bucket (qBucket) parts, as
depth over the catchment, next to NWM's underground runoff from the 1 km grid (qc_ugdrnoff.py).

bucket_ratio = qBucket depth / UGDRNOFF depth tests the mapping by area (NWM feeds each bucket
from the land under its NHDPlus catchment); the surface part has no grid counterpart because NWM
routes it over the 250 m grid first, so its spread across catchments is reported as is.

Usage: python scripts/qc_components.py <nwm_dir> <ugdrnoff.csv> <out.csv>
   nwm_dir holds crosswalk.csv, target_check.csv and nwm_chrtout_*.nc (fetch_nwm.py's output).
"""

import sys
from pathlib import Path

import pandas as pd
import xarray as xr


def main():
    d, ug, out = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
    xw = pd.read_csv(d / "crosswalk.csv")
    w = xw.assign(weight=xw.weight if "weight" in xw else 1.0)
    tc = pd.read_csv(d / "target_check.csv", index_col=0)
    nwm = xr.open_dataset(next(d.glob("nwm_chrtout_*.nc")))
    ms = nwm.qSfcLatRunoff.mean("time").to_pandas()
    mb = nwm.qBucket.mean("time").to_pandas()
    ms = ms[~ms.index.duplicated()]
    mb = mb[~mb.index.duplicated()]
    w["qs"] = w.nwm_feature_id.map(ms) * w.weight
    w["qb"] = w.nwm_feature_id.map(mb) * w.weight
    g = w.groupby("cat_id")[["qs", "qb"]].sum()
    c = tc.join(g)
    k = 3.15576e7 / (c.area_km2 * 1e3)
    c["sfc_mm"] = c.qs * k
    c["bkt_mm"] = c.qb * k
    u = pd.read_csv(ug, index_col=0)
    c = c.join(u)
    c["bucket_ratio"] = c.bkt_mm / c.ugdrnoff_mm_yr
    c.index.name = "cat_id"
    c.to_csv(out)


if __name__ == "__main__":
    main()
