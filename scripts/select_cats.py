"""Catchment lists for partial-VPU runs (docs/cfe_rust_plan.md, phase 4): a VPU shard, a HUC, the
area upstream of a feature, or a list, written as a CSV with a cat_id column. fetch_nwm_vpu.py
region --cats, rust/validation/vpu_run.py init --cats and prep_shard.py read it.

Selectors (combine with --vpu to stay inside one VPU):
    --vpu 06            every divide of the VPU (hydrofabric vpuid)
    --huc 0601          divides whose centroid lies in the WBD polygon of that HUC (2-12 digits; the
                        polygon comes from the USGS WBD map service, cached in <out>.wbd.geojson).
                        The hydrofabric has no HUC membership per divide, only HUC12 outlet points.
    --upstream ID       the divide of ID (wb-/cat-/nex-/gage-) and everything upstream of it, traced in
                        the hydrofabric network: a hydrologically closed sub-basin, like ngiab-prep -i
    --cats FILE         an explicit list (cat_id column, or one id per line)
    --sample N          N divides from the selection: a hydrologically closed sample (the
                        smallest upstream areas that add up to about N), seeded by --seed

Usage (repo root):
    uv run --no-project --with "pandas,numpy,shapely" python scripts/select_cats.py <out.csv> \
        [--vpu 06] [--huc 0601 | --upstream wb-123 | --cats ids.csv] [--sample 1500]
"""

import argparse
import json
import sqlite3
import sys
import urllib.parse
import urllib.request
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd

GPKG = Path.home() / ".ngiab" / "hydrofabric" / "v2.2" / "conus_nextgen.gpkg"
WBD = "https://hydro.nationalmap.gov/arcgis/rest/services/wbd/MapServer"
WBD_LAYER = {2: 1, 4: 2, 6: 3, 8: 4, 10: 5, 12: 6}  # HUC digits -> map service layer


def read_list(path: Path) -> list:
    lines = path.read_text().split()
    if lines and ("," in lines[0] or lines[0] == "cat_id"):
        return list(pd.read_csv(path, dtype=str)["cat_id"])
    return lines


def wbd_polygon(huc: str, cache: Path):
    from shapely.geometry import shape
    from shapely.ops import unary_union
    if len(huc) not in WBD_LAYER:
        sys.exit(f"--huc {huc}: need 2, 4, 6, 8, 10 or 12 digits")
    if not cache.exists():
        q = urllib.parse.urlencode({"where": f"huc{len(huc)}='{huc}'", "outFields": f"huc{len(huc)},name",
                                    "returnGeometry": "true", "outSR": "5070", "geometryPrecision": "1",
                                    "f": "geojson"})
        with urllib.request.urlopen(f"{WBD}/{WBD_LAYER[len(huc)]}/query?{q}", timeout=300) as r:
            cache.write_bytes(r.read())
    gj = json.loads(cache.read_text())
    if not gj.get("features"):
        sys.exit(f"WBD has no HUC{len(huc)} {huc}")
    name = gj["features"][0]["properties"].get("name")
    return unary_union([shape(f["geometry"]) for f in gj["features"]]), name


def divide_of(con, fid: str) -> str:
    if fid.startswith("cat-"):
        return fid
    if fid.startswith("gage-"):
        r = con.execute("SELECT id FROM 'flowpath-attributes' WHERE gage = ?", [fid[5:]]).fetchone()
        if not r:
            sys.exit(f"{fid}: no flowpath with that gage")
        fid = r[0]
    if fid.startswith("nex-"):
        r = con.execute("SELECT id FROM network WHERE toid = ? AND id LIKE 'wb-%' LIMIT 1", [fid]).fetchone()
        if not r:
            sys.exit(f"{fid}: nothing flows into it")
        fid = r[0]
    return "cat-" + fid.split("-", 1)[1]


