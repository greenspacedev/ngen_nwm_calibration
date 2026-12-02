"""Target QC: does the NWM -> NextGen crosswalk hold up by topology and by contributing area?

The flow target for cat-X is NWM inflow (qSfcLatRunoff + qBucket) summed over the NWM reaches
(COMIDs) whose hf_id the hydrofabric's network table puts on flowpath wb-X (fetch_nwm.crosswalk_from).
That mapping is by ID only. This script checks it against NWM's own network (RouteLink) and, when
given the reference fabric, against NHDPlus catchment areas.

Topology, per flowpath (RouteLink `to` = the reach each COMID drains to):
    n_comids      NWM reaches mapped to the flowpath
    n_chains      connected pieces they form (1 expected)
    n_exits       mapped reaches draining outside the flowpath's own set (1 expected)
    exit_to       where the exits go: 'ds' (into the downstream flowpath's reaches; or the network
                  end when there is no downstream flowpath), 'other' (a reach mapped to some other
                  flowpath), 'unmapped' (a reach in no flowpath), 'end' (to = 0 where a downstream
                  flowpath exists)
    n_orphan_in   NWM reaches in no flowpath that drain (through other such reaches) into this
                  flowpath's reaches. Their inflow is in NWM but in no NextGen target.
    topo_ok       n_chains == 1 and n_exits == 1 and exit_to == 'ds'

Area, per catchment (needs --reference, the hydrofabric v2.2 reference fabric gpkg):
    nwm_area_km2      sum over mapped COMIDs of NHDPlus catchment area x crosswalk weight
    area_ratio        NextGen divide area / nwm_area_km2 (1 expected)
    orphan_area_km2   NHDPlus area of the orphan reaches draining into it
    tot_da_ratio      NextGen tot_drainage_areasqkm / NHDPlus total drainage area at the outlet COMID

Outputs in --out: qc_catchments.csv (one row per catchment), qc_orphans.csv (one row per orphan
reach, with the catchment it drains into), qc_summary.json.

Usage (from the repo root):
    uv run --no-project --with "pandas,numpy,netcdf4,xarray" python scripts/qc_crosswalk.py \
        --gpkg basins/gage-03180500_5yr/config/gage-03180500_5yr_subset.gpkg \
        --routelink <RouteLink_CONUS.nc> [--reference data/reference/conus_reference.gpkg] \
        [--crosswalk data/nwm/gage-03180500/crosswalk.csv] [--target-check .../target_check.csv] \
        --out results/target_qc/gage-03180500
"""

import argparse
import json
import sqlite3
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fetch_nwm import build_crosswalk  # noqa: E402


def load_routelink(path: Path) -> pd.Series:
    """COMID -> downstream COMID (0 at a network end), from NWM's RouteLink."""
    import xarray as xr
    rl = xr.open_dataset(path)
    return pd.Series(rl["to"].values.astype("int64"), index=rl["link"].values.astype("int64"))


def network(gpkg: Path):
    con = sqlite3.connect(gpkg)
    net = pd.read_sql("SELECT id, toid, divide_id, hf_id FROM network", con)
    div = pd.read_sql("SELECT divide_id, id AS wb_id, areasqkm, tot_drainage_areasqkm, has_flowline "
                      "FROM divides", con)
    con.close()
    nex_to = net[net.id.str.startswith("nex")].drop_duplicates("id").set_index("id")["toid"]
    wb_to = net[net.id.str.startswith("wb-")].drop_duplicates("id").set_index("id")["toid"]
    ds_wb = wb_to.map(nex_to)  # wb -> nex -> wb (NaN at the network end)
    return ds_wb, div


