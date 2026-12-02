"""How much of CONUS do our test basins cover? Climate cells (aridity zone x snow regime x seasonality) and
landscape modifiers in a random CONUS catchment sample vs the sweep basins (classify_v2 features).

usage: python scripts/classify_v2_coverage.py --conus <features_conus.csv> --sweep <features_sweep.csv>
           --evidence <dir> --out <md>
"""

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from classify_v2 import CROP, WATERWET, snow_regime, unep  # noqa: E402

ZONE = {"hyper-arid": "arid", "arid": "arid", "semi-arid": "semi-arid", "dry sub-humid": "dry sub-humid",
        "humid": "humid"}


def cells(f, br):
    f = f[f.p_mm.notna()].copy()
    f["zone"] = [ZONE[unep(x)] for x in f.ai]
    f["snow"] = snow_regime(f.fs.to_numpy(), br)
    f["season"] = np.where(f.zone.isin(["humid", "dry sub-humid"]),
                           f.seas.map({"s": "dry summer", "w": "dry winter", "f": "-"}), "-")
    f["cell"] = f.zone + " / " + f.snow + " / " + f.season
    f["cropland"] = f.ivgtyp.isin(CROP)
    f["flat cropland"] = f.cropland & (f.slope <= f.slope_q25_conus)
    f["wetland/water"] = f.ivgtyp.isin(WATERWET)
    f["urban (>=10% impervious)"] = f.impervious >= 10
    f["lake/reservoir"] = f.lakes > 0
    f["barren"] = f.ivgtyp == 19
    return f


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--conus", required=True)
    ap.add_argument("--sweep", required=True)
    ap.add_argument("--evidence", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    br = json.loads((Path(a.evidence) / "evidence.json").read_text())["snow_breaks_camels_frac_snow"]
    c = cells(pd.read_csv(a.conus), br)
    s = cells(pd.read_csv(a.sweep, dtype={"gage": str}), br)
    # a basin "tests" a cell if at least 25% of its area is in it
    share = s.groupby(["gage", "cell"]).area_km2.sum() / s.groupby("gage").area_km2.sum()
    basins_in = share[share >= 0.25].reset_index().groupby("cell").gage.nunique()
    t = pd.DataFrame({"conus_share": c.cell.value_counts(normalize=True),
                      "sweep_catchments": s.cell.value_counts(),
                      "sweep_basins_>=25%": basins_in}).fillna(0).sort_values("conus_share", ascending=False)
    t["conus_share"] = (100 * t.conus_share).round(1)
    t = t.astype({"sweep_catchments": int, "sweep_basins_>=25%": int})
    untested = t[t["sweep_basins_>=25%"] == 0].conus_share.sum()
    mods = ["cropland", "flat cropland", "wetland/water", "urban (>=10% impervious)", "lake/reservoir", "barren"]
    m = pd.DataFrame({"conus_%": [100 * c[k].mean() for k in mods],
                      "sweep_catchments": [int(s[k].sum()) for k in mods],
                      "sweep_basins_>=25%": [int((s.groupby("gage")[k].mean() >= 0.25).sum()) for k in mods]},
                     index=mods).round(1)
    lines = ["# Coverage: CONUS climate and landscape types vs the sweep basins\n",
             f"CONUS: random 2% of hydrofabric v2.2 catchments ({len(c)}); sweep: {s.gage.nunique()} basins, "
             f"{len(s)} catchments. Snow fraction: CONUS on PRISM daily normals, sweep on AORC forcing "
             "(normals undercount snow near 0 C, so CONUS snow shares are a lower bound).\n",
             "## Climate cells (aridity zone / snow regime / precipitation seasonality)\n",
             t.to_markdown(), "",
             f"Share of CONUS catchments in cells no sweep basin tests (>= 25% of a basin's area): {untested:.1f}%\n",
             "## Landscape modifiers\n", m.to_markdown(), ""]
    Path(a.out).write_text("\n".join(lines))
    print("\n".join(lines))


if __name__ == "__main__":
    main()
