"""EXPERIMENTAL: NWM flow targets corrected for NWM's map-projection area loss (k^2).

Why (docs/target_qc_findings.md section 6): on its Lambert conformal grid WRF-Hydro gives every land
and routing cell its nominal area dx*dy (get_dxdy_mp), so the volume NWM puts in its buckets and
channels is k^2 times the water its land model makes (k = map scale factor; k^2 = 0.93-1.05 over
CONUS, 0.952 area-weighted). NWM's ET and SWE (depths) are unaffected, so its flow and ET targets
disagree by 1 - k^2 of the runoff.
What: factor 1/k^2 per catchment, k^2 at the catchment centroid (from land_weights.csv cell centres
weighted by overlap), applied to qSfcLatRunoff + qBucket by calibrate.load_target.

Usage: python scripts/k2_targets.py <nwm_dir>
Writes <nwm_dir>_k2/: symlinks to every file of nwm_dir plus target_scale.csv (cat_id, factor, lat, k2).
"""

import sys
from pathlib import Path

import pandas as pd
from pyproj import Proj

# NWM land/routing grid (WRF-Hydro LCC on a 6,370 km sphere)
NWM_LCC = "+proj=lcc +lat_1=30 +lat_2=60 +lat_0=40 +lon_0=-97 +a=6370000 +b=6370000 +units=m +no_defs"


def k2_per_catchment(land_weights: Path) -> pd.DataFrame:
    lw = pd.read_csv(land_weights)
    lw = lw.assign(wx=lw.x * lw.frac_of_cat, wy=lw.y * lw.frac_of_cat)
    g = lw.groupby("cat_id")[["wx", "wy", "frac_of_cat"]].sum()
    p = Proj(NWM_LCC)
    lon, lat = p(g.wx / g.frac_of_cat, g.wy / g.frac_of_cat, inverse=True)
    k2 = p.get_factors(lon, lat).areal_scale
    return pd.DataFrame({"factor": 1 / k2, "lat": lat, "k2": k2}, index=g.index.rename("cat_id"))


def main():
    src = Path(sys.argv[1]).resolve()
    out = k2_per_catchment(src / "land_weights.csv")
    dst = src.parent / f"{src.name}_k2"
    dst.mkdir(exist_ok=True)
    for f in src.iterdir():
        link = dst / f.name
        if not link.exists():
            link.symlink_to(f)
    out.round(5).to_csv(dst / "target_scale.csv")
    print(f"{dst}: k2 {out.k2.min():.4f}-{out.k2.max():.4f}, factor median {out.factor.median():.4f}")


if __name__ == "__main__":
    main()
