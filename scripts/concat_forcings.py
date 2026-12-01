"""Join ngiab-prep forcings.nc files that cover consecutive time windows into one file.

ngiab-prep can only prep a whole VPU in pieces (its raw AORC cache for a VPU-year is ~85 GB), so the
VPU 06 run preps quarter-years and joins them here. Each piece is (catchment-id, time) with the same
catchments in the same order; a piece's last step equals the next piece's first step (both include
their endpoints), so a step already written is skipped. Variables are copied with the pieces' dtypes
and no compression, as ngiab-prep writes them; one variable at a time, so memory stays ~1 piece-variable.

usage: concat_forcings.py <out.nc> <piece1.nc> <piece2.nc> ...   (pieces in time order)
"""

import sys

import netCDF4 as nc
import numpy as np


def main():
    out_f, pieces = sys.argv[1], sys.argv[2:]
    srcs = [nc.Dataset(p) for p in pieces]
    ids0 = srcs[0]["ids"][:]
    for p, s in zip(pieces, srcs):
        if not np.array_equal(s["ids"][:], ids0):
            sys.exit(f"{p}: catchment ids differ from {pieces[0]}")
    # time axis from the first catchment's Time row; keep each piece's steps after the last kept one
    keep, last = [], None
    for p, s in zip(pieces, srcs):
        t = s["Time"][0, :].astype(np.int64)
        if last is not None and t[0] > last + 3600:
            sys.exit(f"{p}: gap after {last} (starts {t[0]})")
        k = np.nonzero(t > last)[0] if last is not None else np.arange(len(t))
        if len(k) and not np.all(np.diff(t[k]) == 3600):
            sys.exit(f"{p}: steps are not hourly")
        keep.append(k)
        last = int(t[k[-1]]) if len(k) else last
    n_t = sum(len(k) for k in keep)
    n_c = len(ids0)
    s0 = srcs[0]
    with nc.Dataset(out_f, "w", format=s0.data_model) as o:
        o.setncatts({a: s0.getncattr(a) for a in s0.ncattrs()})
        o.createDimension("catchment-id", n_c)
        o.createDimension("time", n_t)
        for name, v in s0.variables.items():
            ov = o.createVariable(name, v.datatype, v.dimensions)
            ov.setncatts({a: v.getncattr(a) for a in v.ncattrs() if a != "_FillValue"})
            if v.dimensions == ("catchment-id",):
                ov[:] = v[:]
                continue
            pos = 0
            for s, k in zip(srcs, keep):
                if len(k):
                    ov[:, pos:pos + len(k)] = s[name][:, k[0]:k[-1] + 1]
                    pos += len(k)
            print(f"{name}: {n_c} x {n_t}", flush=True)
    for s in srcs:
        s.close()
    print(f"{out_f}: {n_c} catchments, {n_t} steps from {len(pieces)} pieces")


if __name__ == "__main__":
    main()
