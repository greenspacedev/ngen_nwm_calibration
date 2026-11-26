"""Run 3 input bundles for the Rust CFE kernel (cfe-calib), derived from a basin's stage-2 bundle
(rust/validation/make_bundle.py on branch cfe-rust, format cfe-bundle-2). No model run needed.

    python scripts/make_variant_bundles.py <src bundle> <out root> [--cluster-size 5]

Writes <out root>/run3_<variant>_<gage>/ for:
    budget    option (b): each catchment's NWM target rescaled so its water budget closes like the
              basin's (k_i from scripts/scale_targets.py on branch budget-scaled-targets, whole record,
              clipped to [0.05, 20]). Basin target volume is unchanged.
    clusters  option (a) prototype: upstream clusters of ~cluster-size catchments (hydrofabric network,
              closed at the first node whose unassigned upstream set reaches the size), each lumped into
              one pseudo-catchment "grp-<outlet>": Noah QINSUR/EVAPOTRANS/SNEQV, NWM ET and precip
              area-weighted, NWM target summed, area summed, CFE .ini of the largest member. One
              parameter set per cluster, which eval_run3.py then gives to every member.
    basin     the whole basin as one lumped cluster (arid test 3: one parameter set per basin).
    swap      same data, calibration window moved to WY2020-21 (held-out becomes WY2018-19; arid
              test 1). Only meta.json changes; the arrays are symlinked.
Also <out root>/clusters_<gage>.csv (cat_id, group, area_km2) for the clusters variant.

Window sums follow make_bundle.py: et_obs_mm over steps k0+1..k1, p_win_mm over k0..k1.
The lumped variants are an approximation of grouped calibration: CFE on area-mean inputs is not
the sum of CFE run per member (nonlinear), which eval_run3.py measures by rerunning members.
"""
import argparse
import json
import shutil
import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path.cwd()
SWAP = ("2019-10-01 00:00:00", "2021-09-30 23:00:00")


def load(src: Path):
    m = json.loads((src / "meta.json").read_text())
    n, nc = m["n_steps"], len(m["catchments"])
    noah = np.fromfile(src / "noah.f64", "<f8").reshape(nc, 3, n)
    ser = np.fromfile(src / "series.f64", "<f8").reshape(nc, 3, n)
    return m, noah, ser


def write(out: Path, m: dict, noah=None, ser=None, src: Path = None):
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    for name, arr in (("noah.f64", noah), ("series.f64", ser)):
        if arr is None:
            (out / name).symlink_to((src / name).resolve())
        else:
            (out / name).write_bytes(np.ascontiguousarray(arr, dtype="<f8").tobytes())
    (out / "meta.json").write_text(json.dumps(m, indent=1))


def window_sums(m, ser):
    k0, k1 = m["k0"], m["k1"]
    for i, c in enumerate(m["catchments"]):
        c["et_obs_mm"] = repr(float(ser[i, 1, k0 + 1:k1 + 1].sum()))
        c["p_win_mm"] = repr(float(ser[i, 2, k0:k1 + 1].sum()))


def budget_factors(nwm_dir: Path, cats) -> np.ndarray:
    """scale_targets.py (branch budget-scaled-targets), whole record."""
    t = pd.read_csv(nwm_dir / "target_check.csv", index_col=0)
    t = t[t.target_m3s.notna()]
    q = t.precip_mm_yr * (1 - t.budget_resid_frac) - t.nwm_et_mm_yr
    w = t.area_km2
    r = float(((t.precip_mm_yr - t.nwm_et_mm_yr - q) * w).sum() / (t.precip_mm_yr * w).sum())
    k = ((t.precip_mm_yr * (1 - r) - t.nwm_et_mm_yr) / q).clip(0.05, 20.0)
    return k.reindex(cats).fillna(1.0).to_numpy()


