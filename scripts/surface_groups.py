"""X1.7 / D1.6 form m inputs (docs/layers/L1_target.md): NWM target split into its surface and bucket parts per
catchment, upstream clusters, and the surface pile-up flag. Run from the repo root.

    python scripts/surface_groups.py <stage2 bundle> <out dir> [--cluster-size 5]

Writes into <out dir>:
    components.f64  [n_cat, 2, n_steps] little-endian f64: qSfcLatRunoff, qBucket [m3/s], summed
                    over each catchment's NWM reaches with the target's crosswalk weights (the same
                    sum as the bundle target, which is checked)
    groups.csv      cat_id, group (outlet cat of the upstream cluster), area_km2, sfc_mm, bkt_mm,
                    sfc_rel (surface depth / basin median), flagged (sfc_rel < 0.1 or > 5)

Clusters are make_variant_bundles.py's (run 3): close a cluster at the first node whose unassigned
upstream set reaches the size.
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import xarray as xr

sys.path.insert(0, str(Path(__file__).resolve().parent))
from make_variant_bundles import clusters  # noqa: E402

LO, HI = 0.1, 5.0


def build(src: Path, out: Path, nwm: Path = None, basin: Path = None, cluster_size: int = 5) -> pd.DataFrame:
    """components.f64 + groups.csv for bundle src into out; nwm: the NWM folder the bundle's target
    came from (default data/nwm/gage-<gage>), basin: the folder with config/*.gpkg (default the
    bundle's basin)."""
    m = json.loads((src / "meta.json").read_text())
    cats = [c["id"] for c in m["catchments"]]
    area = {c["id"]: float(c["area_km2"]) for c in m["catchments"]}
    n = m["n_steps"]
    if nwm is None:
        gage = m["basin"].split("gage-")[1].split("_")[0]
        nwm = Path("data/nwm") / f"gage-{gage}"
    idx = pd.date_range(m["start_time"], periods=n, freq="h")
    ds = xr.open_dataset(next(Path(nwm).glob("nwm_chrtout_*.nc")))
    xw = pd.read_csv(Path(nwm) / "crosswalk.csv")
    w = xw.assign(weight=xw["weight"] if "weight" in xw else 1.0)

    comp = np.full((len(cats), 2, n), np.nan)
    for j, var in enumerate(("qSfcLatRunoff", "qBucket")):
        x = ds[var].to_pandas()
        x = x.loc[:, ~x.columns.duplicated()]
        ww = w[w.nwm_feature_id.isin(x.columns)]
        mat = ww.pivot_table(index="nwm_feature_id", columns="cat_id", values="weight", aggfunc="sum", fill_value=0.0)
        q = pd.DataFrame(x[mat.index].to_numpy() @ mat.to_numpy(), index=x.index, columns=mat.columns)
        comp[:, j] = q.reindex(index=idx, columns=cats).to_numpy().T

    scale = Path(nwm) / "target_scale.csv"  # --targets budget / k2: the target is scaled per catchment
    if scale.exists():
        k = pd.read_csv(scale, index_col="cat_id")["factor"].reindex(cats).fillna(1.0).to_numpy()
        comp *= k[:, None, None]
    ser = np.fromfile(src / "series.f64", "<f8").reshape(len(cats), 3, n)
    tgt = ser[:, 0]
    ok = np.isfinite(tgt)
    comp[:, :, ~ok.all(0)] = np.nan
    err = np.nanmax(np.abs(comp.sum(1) - tgt)[ok]) if ok.any() else 0.0
    if not err < 1e-6 * max(1.0, np.nanmax(tgt)):
        sys.exit(f"components don't sum to the bundle target (max diff {err})")

    yr = 3.15576e7 / (np.array([area[c] for c in cats]) * 1e3)
    sfc = np.nanmean(comp[:, 0], 1) * yr
    bkt = np.nanmean(comp[:, 1], 1) * yr
    rel = sfc / np.median(sfc)
    group = clusters(Path(basin) if basin else Path(m["basin"]), cats, area, cluster_size)

    out.mkdir(parents=True, exist_ok=True)
    (out / "components.f64").write_bytes(np.ascontiguousarray(comp, "<f8").tobytes())
    g = pd.DataFrame({"cat_id": cats, "group": [group[c] for c in cats], "area_km2": [area[c] for c in cats],
                      "sfc_mm": sfc, "bkt_mm": bkt, "sfc_rel": rel, "flagged": (rel < LO) | (rel > HI)})
    g.to_csv(out / "groups.csv", index=False)
    ng = g.group.nunique()
    nf = g.groupby("group").flagged.any().sum()
    print(f"{len(cats)} cats, {ng} clusters ({nf} with a flagged member), {g.flagged.sum()} flagged; "
          f"component sum check max diff {err:.2e}")
    return g


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("src", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--cluster-size", type=int, default=5)
    ap.add_argument("--nwm", type=Path, help="NWM folder of the bundle's target (default data/nwm/gage-<gage>)")
    ap.add_argument("--basin", type=Path, help="folder with config/*.gpkg (default the bundle's basin)")
    ap.add_argument("--member-lambdas", action="store_true",
                    help="also write member_m.csv (flagged 1, else 0) and lambda_none.csv (D1.6 form m)")
    a = ap.parse_args()
    g = build(a.src, a.out, a.nwm, a.basin, a.cluster_size)
    if a.member_lambdas:
        g.assign(**{"lambda": g.flagged.astype(float)})[["cat_id", "lambda"]].to_csv(a.out / "member_m.csv", index=False)
        pd.DataFrame(columns=["group", "lambda"]).to_csv(a.out / "lambda_none.csv", index=False)


if __name__ == "__main__":
    main()