def topology(xw: pd.DataFrame, to: pd.Series, ds_wb: pd.Series):
    comids = xw.groupby("wb_id")["nwm_feature_id"].apply(lambda s: set(s.astype("int64")))
    owner = defaultdict(set)
    for wb, cs in comids.items():
        for c in cs:
            owner[c].add(wb)
    mapped = set(owner)

    # orphans: walk upstream from every mapped reach through reaches mapped to no flowpath
    up = defaultdict(list)
    t = to[to > 0]
    for c, d in zip(t.index.to_numpy(), t.to_numpy()):
        up[d].append(c)
    orphan_rows = []
    for c in mapped:
        stack = [u for u in up.get(c, []) if u not in mapped]
        while stack:
            u = stack.pop()
            orphan_rows.append((u, c))
            stack.extend(v for v in up.get(u, []) if v not in mapped)
    orphans = pd.DataFrame(orphan_rows, columns=["comid", "enters_comid"]).drop_duplicates("comid")
    # the flowpath an orphan enters (a shared reach: its most downstream owner is arbitrary; take any)
    orphans["enters_wb"] = orphans.enters_comid.map(lambda c: sorted(owner[c])[0])

    rows = []
    for wb, cs in comids.items():
        missing = [c for c in cs if c not in to.index]
        # chains: union-find over edges inside the set
        parent = {c: c for c in cs}

        def find(c):
            while parent[c] != c:
                parent[c] = parent[parent[c]]
                c = parent[c]
            return c
        exits = []
        for c in cs:
            d = int(to.get(c, -1))
            if d in cs:
                parent[find(c)] = find(d)
            else:
                exits.append(d)
        n_chains = len({find(c) for c in cs})
        dsw = ds_wb.get(wb)
        ds_set = comids.get(dsw, set()) if isinstance(dsw, str) else set()
        kinds = set()
        for d in exits:
            if d == -1:
                kinds.add("not_in_routelink")
            elif d == 0:
                kinds.add("ds" if not isinstance(dsw, str) or dsw not in comids.index else "end")
            elif d in ds_set or (not isinstance(dsw, str) and d not in mapped):
                kinds.add("ds")  # region outlet: draining out of the region is expected
            elif d in mapped:
                # NWM joins another flowpath before NextGen's nexus. Count NextGen steps until the
                # two downstream paths meet: 1 = sibling (the confluence moved within one
                # flowpath), larger = the networks disagree further down
                k = converge_steps(wb, sorted(owner[d])[0], ds_wb)
                kinds.add(f"converge{k}" if k is not None else "other")
            else:
                kinds.add("unmapped")
        rows.append({"wb_id": wb, "n_comids": len(cs), "n_not_in_routelink": len(missing),
                     "n_chains": n_chains, "n_exits": len(exits),
                     "exit_to": ";".join(sorted(kinds)), "ds_wb": dsw})
    topo = pd.DataFrame(rows)
    n_orph = orphans.groupby("enters_wb").size()
    topo["n_orphan_in"] = topo.wb_id.map(n_orph).fillna(0).astype(int)
    topo["topo_ok"] = (topo.n_chains == 1) & (topo.n_exits == 1) & (topo.exit_to == "ds")
    # exits that rejoin NextGen's path within one step: only the confluence point moved
    topo["topo_ok_loose"] = (topo.n_chains == 1) & (topo.n_exits == 1) & topo.exit_to.isin(["ds", "converge1"])
    return topo, orphans


def converge_steps(wb: str, other: str, ds_wb: pd.Series, max_steps: int = 10):
    """NextGen steps from wb's downstream flowpath until it meets `other`'s downstream path
    (`other` itself counts as reached at 0 steps from it); None if they don't meet in max_steps."""
    seen = {}
    w, i = other, 0
    while isinstance(w, str) and i <= max_steps:
        seen.setdefault(w, i)
        w, i = ds_wb.get(w), i + 1
    w, i = ds_wb.get(wb), 1
    while isinstance(w, str) and i <= max_steps:
        if w in seen:
            return i
        w, i = ds_wb.get(w), i + 1
    return None


def reference_areas(ref: Path, comids) -> pd.DataFrame:
    """NHDPlus catchment area and total drainage area per COMID from the hydrofabric v2.2
    reference fabric (conus_reference.gpkg; its flowpath id is the COMID)."""
    con = sqlite3.connect(ref)
    comids = sorted({int(c) for c in comids})
    q = 'SELECT CAST(id AS INTEGER) AS comid, areasqkm AS area_km2, totdasqkm AS tot_da_km2 FROM flowpaths'
    if len(comids) > 100_000:  # a whole-CONUS run: read the table once
        df = pd.read_sql(q, con)
        df = df[df.comid.isin(comids)]
    else:
        parts = [pd.read_sql(q + f" WHERE id IN ({','.join(map(str, comids[i:i + 20000]))})", con)
                 for i in range(0, len(comids), 20000)]
        df = pd.concat(parts) if parts else pd.DataFrame(columns=["comid", "area_km2", "tot_da_km2"])
    con.close()
    return df.drop_duplicates("comid").set_index("comid")


