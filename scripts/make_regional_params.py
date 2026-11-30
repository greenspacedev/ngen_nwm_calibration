"""Run 5: parameter regionalization for the arid basin (Susie Ck NV, 10321590). No calibration:
each receiver catchment gets a donor catchment's run 3 calibrated CFE parameters (ref variant,
per catchment, WY2018-19), then scripts/eval_run3.py scores the parameter table with the
distributed C CFE exactly like run 3.

    python scripts/make_regional_params.py --run3 runs/run3_mac --out runs/run5 [--k 1]

Variants (receiver = every Susie Ck catchment; donor seed s gives run5_<variant>_s<s>_10321590):
    default   hydrofabric CFE .ini values, no calibration (written once, as s1)
    innn      donors in Susie Ck outside the receiver's own upstream cluster, nearest by attributes
    ingood    as innn, donors limited to the top third by calibration-window objective
    xall      donors in the six other basins (pooled), nearest by attributes
    xprovo    donors in Provo UT only (same VPU 16, snow-fed)

Attributes (z-scored over donors + receivers): log precip, NWM ET / precip, NWM runoff / precip
(target_check.csv, 5-yr record), elevation, slope, mean TWI, layer-1 bexp, log dksat, smcmax.
The runoff ratio uses the NWM target, which every catchment has (no catchment is ungauged here);
this tests whether transferred parameters generalize better than each catchment's own fit.
--k > 1 takes the per-parameter median of the k nearest donors (log params in log space).
"""
import argparse
import glob
import json
import shutil
import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd

RECV = "10321590"
OTHER = ["02450250", "03180500", "04296000", "05592050", "10154200", "12020000"]
INI = {"b": "soil_params.b", "satdk": "soil_params.satdk", "satpsi": "soil_params.satpsi",
       "maxsmc": "soil_params.smcmax", "wltsmc": "soil_params.wltsmc", "slope": "soil_params.slop",
       "alpha_fc": "alpha_fc", "refkdt": "refkdt", "max_gw_storage": "max_gw_storage", "Cgw": "Cgw",
       "expon": "expon", "Klf": "K_lf", "Kn": "K_nash_subsurface"}
LOGP = {"CFE.satdk", "CFE.Cgw"}


def attrs(gage: str) -> pd.DataFrame:
    g = glob.glob(f"basins/gage-{gage}_5yr/config/*_subset.gpkg")[0]
    a = pd.read_sql("select * from 'divide-attributes'", sqlite3.connect(g)).set_index("divide_id")
    twi = a["dist_4.twi"].map(lambda s: sum(d["v"] * d["frequency"] for d in json.loads(s)))
    t = pd.read_csv(f"data/nwm/gage-{gage}/target_check.csv", index_col=0)
    f = pd.DataFrame({
        "logP": np.log(t.precip_mm_yr), "et_P": t.nwm_et_mm_yr / t.precip_mm_yr,
        "q_P": t.runoff_over_precip, "elev": a["mean.elevation"], "slope": a["mean.slope"], "twi": twi,
        "bexp": a["mode.bexp_soil_layers_stag=1"], "logks": np.log(a["geom_mean.dksat_soil_layers_stag=1"]),
        "smcmax": a["mean.smcmax_soil_layers_stag=1"]})
    f["gage"] = gage
    return f


def read_ini(p: Path) -> dict:
    out = {}
    for line in p.read_text().splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            k, v = line.split("=", 1)
            out[k.strip()] = v.split("[")[0].strip()
    return out