def graph(con, vpu: str | None) -> dict:
    """toid -> [ids flowing into it] (wb -> nex -> wb edges of the network table)."""
    q = "SELECT DISTINCT id, toid FROM network WHERE id IS NOT NULL AND toid IS NOT NULL"
    edges = pd.read_sql(q + (" AND vpuid = ?" if vpu else ""), con, params=[vpu] if vpu else None)
    into = defaultdict(list)
    for i, t in zip(edges.id, edges.toid):
        into[t].append(i)
    return into


def upstream(into: dict, cat: str) -> list:
    """cat and every divide upstream of it."""
    seen, stack = set(), ["wb-" + cat.split("-", 1)[1]]
    while stack:
        x = stack.pop()
        if x in seen:
            continue
        seen.add(x)
        stack += into.get(x, [])
    return sorted("cat-" + x.split("-", 1)[1] for x in seen if x.startswith("wb-"))


def sample(into: dict, cats: list, n: int, seed: int) -> list:
    """Closed sub-basins inside the selection, picked at random, until about n divides."""
    rng = np.random.default_rng(seed)
    pool = set(cats)
    out = set()
    order = rng.permutation(sorted(pool))
    for c in order:
        if len(out) >= n:
            break
        if c in out:
            continue
        up = [u for u in upstream(into, c) if u in pool]
        if len(out) + len(up) <= 1.1 * n:
            out |= set(up)
    return sorted(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out", type=Path)
    ap.add_argument("--gpkg", type=Path, default=GPKG)
    ap.add_argument("--vpu")
    sel = ap.add_mutually_exclusive_group()
    sel.add_argument("--huc")
    sel.add_argument("--upstream")
    sel.add_argument("--cats", type=Path)
    ap.add_argument("--sample", type=int)
    ap.add_argument("--seed", type=int, default=1)
    a = ap.parse_args()
    if not (a.vpu or a.huc or a.upstream or a.cats):
        sys.exit("give --vpu, --huc, --upstream or --cats")
    con = sqlite3.connect(a.gpkg)
    where, params = ("WHERE vpuid = ?", [a.vpu]) if a.vpu else ("", [])
    desc = {"vpu": a.vpu}
    if a.huc:
        from shapely import points
        poly, name = wbd_polygon(a.huc, a.out.with_suffix(".wbd.geojson"))
        bx = poly.bounds
        w = f"{where} {'AND' if where else 'WHERE'} centroid_x BETWEEN ? AND ? AND centroid_y BETWEEN ? AND ?"
        d = pd.read_sql(f"SELECT divide_id, centroid_x, centroid_y FROM 'divide-attributes' {w}", con,
                        params=params + [bx[0], bx[2], bx[1], bx[3]])
        inside = poly.contains(points(d.centroid_x.to_numpy(), d.centroid_y.to_numpy()))
        cats = sorted(d.divide_id[inside])
        desc |= {"huc": a.huc, "huc_name": name}
    elif a.upstream:
        cats = upstream(graph(con, a.vpu), divide_of(con, a.upstream))
        desc |= {"upstream": a.upstream}
    elif a.cats:
        cats = sorted(set(read_list(a.cats)))
        desc |= {"cats": str(a.cats)}
    else:
        cats = sorted(pd.read_sql(f"SELECT divide_id FROM divides {where}", con, params=params).divide_id)
    # keep only divides the hydrofabric has (and in the VPU, if given)
    have = set(pd.read_sql(f"SELECT divide_id FROM divides {where}", con, params=params).divide_id)
    dropped = [c for c in cats if c not in have]
    cats = [c for c in cats if c in have]
    if a.sample:
        cats = sample(graph(con, a.vpu), cats, a.sample, a.seed)
        desc |= {"sample": a.sample, "seed": a.seed}
    con.close()
    if not cats:
        sys.exit("selection is empty")
    a.out.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame({"cat_id": cats}).to_csv(a.out, index=False)
    a.out.with_suffix(".json").write_text(json.dumps({**desc, "n_cats": len(cats), "dropped": len(dropped)}, indent=1))
    print(f"{len(cats)} catchments -> {a.out} ({desc})" + (f"; {len(dropped)} ids not in the hydrofabric/VPU" if dropped else ""))


if __name__ == "__main__":
    main()