# reference-fabric layers for scripts/build_map_data.py: (layer, COMID column)
REF_FLOWLINES = ("flowpaths", "id")
REF_CATCHMENTS = ("divides", "divide_id")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--gpkg", type=Path, required=True)
    ap.add_argument("--routelink", type=Path, required=True)
    ap.add_argument("--reference", type=Path)
    ap.add_argument("--crosswalk", type=Path, help="default: rebuilt from --gpkg")
    ap.add_argument("--target-check", type=Path, help="target_check.csv / catchments.csv to join flags")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)

    xw = pd.read_csv(a.crosswalk) if a.crosswalk else build_crosswalk(a.gpkg)
    to = load_routelink(a.routelink)
    ds_wb, div = network(a.gpkg)
    topo, orphans = topology(xw, to, ds_wb)

    cat = div.merge(topo, on="wb_id", how="left")
    cat["has_target"] = cat.n_comids.notna()
    if a.reference:
        allc = set(xw.nwm_feature_id.astype("int64")) | set(orphans.comid)
        ref = reference_areas(a.reference, allc)
        w = xw.assign(area=xw.nwm_feature_id.map(ref["area_km2"]) * xw.get("weight", 1.0))
        cat["nwm_area_km2"] = cat.divide_id.map(w.groupby("cat_id")["area"].sum(min_count=1))
        cat["area_ratio"] = cat.areasqkm / cat.nwm_area_km2
        orphans["area_km2"] = orphans.comid.map(ref["area_km2"])
        oa = orphans.groupby("enters_wb")["area_km2"].sum()
        cat["orphan_area_km2"] = cat.wb_id.map(oa).fillna(0.0)
        outlet = xw[xw.is_wb_outlet].drop_duplicates("cat_id").set_index("cat_id")["nwm_feature_id"]
        cat["nwm_tot_da_km2"] = cat.divide_id.map(outlet.map(ref["tot_da_km2"]))
        cat["tot_da_ratio"] = cat.tot_drainage_areasqkm / cat.nwm_tot_da_km2
    if a.target_check:
        tc = pd.read_csv(a.target_check)
        key = "divide_id" if "divide_id" in tc else "cat_id"
        keep = [c for c in ["flag", "flag_budget", "runoff_mm_yr", "precip_mm_yr", "budget_resid_frac",
                            "class"] if c in tc]
        cat = cat.merge(tc[[key] + keep].rename(columns={key: "divide_id"}), on="divide_id", how="left")

    cat.to_csv(a.out / "qc_catchments.csv", index=False)
    orphans.to_csv(a.out / "qc_orphans.csv", index=False)
    t = cat[cat.has_target]
    s = {
        "catchments": int(len(cat)), "with_target": int(t.shape[0]),
        "no_flowline": int((cat.has_flowline == 0).sum()),
        "nwm_reaches_mapped": int(xw.nwm_feature_id.nunique()),
        "topo_ok": int(t.topo_ok.sum()), "topo_ok_loose": int(t.topo_ok_loose.sum()),
        "multi_chain": int((t.n_chains > 1).sum()), "multi_exit": int((t.n_exits > 1).sum()),
        "exit_to": t.exit_to.value_counts().to_dict(),
        "orphan_reaches": int(len(orphans)), "cats_with_orphans": int((t.n_orphan_in > 0).sum()),
    }
    if "area_ratio" in cat:
        r = t.area_ratio.dropna()
        s["area_ratio_quantiles"] = r.quantile([.05, .25, .5, .75, .95]).round(3).to_dict()
        s["area_ratio_outside_0.8_1.25"] = int(((r < 0.8) | (r > 1.25)).sum())
        s["orphan_area_km2"] = round(float(orphans.area_km2.sum()), 1)
        s["divide_area_km2"] = round(float(cat.areasqkm.sum()), 1)
    if "flag" in cat:
        f = t.dropna(subset=["flag"])
        s["flag_rate_topo_ok"] = round(float(f[f.topo_ok].flag.mean()), 3)
        s["flag_rate_topo_bad"] = round(float(f[~f.topo_ok.astype(bool)].flag.mean()), 3)
    (a.out / "qc_summary.json").write_text(json.dumps(s, indent=2, default=str))
    print(json.dumps(s, indent=2, default=str))


if __name__ == "__main__":
    main()