def pick(recv: pd.DataFrame, donors: pd.DataFrame, Z: pd.DataFrame, params: pd.DataFrame, k: int,
         exclude: dict = None):
    """For each receiver: k nearest donors in Z (Euclidean), minus excluded ones. Returns
    (param table, donor log)."""
    cols = list(params.columns)
    rows, log = [], []
    for r in recv.index:
        d = donors.index
        if exclude:
            d = d[~d.isin(exclude[r])]
        dist = np.sqrt(((Z.loc[d] - Z.loc[r]) ** 2).sum(axis=1)).sort_values()
        near = dist.index[:k]
        P = params.loc[near].copy()
        for c in cols:
            if c in LOGP:
                P[c] = np.log10(P[c])
        v = P.median()
        for c in cols:
            if c in LOGP:
                v[c] = 10 ** v[c]
        rows.append(v.rename(r))
        log.append({"cat_id": r, "donors": ";".join(near), "dist": round(float(dist.iloc[:k].mean()), 3),
                    "donor_gage": ";".join(donors.loc[near, "gage"])})
    return pd.DataFrame(rows), pd.DataFrame(log)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--run3", type=Path, default=Path("runs/run3_mac"))
    ap.add_argument("--out", type=Path, default=Path("runs/run5"))
    ap.add_argument("--k", type=int, default=1)
    a = ap.parse_args()
    tag = "" if a.k == 1 else f"k{a.k}"

    feats = pd.concat([attrs(g) for g in OTHER + [RECV]])
    feats = feats[~feats.index.duplicated()]
    num = feats.drop(columns="gage")
    Z = (num - num.mean()) / num.std()
    recv = feats[feats.gage == RECV]
    clusters = pd.read_csv(a.run3 / f"clusters_{RECV}.csv").set_index("cat_id")["group"]
    own = {c: clusters.index[clusters == clusters[c]] for c in recv.index}
    cfg = (a.run3 / f"run3_ref_s1_{RECV}" / "config.toml").read_text()

    def write(name, table, log=None):
        d = a.out / f"run5_{name}_{RECV}"
        d.mkdir(parents=True, exist_ok=True)
        (d / "config.toml").write_text(f"# Run 5 regionalization: {name} (scripts/make_regional_params.py)\n" + cfg)
        t = table.copy()
        t.index.name = "cat_id"
        t.insert(0, "kge", np.nan)
        t.to_csv(d / "best_params.csv")
        if log is not None:
            log.to_csv(d / "donors.csv", index=False)
        print(f"{d.name}: {len(t)} receivers" + (f", mean attribute distance {log.dist.mean():.2f}" if log is not None else ""))

    # default: the .ini values
    ini_dir = Path(f"basins/gage-{RECV}_5yr/config/cat_config/CFE")
    cols = None
    rows = {}
    for c in recv.index:
        v = read_ini(ini_dir / f"{c}.ini")
        rows[c] = {f"CFE.{n}": float(v[key]) for n, key in INI.items()}
    default = pd.DataFrame(rows).T
    if not tag:
        write("default_s1", default)

    for s in (1, 2, 3):
        bp = {g: pd.read_csv(a.run3 / f"run3_ref_s{s}_{g}" / "best_params.csv").set_index("cat_id")
              for g in OTHER + [RECV]}
        cols = [c for c in bp[RECV].columns if c != "kge"]
        allp = pd.concat([bp[g][cols] for g in OTHER + [RECV]])
        allp = allp[~allp.index.duplicated()]
        kge = pd.concat([bp[g]["kge"] for g in OTHER + [RECV]])
        kge = kge[~kge.index.duplicated()]

        inside = feats[(feats.gage == RECV) & feats.index.isin(bp[RECV].index)]
        t, lg = pick(recv, inside, Z, allp, a.k, exclude=own)
        write(f"innn{tag}_s{s}", t, lg)
        good = inside[kge.reindex(inside.index) >= kge.reindex(inside.index).quantile(2 / 3)]
        t, lg = pick(recv, good, Z, allp, a.k, exclude=own)
        write(f"ingood{tag}_s{s}", t, lg)
        other = feats[(feats.gage != RECV) & feats.index.isin(allp.index)]
        t, lg = pick(recv, other, Z, allp, a.k)
        write(f"xall{tag}_s{s}", t, lg)
        t, lg = pick(recv, other[other.gage == "10154200"], Z, allp, a.k)
        write(f"xprovo{tag}_s{s}", t, lg)
        if s == 1:
            print("xall donor basins:", lg.donor_gage.str.split(";").explode().value_counts().to_dict())


if __name__ == "__main__":
    main()
