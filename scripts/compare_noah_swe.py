"""Noah-OWP snow (and CFE ET) vs the NWM land-model targets from fetch_nwm_land.py.

Runs the basin once per parameter variant with bmi-driver, writing Noah's SNEQV/ACSNOM/SNOWH/
QINSUR/EVAPOTRANS and CFE's ACTUAL_ET/Q_OUT, then scores each catchment against NWM LDASOUT.

Usage (from the repo root):
    uv run --no-project --with "pandas,numpy,xarray,netcdf4,matplotlib" python scripts/compare_noah_swe.py \
        config/calib15bd_gage-10154200.toml --name noah_swe_10154200 \
        [--variant calib15=runs/calib15_10154200/best_params.csv ...]

Variants: "baseline" (the uncalibrated model's own values, as calibrate.py iteration 0) is always
run; each --variant NAME=best_params.csv adds one. Writes to runs/<name>/:
    <variant>.nc        simulated outputs (time, cat_id), hourly
    metrics.csv         one row per (variant, catchment)
    summary.csv         basin medians per variant
    swe.png             basin-mean SWE: NWM vs each variant, plus per-catchment peak scatter

Metrics, all at NWM's 3-hourly valid times (Noah's hourly output sampled there; the output time
convention matches NWM's, see the CHRTOUT lag check in the project notes):
    swe_kge         KGE of SWE over the whole record
    peak_ratio      median over water years of Noah peak / NWM peak (WYs with NWM peak >= 10 mm)
    meltout_days    median over those WYs of Noah melt-out minus NWM melt-out (days; + = Noah later).
                    Melt-out = first time after the WY's NWM peak when SWE < max(5 mm, 5% of that peak)
    snow_days_diff  mean per WY of Noah minus NWM days with SWE > 5 mm
    melt_ratio      Noah total melt (sum of BMI ACSNOM, which is per step) / NWM total melt
    et_cfe_mm_yr, et_nwm_mm_yr   CFE ACTUAL_ET vs NWM ET (NWM ET is actual ET; Noah's EVAPOTRANS
                    is PET in NGIAB's option set, reported as pet_noah_mm_yr)
"""

import argparse
import shutil
import sys
import tomllib
from pathlib import Path

import numpy as np
import pandas as pd
import xarray as xr

sys.path.insert(0, str(Path(__file__).resolve().parent))
from calibrate import (ROOT, ParamSpace, initial_values, load_fixed, load_target,  # noqa: E402
                       load_template, run_model, write_realization)

OUT_VARS = ["Q_OUT", "SNEQV", "SNOWH", "ACSNOM", "QINSUR", "EVAPOTRANS", "ACTUAL_ET"]
SNOW_MM = 5.0


def read_outputs(work: Path, cats) -> xr.Dataset:
    frames = {}
    for c in cats:
        d = pd.read_csv(work / "outputs" / "bmi-driver" / f"{c}.csv", parse_dates=["Time"]).set_index("Time")
        frames[c] = d
    data = {v: (("time", "cat_id"), np.column_stack([frames[c][v].to_numpy() for c in cats]))
            for v in OUT_VARS if v in frames[cats[0]]}
    return xr.Dataset(data, coords={"time": frames[cats[0]].index.values, "cat_id": cats})


def kge(s, o):
    ok = np.isfinite(s) & np.isfinite(o)
    s, o = s[ok], o[ok]
    if o.std() == 0 or s.std() == 0:
        return np.nan
    r = np.corrcoef(s, o)[0, 1]
    return 1 - np.sqrt((r - 1) ** 2 + (s.std() / o.std() - 1) ** 2 + (s.mean() / o.mean() - 1) ** 2)


def meltout(swe: pd.Series, after, peak):
    thr = max(SNOW_MM, 0.05 * peak)
    below = swe[(swe.index > after) & (swe < thr)]
    return below.index[0] if len(below) else pd.NaT


