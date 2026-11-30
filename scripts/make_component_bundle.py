"""Run 7 pilot bundles: replace a bundle's NWM target with one NWM component per catchment.

    python scripts/make_component_bundle.py <src bundle> <out bundle> --component qBucket|qSfcLatRunoff

Arrays other than series.f64 are symlinked; series[:, 0] (target) is the component in m3/s.
"""
import argparse, json, shutil, sys
from pathlib import Path
import numpy as np, pandas as pd, xarray as xr

ap = argparse.ArgumentParser()
ap.add_argument("src", type=Path); ap.add_argument("out", type=Path); ap.add_argument("--component", required=True)
a = ap.parse_args()
m = json.loads((a.src / "meta.json").read_text())
cats = [c["id"] for c in m["catchments"]]
gage = m["basin"].split("gage-")[1].split("_")[0]
nwm = Path("data/nwm") / f"gage-{gage}"
idx = pd.date_range(m["start_time"], periods=m["n_steps"], freq="h")
ds = xr.open_dataset(next(nwm.glob("nwm_chrtout_*.nc")))
x = ds[a.component].to_pandas(); x = x.loc[:, ~x.columns.duplicated()]
xw = pd.read_csv(nwm / "crosswalk.csv"); w = xw.assign(weight=xw["weight"] if "weight" in xw else 1.0)
w = w[w.nwm_feature_id.isin(x.columns)]
mat = w.pivot_table(index="nwm_feature_id", columns="cat_id", values="weight", aggfunc="sum", fill_value=0.0)
q = pd.DataFrame(x[mat.index].to_numpy() @ mat.to_numpy(), index=x.index, columns=mat.columns).reindex(index=idx, columns=cats)
ser = np.fromfile(a.src / "series.f64", "<f8").reshape(len(cats), 3, m["n_steps"]).copy()
ser[:, 0] = np.where(np.isnan(ser[:, 0]), np.nan, q.to_numpy().T)
if a.out.exists(): shutil.rmtree(a.out)
a.out.mkdir(parents=True)
(a.out / "noah.f64").symlink_to((a.src / "noah.f64").resolve())
(a.out / "series.f64").write_bytes(np.ascontiguousarray(ser, "<f8").tobytes())
(a.out / "meta.json").write_text(json.dumps(dict(m, variant=f"component_{a.component}"), indent=1))
print(f"{a.out}: {a.component} / total target volume {np.nansum(ser[:, 0]) / np.nansum(np.fromfile(a.src / 'series.f64', '<f8').reshape(len(cats), 3, -1)[:, 0]):.2f}")
