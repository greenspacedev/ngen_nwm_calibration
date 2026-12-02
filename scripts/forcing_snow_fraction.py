"""Snow fraction per catchment from a basin's NGIAB forcing (AORC): share of precipitation on days whose mean
2 m temperature is <= 0 C (the CAMELS definition, Addor et al. 2017), over the whole forcing record.

Actual daily weather is needed: on 30-year climate normals the "typical day" is smoothed, so near-freezing
places come out nearly snow-free (Trinity R CA: 0.09 on PRISM daily normals vs 0.43 in CAMELS).

usage: python scripts/forcing_snow_fraction.py <basins folder> --out fs_forcing.csv
       (<basins folder>/<run>/forcings/forcings.nc, as ngencal/ngiab-prep write them)
"""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd
import xarray as xr


def one(nc: Path) -> pd.DataFrame:
    ds = xr.open_dataset(nc)
    ids = [str(x) for x in ds["ids"].values]
    t0 = pd.Timestamp(int(ds["Time"].values[0, 0]), unit="s") if ds["Time"].values[0, 0] > 1e8 else None
    n = ds.sizes["time"]
    idx = pd.date_range(t0 if t0 is not None else "2016-10-01", periods=n, freq="h")
    t = ds["TMP_2maboveground"].values - 273.15          # K -> C, (catchment, hour)
    p = ds["APCP_surface"].values                          # kg m-2 per hour = mm
    day = idx.normalize()
    td = pd.DataFrame(t.T, index=day).groupby(level=0).mean()
    pdd = pd.DataFrame(p.T, index=day).groupby(level=0).sum()
    snow = (pdd.where(td <= 0, 0.0)).sum()
    tot = pdd.sum()
    years = len(pdd) / 365.25
    return pd.DataFrame({"divide_id": ids, "fs_forcing": (snow / tot).to_numpy(),
                         "p_forcing_mm_yr": (tot / years).to_numpy(), "forcing_start": idx[0], "years": years})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("basins")
    ap.add_argument("--out", required=True)
    ap.add_argument("--pattern", default="*/forcings/forcings.nc")
    a = ap.parse_args()
    out = []
    for nc in sorted(Path(a.basins).glob(a.pattern)):
        d = one(nc)
        d["run"] = nc.parent.parent.name
        out.append(d)
        print(nc.parent.parent.name, len(d), f"{d.fs_forcing.median():.2f}")
    pd.concat(out, ignore_index=True).drop_duplicates("divide_id").to_csv(a.out, index=False)


if __name__ == "__main__":
    main()