def score(sim: xr.Dataset, nwm: xr.Dataset, cats, years: float) -> pd.DataFrame:
    t = nwm.time.values
    rows = []
    for c in cats:
        o = nwm["SNEQV"].sel(cat_id=c).to_pandas()
        s = sim["SNEQV"].sel(cat_id=c).to_pandas().reindex(t)
        wy = o.index.year + (o.index.month >= 10)
        ratios, dts, sdd = [], [], []
        for y in np.unique(wy):
            m = wy == y
            if m.sum() < 2900:
                continue
            oy, sy = o[m], s[m]
            sdd.append(((sy > SNOW_MM).sum() - (oy > SNOW_MM).sum()) * 3 / 24)
            if oy.max() < 10:
                continue
            ratios.append(sy.max() / oy.max())
            to, ts = meltout(oy, oy.idxmax(), oy.max()), meltout(sy, oy.idxmax(), oy.max())
            if pd.notna(to) and pd.notna(ts):
                dts.append((ts - to).total_seconds() / 86400)
        acs = sim["ACSNOM"].sel(cat_id=c).to_pandas()[o.index[0]:o.index[-1]] if "ACSNOM" in sim else None
        rows.append({
            "cat_id": c,
            "swe_kge": kge(s.to_numpy(), o.to_numpy()),
            "peak_ratio": np.median(ratios) if ratios else np.nan,
            "meltout_days": np.median(dts) if dts else np.nan,
            "snow_days_diff": np.mean(sdd) if sdd else np.nan,
            "nwm_mean_peak_mm": o.groupby(wy).max()[o.groupby(wy).size() >= 2900].mean(),
            # Noah-OWP's BMI ACSNOM is melt per step (mm), despite the name; NWM's is a running total
            "melt_ratio": acs.sum() / float(nwm["MELT_3h"].sel(cat_id=c).sum()) if acs is not None else np.nan,
            "et_cfe_mm_yr": float(sim["ACTUAL_ET"].sel(cat_id=c).sum()) * 1000 / years,
            "et_nwm_mm_yr": float(nwm["ET_3h"].sel(cat_id=c).sum()) / years,
            "pet_noah_mm_yr": float(sim["EVAPOTRANS"].sel(cat_id=c).sum()) * 3600 * 1000 / years,
        })
    return pd.DataFrame(rows)


# Flow KGE per catchment vs NWM (qSfcLatRunoff + qBucket), same periods as evaluate.py
FLOW_PERIODS = {"calib": ("2017-10-01", "2019-09-30 23:00"), "valid": ("2019-10-01", "2021-09-30 23:00")}


def flow_scores(sim: xr.Dataset, nwm_dir: Path, cats, area: pd.Series) -> pd.DataFrame:
    out = pd.DataFrame(index=pd.Index(cats, name="cat_id"))
    for per, (a, b) in FLOW_PERIODS.items():
        idx = pd.date_range(a, b, freq="h")
        obs = load_target(nwm_dir, cats, idx)
        q = sim["Q_OUT"].to_pandas().reindex(idx)[cats].to_numpy() * area[cats].to_numpy() * 1e6 / 3600.0
        out[f"flow_kge_{per}"] = [kge(q[:, i], obs[:, i]) for i in range(len(cats))]
    return out