def clusters(basin: Path, cats, area: dict, size: int) -> dict:
    """{cat: group outlet cat}: post-order walk, close a cluster at the first node whose
    unassigned upstream set (itself included) reaches `size`; a remainder at an outlet smaller
    than size // 2 joins the cluster of one of its upstream neighbours."""
    gpkg = next((basin / "config").glob("*.gpkg"))
    con = sqlite3.connect(gpkg)
    to_nex = dict(con.execute("select divide_id, toid from divides"))
    nex_to = dict(con.execute("select id, toid from nexus"))
    down = {}
    for c in cats:
        wb = nex_to.get(to_nex.get(c))
        d = f"cat-{wb.split('-')[1]}" if wb and wb.startswith("wb-") else None
        down[c] = d if d in area else None
    ups = {c: [] for c in cats}
    for c, d in down.items():
        if d:
            ups[d].append(c)
    group, closed_at = {}, {}

    def walk(c):  # returns the unassigned set at c (iterative-safe for these small basins)
        pend = [c]
        for u in ups[c]:
            pend += walk(u)
        if len(pend) >= size:
            for x in pend:
                group[x] = c
            closed_at[c] = True
            return []
        return pend

    import sys
    sys.setrecursionlimit(10000)
    for c in cats:
        if down[c] is None:
            rest = walk(c)
            if rest:
                nb = next((group[u] for x in rest for u in ups[x] if u in group), None)
                tgt = nb if (nb and len(rest) < max(2, size // 2)) else c
                for x in rest:
                    group[x] = tgt
    return group


def lump(m, noah, ser, group: dict, label: str):
    cats = [c["id"] for c in m["catchments"]]
    area = np.array([float(c["area_km2"]) for c in m["catchments"]])
    gids = sorted(set(group.values()), key=lambda g: cats.index(g) if g in cats else -1)
    new_c, nn, ns = [], [], []
    for g in gids:
        ix = [i for i, c in enumerate(cats) if group[c] == g]
        w = area[ix] / area[ix].sum()
        big = ix[int(np.argmax(area[ix]))]
        nn.append(np.tensordot(w, noah[ix], axes=1))
        s = np.tensordot(w, ser[ix], axes=1)
        s[0] = ser[ix, 0].sum(0)  # target: summed m3/s (NaN if any member is missing)
        ns.append(s)
        new_c.append({"id": f"grp-{g}", "area_km2": repr(float(area[ix].sum())), "et_obs_mm": "0", "p_win_mm": "0",
                      "ini": m["catchments"][big]["ini"]})
    m2 = dict(m, catchments=new_c, variant=label)
    ns = np.stack(ns)
    window_sums(m2, ns)
    return m2, np.stack(nn), ns


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("src", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--cluster-size", type=int, default=5)
    ap.add_argument("--prefix", default="run3_", help="bundle name prefix (run 4: run4_)")
    ap.add_argument("--variants", default="budget,clusters,basin,swap")
    a = ap.parse_args()
    want = a.variants.split(",")
    P = a.prefix
    m, noah, ser = load(a.src)
    gage = m["basin"].split("gage-")[1].split("_")[0]
    basin = ROOT / m["basin"]
    cats = [c["id"] for c in m["catchments"]]
    area = {c["id"]: float(c["area_km2"]) for c in m["catchments"]}

    # budget (factors from the 5-yr record's target_check.csv: data/nwm/gage-<id>)
    k = budget_factors(ROOT / "data" / "nwm" / f"gage-{gage}", cats)
    s2 = ser.copy()
    s2[:, 0] *= k[:, None]
    if "budget" in want:
        write(a.out / f"{P}budget_{gage}", dict(m, variant="budget", budget_factors=dict(zip(cats, k.round(4).tolist()))),
              ser=s2, src=a.src)
    vol = float((ser[:, 0] * k[:, None]).sum() / ser[:, 0].sum()) if np.isfinite(ser[:, 0]).all() else float("nan")
    print(f"{gage} budget: factors p10/p50/p90 {np.percentile(k, [10, 50, 90]).round(2)}, target volume x{vol:.3f}")

    # clusters
    g = clusters(basin, cats, area, a.cluster_size)
    pd.DataFrame({"cat_id": cats, "group": [f"grp-{g[c]}" for c in cats], "area_km2": [area[c] for c in cats]}) \
        .to_csv(a.out / f"clusters_{gage}.csv", index=False)
    sizes = pd.Series(g).value_counts()
    m2, n2, s2 = lump(m, noah, ser, g, "clusters")
    if "clusters" in want:
        write(a.out / f"{P}clusters_{gage}", m2, n2, s2)
    print(f"{gage} clusters: {len(cats)} catchments -> {len(sizes)} clusters, size min/median/max "
          f"{sizes.min()}/{int(sizes.median())}/{sizes.max()}")

    if "basin" in want:
        basin_variant(a.out / f"{P}basin_{gage}", m, noah, ser, cats, gage)
    if "swap" in want:
        swap_variant(a.out / f"{P}swap_{gage}", m, ser, gage, a.src)


def basin_variant(out, m, noah, ser, cats, gage):
    m3, n3, s3 = lump(m, noah, ser, {c: "basin" for c in cats}, "basin")
    m3["catchments"][0]["id"] = f"grp-basin-{gage}"
    write(out, m3, n3, s3)


def swap_variant(out, m, ser, gage, src):
    t0 = pd.Timestamp(m["start_time"])
    m4 = json.loads(json.dumps(m))
    m4.update(variant="swap", score_start=SWAP[0], score_end=SWAP[1],
              k0=int((pd.Timestamp(SWAP[0]) - t0) / pd.Timedelta("1h")),
              k1=int((pd.Timestamp(SWAP[1]) - t0) / pd.Timedelta("1h")))
    if m4["k1"] >= m["n_steps"] or np.isnan(ser[:, 0, m4["k0"]:m4["k1"] + 1]).any():
        raise SystemExit(f"{gage}: swap window not covered by the bundle")
    window_sums(m4, ser)
    write(out, m4, src=src)
    print(f"{gage} swap: window {SWAP[0]} .. {SWAP[1]} (steps {m4['k0']}..{m4['k1']})")


if __name__ == "__main__":
    main()
