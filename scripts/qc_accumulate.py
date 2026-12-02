"""Target QC on a topological basis: do the re-cast targets add up to NWM's own streamflow?

For each NextGen flowpath wb-X, accumulate the mean NWM target (qSfcLatRunoff + qBucket, as the
crosswalk assigns it) of every catchment upstream of X along the NextGen network, and compare it
with NWM's mean `streamflow` at the NWM reach that is X's outlet. Over several years channel
storage is small and NWM channels have no losses outside reservoirs, so the ratio should be near
1 wherever the crosswalk keeps every drop. Drift along the network shows where water is lost
(orphan reaches, boundary mismatches) or double counted. Reservoir evaporation and NWM's
Canadian inflow (reaches upstream of the US hydrofabric) are known causes of ratios < 1.

Also accumulates the same thing over NWM's own network (RouteLink), for the reaches whose
means are given, so the two can be told apart: acc_nwm_inflow / streamflow < 1 at a reach means
NWM's own inflow doesn't explain its streamflow there (missing upstream reaches in the means file,
e.g. Canada).

Inputs: the region gpkg, its crosswalk.csv, and reach_means.csv (feature_id, streamflow,
q_lateral, qSfcLatRunoff, qBucket: record means, m3/s; made on the Mac from flow.zarr).
Output: qc_accumulate.csv (one row per flowpath) and a printed summary.
"""

import argparse
import sqlite3
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from qc_crosswalk import load_routelink, network  # noqa: E402


def topo_order(down: dict):
    """Upstream-first order of the nodes of a forest given node -> downstream node."""
    indeg = defaultdict(int)
    for n, d in down.items():
        if d is not None:
            indeg[d] += 1
    nodes = set(down) | {d for d in down.values() if d is not None}
    stack = [n for n in nodes if indeg[n] == 0]
    order = []
    while stack:
        n = stack.pop()
        order.append(n)
        d = down.get(n)
        if d is not None:
            indeg[d] -= 1
            if indeg[d] == 0:
                stack.append(d)
    return order


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--gpkg", type=Path, required=True)
    ap.add_argument("--crosswalk", type=Path, required=True)
    ap.add_argument("--means", type=Path, required=True)
    ap.add_argument("--routelink", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()

    m = pd.read_csv(a.means).set_index("feature_id")
    m["inflow"] = m.qSfcLatRunoff + m.qBucket
    xw = pd.read_csv(a.crosswalk)
    w = xw.assign(weight=xw.weight if "weight" in xw else 1.0)
    w["inflow"] = w.nwm_feature_id.map(m.inflow) * w.weight
    local = w.groupby("wb_id")["inflow"].sum(min_count=1)
    n_missing = w.groupby("wb_id")["inflow"].apply(lambda s: int(s.isna().sum()))

    ds_wb, div = network(a.gpkg)
    con = sqlite3.connect(a.gpkg)
    fp = pd.read_sql("SELECT id AS wb_id, areasqkm, tot_drainage_areasqkm FROM flowpaths", con).set_index("wb_id")
    con.close()
    down = {wb: (d if isinstance(d, str) else None) for wb, d in ds_wb.items()}
    acc = defaultdict(float)
    acc_area = defaultdict(float)
    for wb in topo_order(down):
        acc[wb] += float(np.nan_to_num(local.get(wb, 0.0)))
        acc_area[wb] += float(fp.areasqkm.get(wb, 0.0) or 0.0)
        d = down.get(wb)
        if d is not None:
            acc[d] += acc[wb]
            acc_area[d] += acc_area[wb]

    # NWM's own accumulation over RouteLink, for reaches with means
    to = load_routelink(a.routelink)
    have = m.index.to_numpy()
    sub = to.reindex(have)
    down_r = {int(c): (int(d) if d in m.index else None) for c, d in sub.items()}
    acc_r = defaultdict(float)
    for c in topo_order(down_r):
        acc_r[c] += float(m.inflow.get(c, 0.0))
        d = down_r.get(c)
        if d is not None:
            acc_r[d] += acc_r[c]

    outlet = xw[xw.is_wb_outlet].drop_duplicates("wb_id").set_index("wb_id")["nwm_feature_id"]
    rows = []
    for wb in fp.index:
        o = outlet.get(wb)
        q = m.streamflow.get(o, np.nan) if o is not None else np.nan
        rows.append({"wb_id": wb, "outlet_comid": o, "acc_target_m3s": acc.get(wb, np.nan),
                     "nwm_streamflow_m3s": q, "acc_nwm_inflow_m3s": acc_r.get(o, np.nan) if o is not None else np.nan,
                     "acc_area_km2": acc_area.get(wb), "tot_drainage_areasqkm": fp.tot_drainage_areasqkm.get(wb),
                     "n_reaches_without_means": n_missing.get(wb, 0)})
    r = pd.DataFrame(rows)
    r["ratio"] = r.acc_target_m3s / r.nwm_streamflow_m3s
    r["ratio_nwm_own"] = r.acc_nwm_inflow_m3s / r.nwm_streamflow_m3s
    a.out.mkdir(parents=True, exist_ok=True)
    r.to_csv(a.out / "qc_accumulate.csv", index=False)

    big = r[r.nwm_streamflow_m3s > 1.0]
    print(f"flowpaths: {len(r)}; with NWM streamflow > 1 m3/s: {len(big)}")
    for col in ("ratio", "ratio_nwm_own"):
        print(col, big[col].quantile([.05, .25, .5, .75, .95]).round(3).to_dict())
    print("ratio outside 0.9-1.1 (Q > 1 m3/s):", int(((big.ratio < 0.9) | (big.ratio > 1.1)).sum()))


if __name__ == "__main__":
    main()
