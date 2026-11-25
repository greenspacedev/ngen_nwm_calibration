"""Where the model's ET comes from, per parameter variant, against NWM's ET (option A of the
Noah/CFE ET split, 2026-11-25).

Reruns each variant once with bmi-driver (through compare_noah_swe.py, with extra outputs) and
splits the water budget over a scoring window into:
    noah_loss     P - QINSUR - dSWE - dCMC: canopy evaporation + sublimation, removed before CFE
      noah_ecan   of which Noah's ECAN (evaporation of intercepted water; BMI value is mm per step)
    cfe_et_rain   CFE ET taken straight from the incoming water: sum over steps of min(QINSUR, PET),
                  where PET is CFE's POTENTIAL_ET (after any input_scale multiplier)
    cfe_et_soil   CFE ACTUAL_ET - cfe_et_rain (soil + retention-depth ET)
    q             CFE Q_OUT
    d_storage     change in CFE SOIL_STORAGE + GW_STORAGE
    pet           CFE POTENTIAL_ET
and the NWM side: et_nwm (LDASOUT ET), q_nwm (qSfcLatRunoff + qBucket). All mm over the window,
area-weighted across catchments (flagged targets excluded), plus per-catchment medians of ratios.

Usage (from the repo root):
    uv run --no-project --with "pandas,numpy,xarray,netcdf4,matplotlib" python scripts/diagnose_et.py \
        config/stage2d_totalet_gage-03180500.toml --name et_diag_03180500 \
        --engine-image ngiab-bmidriver-fork:7dd77ad \
        --variant stage2c=runs/stage2c_03180500/best_params.csv ...
Writes runs/<name>/et_budget.csv (per variant x catchment x period) and et_budget_summary.csv.
"""

import sys
import tomllib
from pathlib import Path

import numpy as np
import pandas as pd
import xarray as xr

sys.path.insert(0, str(Path(__file__).resolve().parent))
import compare_noah_swe as cns  # noqa: E402
from calibrate import load_precip, load_target, load_template  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
EXTRA = ["POTENTIAL_ET", "SOIL_STORAGE", "GW_STORAGE", "ECAN", "CMC"]
PERIODS = cns.FLOW_PERIODS


def budget(sim: xr.Dataset, basin: Path, nwm_dir: Path, cats, area: pd.Series, land: xr.Dataset) -> pd.DataFrame:
    rows = []
    for per, (a, b) in PERIODS.items():
        idx = pd.date_range(a, b, freq="h")
        steps = sim.sel(time=idx[1:])  # steps ending in the window, as in calibrate.py
        ends = sim.sel(time=idx[[0, -1]])
        p = load_precip(basin, cats, idx)
        qin = steps["QINSUR"].values * 3.6e6            # m/s -> mm per hourly step
        pet = steps["POTENTIAL_ET"].values * 1000.0     # m per step -> mm
        aet = steps["ACTUAL_ET"].values * 1000.0
        d = lambda v: ends[v].values[-1] - ends[v].values[0]
        obs = load_target(nwm_dir, cats, idx)           # m3/s
        q_nwm = obs[1:].sum(0) * 3600 / (area[cats].to_numpy() * 1e3)
        out = pd.DataFrame({
            "cat_id": cats, "period": per, "p": p,
            "noah_loss": p - qin.sum(0) - d("SNEQV") - d("CMC"),
            "noah_ecan": steps["ECAN"].values.sum(0) if "ECAN" in sim else np.nan,
            "cfe_et_rain": np.minimum(qin, pet).sum(0),
            "cfe_et": aet.sum(0),
            "pet": pet.sum(0),
            "q": steps["Q_OUT"].values.sum(0) * 1000.0,
            "d_storage": (d("SOIL_STORAGE") + d("GW_STORAGE")) * 1000.0,
            "d_swe_cmc": d("SNEQV") + d("CMC"),
            "et_nwm": land["ET_3h"].sel(time=slice(idx[0] + pd.Timedelta("1s"), idx[-1])).sum("time").values,
            "q_nwm": q_nwm,
        })
        out["cfe_et_soil"] = out.cfe_et - out.cfe_et_rain
        out["et_total"] = out.noah_loss + out.cfe_et
        out["residual"] = out.p - out.et_total - out.q - out.d_storage - out.d_swe_cmc  # ~0 if closed
        rows.append(out)
    return pd.concat(rows, ignore_index=True)


def main():
    cns.OUT_VARS = cns.OUT_VARS + [v for v in EXTRA if v not in cns.OUT_VARS]
    cns.main()  # runs the variants and writes <variant>.nc with the extra outputs
    args = sys.argv[1:]
    cfg = tomllib.loads(Path(args[0]).read_text())["run"]
    name = args[args.index("--name") + 1]
    run_dir = ROOT / "runs" / name
    basin, nwm_dir = ROOT / cfg["basin"], ROOT / cfg["nwm_dir"]
    _, area = load_template(basin)
    cats = list(area.index)
    tc = pd.read_csv(nwm_dir / "target_check.csv", index_col=0)
    flagged = set(tc.index[tc["flag"].astype(bool)])
    land = xr.open_dataset(next(nwm_dir.glob("nwm_ldasout_*.nc"))).sel(cat_id=cats)
    variants = ["baseline"] + [v.split("=", 1)[0] for i, v in enumerate(args) if i and args[i - 1] == "--variant"]
    allb = pd.concat([budget(xr.load_dataset(run_dir / f"{v}.nc"), basin, nwm_dir, cats, area, land).assign(variant=v)
                      for v in variants], ignore_index=True)
    allb["flagged"] = allb.cat_id.isin(flagged)
    allb.to_csv(run_dir / "et_budget.csv", index=False)

    ok = allb[~allb.flagged].copy()
    ok["w"] = ok.cat_id.map(area)
    cols = ["p", "noah_loss", "noah_ecan", "cfe_et_rain", "cfe_et_soil", "cfe_et", "et_total", "et_nwm",
            "pet", "q", "q_nwm", "d_storage", "residual"]
    years = {k: (pd.Timestamp(b) - pd.Timestamp(a)).days / 365.25 for k, (a, b) in PERIODS.items()}
    summ = (ok.groupby(["variant", "period"], sort=False)
              .apply(lambda g: pd.Series({c: np.average(g[c], weights=g.w) / years[g.name[1]] for c in cols}),
                     include_groups=False))
    summ["et_total_over_nwm"] = summ.et_total / summ.et_nwm
    summ["q_over_nwm"] = summ.q / summ.q_nwm
    summ.round(3).to_csv(run_dir / "et_budget_summary.csv")
    pd.set_option("display.width", 200)
    print("\narea-weighted mm/yr, flagged targets excluded")
    print(summ.round(2).to_string())


if __name__ == "__main__":
    main()
