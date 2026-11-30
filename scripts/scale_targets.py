"""EXPERIMENTAL (branch budget-scaled-targets): budget-scaled NWM targets, option (b) of 2026-11-25.

Why: NWM's per-catchment targets don't close the water budget where its surface runoff
(qSfcLatRunoff) dominates. NWM routes overland flow on its 250 m terrain grid, so a reach collects
water from a different area than its NHD catchment; the NextGen/NHD geometry itself matches
(Greenbrier: every NWM catchment inside its linked divide, areas within 1%). At Greenbrier the
per-catchment residual P - ET - Q correlates -1.00 with surface-runoff depth.

What: keep each catchment's NWM hydrograph shape and rescale its volume so its budget closes like
the basin's:
    k_i = (P_i - ET_nwm_i - r_basin * P_i) / Q_nwm_i,   r_basin = sum(A (P - ET - Q)) / sum(A P)
over the whole record. Then sum(A k Q) = sum(A Q): the basin's runoff volume is unchanged, only
its split between catchments moves. The targets are no longer pure NWM output, which matters for
parity claims: this is a test, easy to drop (delete the branch and the _budget folder).

Usage (from the repo root; needs check_budget.py's columns in target_check.csv):
    uv run --no-project --with "pandas,numpy" python scripts/scale_targets.py data/nwm/gage-03180500
Writes data/nwm/gage-<id>_budget/: symlinks to every file of the source folder plus
target_scale.csv (cat_id, factor, ...). calibrate.load_target applies the factors when that file is
present, so pointing a config's nwm_dir at the _budget folder switches a run to scaled targets.
"""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("nwm_dir", type=Path)
    ap.add_argument("--clip", type=float, nargs=2, default=(0.05, 20.0), help="bounds on the factor")
    a = ap.parse_args()

    src = a.nwm_dir.resolve()
    tc = pd.read_csv(src / "target_check.csv", index_col=0)
    if "budget_resid_frac" not in tc:
        raise SystemExit("run check_budget.py first")
    t = tc[tc.target_m3s.notna()].copy()
    q = t.precip_mm_yr * (1 - t.budget_resid_frac) - t.nwm_et_mm_yr  # NWM runoff depth, mm/yr
    w = t.area_km2
    r_basin = float(((t.precip_mm_yr - t.nwm_et_mm_yr - q) * w).sum() / (t.precip_mm_yr * w).sum())
    want = t.precip_mm_yr * (1 - r_basin) - t.nwm_et_mm_yr
    k = (want / q).clip(*a.clip)
    out = pd.DataFrame({"factor": k, "nwm_runoff_mm_yr": q, "scaled_runoff_mm_yr": q * k,
                        "precip_mm_yr": t.precip_mm_yr, "nwm_et_mm_yr": t.nwm_et_mm_yr})
    out.index.name = "cat_id"

    dst = src.parent / f"{src.name}_budget"
    dst.mkdir(exist_ok=True)
    for f in src.iterdir():
        link = dst / f.name
        if not link.exists():
            link.symlink_to(f)
    out.round(4).to_csv(dst / "target_scale.csv")
    vol = float((q * k * w).sum() / (q * w).sum())
    print(f"{dst}: basin residual {r_basin:+.1%}; factors p10/p50/p90 "
          f"{np.percentile(k, [10, 50, 90]).round(2)}, min {k.min():.2f} max {k.max():.2f}; "
          f"basin volume ratio {vol:.3f}")


if __name__ == "__main__":
    main()
