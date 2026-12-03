"""Coverage check of the CONUS orphan homes table (D1.4, docs/layers/L1_target.md).

For every orphan NWM reach (results/target_qc/conus/qc_orphans.csv) checks that ngencal's homes table
(ngencal/data/orphan_homes.csv.gz, from scripts/absorb_orphans.py homes) gives it a real NextGen catchment,
how it was homed (inside a divide, or by the flowpath it drains into), and whether the home sits where the
water enters the NextGen network:
    same        home is the catchment of the flowpath the orphan drains into
    upstream    home drains (through the NextGen network) into that flowpath: water enters at or above it
    downstream  home is below the entry flowpath: catchments between entry and home miss the water
    elsewhere   home and entry are not on one path
Water is NWM mean qSfcLatRunoff + qBucket (conus/orphan_means.csv).

    python scripts/orphan_coverage.py <conus_nextgen.gpkg> <out dir>
"""

import sys
from pathlib import Path

import pandas as pd
import pyogrio

ROOT = Path(__file__).resolve().parents[1]
QC = ROOT / "results/target_qc/conus"
MM_YR = 31536.0  # m3/s over 1 km2 -> mm/yr


def downstream_map(gpkg) -> dict:
    """wb -> next wb (via its nexus)."""
    fp = pyogrio.read_dataframe(gpkg, layer="flowpaths", columns=["id", "toid"], read_geometry=False)
    nx = pyogrio.read_dataframe(gpkg, layer="nexus", columns=["id", "toid"], read_geometry=False)
    nx_to = dict(zip(nx.id, nx.toid))
    return {w: nx_to.get(t, t) for w, t in zip(fp.id, fp.toid)}


def path_down(wb, nxt, limit=100000) -> list:
    out = []
    while isinstance(wb, str) and wb.startswith("wb-") and len(out) < limit:
        out.append(wb)
        wb = nxt.get(wb)
    return out


def relation(home_wb, entry_wb, nxt, cache) -> str:
    if home_wb == entry_wb:
        return "same"
    for a, b, lab in ((home_wb, entry_wb, "upstream"), (entry_wb, home_wb, "downstream")):
        if a not in cache:
            cache[a] = set(path_down(a, nxt))
        if b in cache[a]:
            return lab
    return "elsewhere"


