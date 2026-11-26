"""Compare a folder extracted by fetch_nwm_vpu.py with the per-basin folder fetch_nwm.py and
fetch_nwm_land.py made for the same catchments.

Usage (repo root):
    uv run --no-project --with "xarray,netcdf4,pandas,numpy" python scripts/compare_nwm_extract.py \
        data/nwm/gage-<id> <extracted_dir> [--out report.csv]

Reports, per file: rows/ids only on one side, and for numbers the share of values that are
identical (NaN = NaN) and the largest absolute and relative difference. It also compares what
calibrate.py actually uses: load_target (per-catchment flow target, every hour) and ET_3h summed
per catchment.
"""

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import xarray as xr

sys.path.insert(0, str(Path(__file__).resolve().parent))
from calibrate import load_target  # noqa: E402

rows = []


def num(name, a, b):
    a, b = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
    same = (a == b) | (np.isnan(a) & np.isnan(b))
    d = np.abs(a - b)
    with np.errstate(invalid="ignore", divide="ignore"):
        rel = d / np.maximum(np.abs(a), np.abs(b))
    r = {"what": name, "n": a.size, "identical": same.mean() if a.size else 1.0,
         "nan_mismatch": int((np.isnan(a) != np.isnan(b)).sum()),
         "max_abs": np.nanmax(d) if np.isfinite(d).any() else 0.0,
         "max_rel": np.nanmax(rel[d > 0]) if (d > 0).any() else 0.0}
    rows.append(r)
    print(f"  {name:38s} n={r['n']:>10d} identical {r['identical']:.6f}  NaN mismatches {r['nan_mismatch']}  "
          f"max abs {r['max_abs']:.3g}  max rel {r['max_rel']:.3g}")


def note(name, text):
    rows.append({"what": name, "note": text})
    print(f"  {name:38s} {text}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("ref", type=Path)
    ap.add_argument("ext", type=Path)
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    print(f"{a.ref} vs {a.ext}")

    # crosswalk
    xr_, xe = pd.read_csv(a.ref / "crosswalk.csv"), pd.read_csv(a.ext / "crosswalk.csv")
    for x in (xr_, xe):
        if "weight" not in x:
            x["weight"] = 1.0
    k = ["nwm_feature_id", "cat_id"]
    m = xr_.merge(xe, on=k, how="outer", suffixes=("_ref", "_ext"), indicator=True)
    note("crosswalk rows", f"ref {len(xr_)}, ext {len(xe)}, only ref {(m._merge == 'left_only').sum()}, "
                           f"only ext {(m._merge == 'right_only').sum()}")
    b = m[m._merge == "both"]
    num("crosswalk weight", b.weight_ref, b.weight_ext)
    diff_w = b[b.weight_ref != b.weight_ext]
    if len(diff_w):
        print(diff_w[k + ["weight_ref", "weight_ext"]].to_string(index=False))
    note("crosswalk is_wb_outlet differs", str(int((b.is_wb_outlet_ref != b.is_wb_outlet_ext).sum())))
    g = b.gage_ref.fillna("").astype(str) != b.gage_ext.fillna("").astype(str)
    note("crosswalk gage differs", str(int(g.sum())))

    # CHRTOUT
    fr = xr.open_dataset(next(a.ref.glob("nwm_chrtout_*.nc")))
    fe = xr.open_dataset(next(a.ext.glob("nwm_chrtout_*.nc")))
    fr = fr.isel(feature_id=~pd.Index(fr.feature_id.values).duplicated())
    ids = np.intersect1d(fr.feature_id.values, fe.feature_id.values)
    note("chrtout reaches", f"ref {fr.sizes['feature_id']}, ext {fe.sizes['feature_id']}, common {len(ids)}")
    note("chrtout times equal", str(bool(np.array_equal(fr.time.values, fe.time.values))))
    for v in fr.data_vars:
        if v in fe:
            num(f"chrtout {v}", fr[v].sel(feature_id=ids).values, fe[v].sel(feature_id=ids).values)
    for c in ("gage_id", "latitude", "longitude", "elevation", "order"):
        if c in fr.coords and c in fe.coords:
            eq = (fr[c].sel(feature_id=ids).values == fe[c].sel(feature_id=ids).values).all()
            note(f"chrtout coord {c} equal", str(bool(eq)))

    # what calibrate.py uses: per-catchment target, every hour
    cats = sorted(set(xr_.cat_id) | set(xe.cat_id))
    idx = pd.DatetimeIndex(fr.time.values)
    num("load_target (m3/s, every hour)", load_target(a.ref, cats, idx), load_target(a.ext, cats, idx))

    # LDASOUT
    lr = xr.open_dataset(next(a.ref.glob("nwm_ldasout_*.nc")))
    le = xr.open_dataset(next(a.ext.glob("nwm_ldasout_*.nc")))
    cc = np.intersect1d(lr.cat_id.values, le.cat_id.values)
    note("ldasout catchments", f"ref {lr.sizes['cat_id']}, ext {le.sizes['cat_id']}, common {len(cc)}")
    note("ldasout times equal", str(bool(np.array_equal(lr.time.values, le.time.values))))
    for v in lr.data_vars:
        if v in le:
            num(f"ldasout {v}", lr[v].sel(cat_id=cc).values, le[v].sel(cat_id=cc).values)
    num("ET_3h sum per catchment (mm)", lr.ET_3h.sel(cat_id=cc).sum("time").values,
        le.ET_3h.sel(cat_id=cc).sum("time").values)

    # land weights
    wr, we = pd.read_csv(a.ref / "land_weights.csv"), pd.read_csv(a.ext / "land_weights.csv")
    m = wr.merge(we, on=["cat_id", "iy", "ix"], how="outer", suffixes=("_ref", "_ext"), indicator=True)
    note("land_weights rows", f"ref {len(wr)}, ext {len(we)}, only ref {(m._merge == 'left_only').sum()}, "
                              f"only ext {(m._merge == 'right_only').sum()}")
    b = m[m._merge == "both"]
    num("land_weights frac_of_cat", b.frac_of_cat_ref, b.frac_of_cat_ext)

    # checks
    for f in ("target_check.csv", "land_check.csv"):
        cr = pd.read_csv(a.ref / f, index_col=0)
        ce = pd.read_csv(a.ext / f, index_col=0)
        ix = cr.index.intersection(ce.index)
        note(f, f"ref {len(cr)}, ext {len(ce)}, common {len(ix)}")
        for c in cr.columns.intersection(ce.columns):
            if c == "flag":
                note(f"{f} flag differs", str(int((cr.loc[ix, c] != ce.loc[ix, c]).sum())))
            elif pd.api.types.is_numeric_dtype(cr[c]):
                num(f"{f} {c}", cr.loc[ix, c], ce.loc[ix, c])
    if a.out:
        pd.DataFrame(rows).to_csv(a.out, index=False)


if __name__ == "__main__":
    main()