def plot(out: Path, nwm: xr.Dataset, sims: dict, metrics: pd.DataFrame, area: pd.Series, title: str):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    colors = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100"]  # categorical slots 1-4, fixed order
    ink, muted, grid = "#1f1f1e", "#6b6a66", "#c9c7c1"
    w = area.reindex(nwm.cat_id.values).to_numpy()
    w = w / w.sum()
    fig, (a, b) = plt.subplots(1, 2, figsize=(13, 4.6), gridspec_kw={"width_ratios": [2.2, 1]})
    series = {"NWM": nwm["SNEQV"]} | {k: v["SNEQV"].sel(time=nwm.time) for k, v in sims.items()}
    for (name, da), col in zip(series.items(), colors):
        a.plot(da.time.values, (da.values * w).sum(axis=1), color=col, linewidth=1.6 if name == "NWM" else 1.2,
               label=name)
    a.set_title("Basin-mean SWE (mm)", color=ink, fontsize=10, loc="left")
    a.legend(frameon=False, fontsize=9, loc="upper right")
    lim = 0
    for (name, g), col in zip(metrics.groupby("variant", sort=False), colors[1:]):
        peak_sim = g.nwm_mean_peak_mm * g.peak_ratio
        b.scatter(g.nwm_mean_peak_mm, peak_sim, s=22, color=col, edgecolor="white", linewidth=0.8, label=name)
        lim = max(lim, g.nwm_mean_peak_mm.max(), np.nanmax(peak_sim))
    b.plot([0, lim * 1.05], [0, lim * 1.05], color=muted, linewidth=0.8, linestyle="--")
    b.set_xlabel("NWM mean WY peak SWE (mm)", color=muted, fontsize=9)
    b.set_ylabel("Noah peak (NWM peak × median ratio)", color=muted, fontsize=9)
    b.set_title("Per catchment", color=ink, fontsize=10, loc="left")
    b.legend(frameon=False, fontsize=9)
    for ax in (a, b):
        ax.grid(axis="y", color=grid, linewidth=0.5)
        for s in ["top", "right"]:
            ax.spines[s].set_visible(False)
        ax.tick_params(colors=muted, labelsize=8)
        ax.set_ylim(bottom=0)
    fig.suptitle(title, color=ink, fontsize=11, x=0.01, ha="left")
    fig.tight_layout()
    fig.savefig(out, dpi=150)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("config")
    ap.add_argument("--name", required=True)
    ap.add_argument("--variant", action="append", default=[], help="NAME=path/to/best_params.csv")
    ap.add_argument("--procs", type=int)
    ap.add_argument("--engine-image", help="bmi-driver image (>= ngiab-bmidriver-fork:7dd77ad for input_scale params)")
    ap.add_argument("--rescore", action="store_true", help="skip runs; rescore saved <variant>.nc files")
    a = ap.parse_args()

    cfg = tomllib.loads(Path(a.config).read_text())
    rc = dict(cfg["run"], engine="bmi-driver")
    if a.engine_image:
        rc["engine_image"] = a.engine_image
    if a.procs:
        rc["procs"] = a.procs
    basin, nwm_dir = ROOT / rc["basin"], ROOT / rc["nwm_dir"]
    space = ParamSpace(cfg["params"])
    template, area = load_template(basin)
    cats = list(area.index)
    nwm = xr.open_dataset(next(nwm_dir.glob("nwm_ldasout_*.nc"))).sel(cat_id=cats)

    run_dir = ROOT / "runs" / a.name
    work = run_dir / "ngiab"
    if not work.exists():
        run_dir.mkdir(parents=True, exist_ok=True)
        shutil.copytree(basin, work, ignore=shutil.ignore_patterns("raw_gridded_data.nc"))
        (work / "outputs" / "bmi-driver").mkdir(parents=True, exist_ok=True)

    base = initial_values(template, space, basin, cats, rc["image"])
    variants = {"baseline": (base, None)}
    for v in a.variant:
        # A best_params.csv may cover only some catchments (stage 1 selection) and may hold columns
        # outside this config's parameter list (stage 2's fixed stage-1 values): catchments and
        # columns it lacks keep the baseline; extra columns are passed as fixed values.
        name, path = v.split("=", 1)
        bp = pd.read_csv(path).set_index("cat_id").reindex(cats)
        vals = base.copy()
        for j, col in enumerate(space.columns()):
            if col in bp:
                vals[:, j] = bp[col].fillna(pd.Series(base[:, j], index=cats)).to_numpy()
        variants[name] = (vals, load_fixed(Path(path), cats, space.columns()))

    sims = {}
    for name, (values, fixed) in variants.items():
        nc = run_dir / f"{name}.nc"
        if not (a.rescore and nc.exists()):
            write_realization(template, cats, values, space, work / "config" / "realization.json",
                              output_variables=OUT_VARS, fixed=fixed)
            t = run_model(work, rc, cats, run_dir / f"{name}.log")
            print(f"{name}: bmi-driver {t:.1f} s")
            read_outputs(work, cats).to_netcdf(nc)
        sims[name] = xr.load_dataset(nc)

    t0, t1 = pd.Timestamp(str(nwm.time.values[0])), pd.Timestamp(str(nwm.time.values[-1]))
    years = (t1 - t0).total_seconds() / (365.25 * 86400)
    nwm = nwm.sel(time=slice(t0, min(t1, *[pd.Timestamp(str(s.time.values[-1])) for s in sims.values()])))
    metrics = pd.concat([score(s.sel(time=slice(nwm.time.values[0], nwm.time.values[-1])), nwm, cats, years)
                         .merge(flow_scores(s, nwm_dir, cats, area), left_on="cat_id", right_index=True)
                         .assign(variant=k) for k, s in sims.items()], ignore_index=True)
    metrics.insert(0, "variant", metrics.pop("variant"))
    metrics.to_csv(run_dir / "metrics.csv", index=False)
    summary = metrics.drop(columns="cat_id").groupby("variant", sort=False).median()
    summary.to_csv(run_dir / "summary.csv")
    print(summary.round(2).T.to_string())
    plot(run_dir / "swe.png", nwm, sims, metrics, area, f"{basin.name}: Noah-OWP vs NWM snow")
    print(f"wrote {run_dir}/metrics.csv, summary.csv, swe.png")


if __name__ == "__main__":
    main()