def main():
    gpkg, out = sys.argv[1], Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    orph = pd.read_csv(QC / "qc_orphans.csv").drop_duplicates("comid")
    homes = pd.read_csv(ROOT / "ngencal/data/orphan_homes.csv.gz")
    q = pd.read_csv(QC / "orphan_means.csv").rename(columns={"feature_id": "comid"})
    q["q"] = q.qSfcLatRunoff + q.qBucket
    div = pyogrio.read_dataframe(gpkg, layer="divides", columns=["divide_id", "areasqkm", "vpuid", "has_flowline"],
                                 read_geometry=False)
    nxt = downstream_map(gpkg)

    d = orph.merge(homes, on="comid", how="left").merge(q[["comid", "q"]], on="comid", how="left")
    d["q"] = d.q.fillna(0.0)
    d = d.merge(div.rename(columns={"divide_id": "cat_id", "areasqkm": "home_km2", "vpuid": "home_vpu"}),
                on="cat_id", how="left")
    d["homed"] = d.cat_id.notna()
    d["home_exists"] = d.home_km2.notna()
    d["home_wb"] = d.cat_id.str.replace("cat-", "wb-", regex=False)
    cache = {}
    d["relation"] = [relation(h, e, nxt, cache) if isinstance(h, str) and isinstance(e, str) else "none"
                     for h, e in zip(d.home_wb, d.enters_wb)]
    d["giant_home"] = d.home_km2 > 1000
    d.to_csv(out / "orphan_coverage.csv.gz", index=False)  # 2 MB, not committed

    tq = d.q.sum()
    lines = [f"orphans {len(d)}, water {tq:.1f} m3/s (mean qSfcLatRunoff + qBucket)",
             f"homed {d.homed.sum()} ({d[d.homed].q.sum() / tq:.1%} of water); home is a real divide: "
             f"{d.home_exists.sum()}",
             "", "how homed (count, share of water):"]
    for k, g in d.groupby(d.how.fillna("unhomed")):
        lines.append(f"  {k:12s} {len(g):7d}  {g.q.sum() / tq:6.1%}")
    lines += ["", "home vs where the water enters NextGen (count, share of water):"]
    for k, g in d.groupby("relation"):
        lines.append(f"  {k:12s} {len(g):7d}  {g.q.sum() / tq:6.1%}")
    lines += ["", f"homed in a giant divide (>1000 km2): {d.giant_home.sum()} reaches, "
              f"{d[d.giant_home].q.sum() / tq:.1%} of water"]
    lines.append(f"homes without a flowline: {(d.has_flowline == False).sum()}")  # noqa: E712

    # per home catchment: absorbed depth
    h = d[d.home_exists].groupby("cat_id").agg(n=("comid", "size"), q=("q", "sum"), km2=("home_km2", "first"),
                                               vpu=("home_vpu", "first"), giant=("giant_home", "first"))
    h["absorbed_mm_yr"] = h.q * MM_YR / h.km2
    h[h.q > 0.01].sort_values("q", ascending=False).to_csv(out / "orphan_homes_summary.csv")
    lines += ["", f"home catchments {len(h)}; absorbed depth mm/yr: median {h.absorbed_mm_yr.median():.0f}, "
              f"p95 {h.absorbed_mm_yr.quantile(.95):.0f}, max {h.absorbed_mm_yr.max():.0f}",
              f"homes absorbing > 1000 mm/yr: {(h.absorbed_mm_yr > 1000).sum()} "
              f"({h[h.absorbed_mm_yr > 1000].q.sum() / tq:.1%} of water)",
              f"homes absorbing > 3000 mm/yr: {(h.absorbed_mm_yr > 3000).sum()} "
              f"({h[h.absorbed_mm_yr > 3000].q.sum() / tq:.1%} of water)",
              ]
    hi = d[d.home_exists & (d.how == "inside")].groupby("cat_id").agg(q=("q", "sum"), km2=("home_km2", "first"))
    hi = hi[hi.q > 0.01]
    hi["mm"] = hi.q * MM_YR / hi.km2
    lines += ["", f"inside homes only (what absorb_orphans.apply adds, D1.4): {len(hi)} catchments get > 0.01 m3/s, "
              f"{hi.q.sum() / tq:.1%} of water; absorbed depth mm/yr median {hi.mm.median():.0f}, "
              f"p90 {hi.mm.quantile(.9):.0f}, p99 {hi.mm.quantile(.99):.0f}, max {hi.mm.max():.0f}",
              "", "top 15 homes by water:", h.sort_values("q", ascending=False).head(15).round(1).to_string()]

    v = d.groupby(d.home_vpu.fillna("none")).apply(lambda g: pd.Series({
        "orphans": len(g), "q_m3s": g.q.sum(), "inside_%": 100 * (g.how == "inside").mean(),
        "same_or_up_%water": 100 * g[g.relation.isin(["same", "upstream"])].q.sum() / max(g.q.sum(), 1e-9),
        "down_%water": 100 * g[g.relation == "downstream"].q.sum() / max(g.q.sum(), 1e-9),
        "elsewhere_%water": 100 * g[g.relation == "elsewhere"].q.sum() / max(g.q.sum(), 1e-9),
        "giant_%water": 100 * g[g.giant_home == True].q.sum() / max(g.q.sum(), 1e-9)}),  # noqa: E712
        include_groups=False).sort_values("q_m3s", ascending=False)
    v.round(1).to_csv(out / "by_vpu.csv")
    lines += ["", "by home VPU:", v.round(1).to_string()]
    text = "\n".join(lines)
    (out / "summary.txt").write_text(text + "\n")
    print(text)


if __name__ == "__main__":
    main()
