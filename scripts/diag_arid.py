"""Arid failure diagnostics at Susie Ck (10321590): why does per-catchment calibration to NWM fail?

    python scripts/diag_arid.py <run folder with config.toml + best_params.csv> --work <dir>

Reruns the run's parameters with CFE runoff components as outputs, then prints:
  1. NWM target composition (qSfcLatRunoff vs qBucket), by window
  2. KGE components (r, alpha, beta) per catchment, held-out vs calibration
  3. CFE runoff components vs NWM components (volume shares)
  4. the largest CFE storm days in the held-out window: QINSUR, CFE direct runoff, NWM target
  5. how much of the basin's NWM volume comes from catchments with KGE > 0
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
import calibrate as C  # noqa: E402

WIN = {"WY2018-19 (cal)": ("2017-10-01", "2019-09-30 23:00"), "WY2020-21 (held-out)": ("2019-10-01", "2021-09-30 23:00")}
COMP = ("Q_OUT", "DIRECT_RUNOFF", "GIUH_RUNOFF", "NASH_LATERAL_RUNOFF", "DEEP_GW_TO_CHANNEL_FLUX", "ACTUAL_ET")


def parts(s, o):
    r = np.array([np.corrcoef(s[:, i], o[:, i])[0, 1] for i in range(s.shape[1])])
    a = s.std(0) / o.std(0)
    b = s.mean(0) / o.mean(0)
    return r, a, b, 1 - np.sqrt((r - 1) ** 2 + (a - 1) ** 2 + (b - 1) ** 2)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run", type=Path)
    ap.add_argument("--work", type=Path, required=True)
    ap.add_argument("--skip-run", action="store_true")
    a = ap.parse_args()
    cfg = tomllib.loads((a.run / "config.toml").read_text())
    rc = cfg["run"]
    basin, nwm = C.ROOT / rc["basin"], C.ROOT / rc["nwm_dir"]
    template, area = C.load_template(basin)
    cats = list(area.index)
    space = C.ParamSpace(cfg["params"])
    bp = pd.read_csv(a.run / "best_params.csv").set_index("cat_id")
    work = a.work.resolve() / Path(rc["basin"]).name
    if not a.skip_run:
        if not work.exists():  # noqa
            shutil.copytree(basin, work, ignore=shutil.ignore_patterns("raw_gridded_data.nc", "outputs"))
        C.write_realization(template, cats, bp.loc[cats, space.columns()].to_numpy(float), space,
                            work / "config" / "realization.json", output_variables=COMP)
        C.run_bmi_driver(work, rc.get("engine_image", C.BMI_DRIVER_IMAGE), 12, a.work / "diag.log")

    ds = xr.open_dataset(next(nwm.glob("nwm_chrtout_*.nc")))
    xw = pd.read_csv(nwm / "crosswalk.csv")
    w = xw.assign(weight=xw["weight"] if "weight" in xw else 1.0)
    noah_dir = C.ROOT / "runs" / "golden_cfe_arid" / "gage-10321590" / "baseline" / "run"

    for wname, (t0, t1) in WIN.items():
        idx = pd.date_range(t0, t1, freq="h")
        obs = C.load_target(nwm, cats, idx)
        sim = C.read_sim(work, cats, area, idx, engine="bmi-driver")
        m3 = lambda v: C.read_var(work, cats, v, idx, "bmi-driver") * area[cats].to_numpy() * 1e6 / 3600  # noqa: E731
        comp = {v: m3(v) for v in COMP[1:5]}
        # NWM components per catchment
        sub = ds.sel(time=slice(idx[0], idx[-1]))
        nw = {}
        for v in ("qSfcLatRunoff", "qBucket"):
            x = sub[v].to_pandas()
            x = x.loc[:, ~x.columns.duplicated()]
            ww = w[w.nwm_feature_id.isin(x.columns)]
            mat = ww.pivot_table(index="nwm_feature_id", columns="cat_id", values="weight", aggfunc="sum", fill_value=0.0)
            nw[v] = pd.DataFrame(x[mat.index].to_numpy() @ mat.to_numpy(), index=x.index, columns=mat.columns).reindex(index=idx, columns=cats).to_numpy()
        tot = np.nansum(obs)
        print(f"\n===== {wname}")
        print(f"NWM target: surface {np.nansum(nw['qSfcLatRunoff']) / tot:.0%}, bucket {np.nansum(nw['qBucket']) / tot:.0%}; "
              f"hours with basin target < 1% of its mean: {(np.nansum(obs, 1) < 0.01 * np.nanmean(np.nansum(obs, 1))).mean():.0%}")
        cs = sum(np.nansum(c) for c in comp.values())
        print("CFE components: " + ", ".join(f"{k} {np.nansum(v) / cs:.0%}" for k, v in comp.items())
              + f"; CFE/NWM volume {np.nansum(sim) / tot:.2f}")
        ok = np.isfinite(obs).all(0) & (obs.std(0) > 0)
        r, al, be, k = parts(sim[:, ok], obs[:, ok])
        print(f"per-catchment medians: KGE {np.median(k):.2f}  r {np.median(r):.2f}  alpha {np.median(al):.2f}  beta {np.median(be):.2f}")
        print(f"  catchments with alpha > 2: {(al > 2).mean():.0%}; beta > 1.5: {(be > 1.5).mean():.0%}; r < 0.3: {(r < 0.3).mean():.0%}")
        # daily r and KGE: timing noise vs hourly
        dd = lambda x: pd.DataFrame(x, index=idx).resample("D").mean().to_numpy()  # noqa: E731
        rd, ald, bed, kd = parts(dd(sim[:, ok]), dd(obs[:, ok]))
        print(f"  daily: KGE {np.median(kd):.2f}  r {np.median(rd):.2f}  alpha {np.median(ald):.2f}")
        vol = obs[:, ok].sum(0)
        print(f"  share of NWM volume in catchments with KGE > 0: {vol[k > 0].sum() / vol.sum():.0%} "
              f"({(k > 0).mean():.0%} of catchments)")
        # alpha-corrected: what KGE would be with perfect variability
        print(f"  KGE if alpha were 1: {np.median(1 - np.sqrt((r - 1) ** 2 + (be - 1) ** 2)):.2f}")
        if "held" in wname:
            day = lambda x: pd.Series(np.nansum(x, 1), index=idx).resample("D").sum() * 3600 / 1e3  # noqa: E731 (1e3 m3)
            dsum = pd.DataFrame({"cfe_total": day(sim), "cfe_direct": day(comp["DIRECT_RUNOFF"]),
                                 "nwm_total": day(obs), "nwm_surface": day(nw["qSfcLatRunoff"])})
            import json
            bdir = C.ROOT / "runs" / "bundles" / ("stage2_" + Path(rc["basin"]).name.split("-")[1].split("_")[0])
            bm = json.loads((bdir / "meta.json").read_text())
            noah = np.fromfile(bdir / "noah.f64", "<f8").reshape(len(bm["catchments"]), 3, bm["n_steps"])
            bidx = pd.date_range(bm["start_time"], periods=bm["n_steps"], freq="h")
            bcat = [c["id"] for c in bm["catchments"]]
            qin = noah[:, 0, :].T * (area[bcat].to_numpy() * 1e6 * 3600 / 1e3)  # m/s -> 1e3 m3 per hour
            dsum["noah_qinsur"] = pd.Series(qin.sum(1), index=bidx).reindex(idx).resample("D").sum()
            print("largest CFE days (1e3 m3/day, basin sums):")
            print(dsum.sort_values("cfe_total", ascending=False).head(8).round(1).to_string())
            top = dsum.cfe_total.nlargest(10).index
            print(f"  top 10 CFE days hold {dsum.cfe_total[top].sum() / dsum.cfe_total.sum():.0%} of CFE held-out volume, "
                  f"{dsum.nwm_total[top].sum() / dsum.nwm_total.sum():.0%} of NWM's")


if __name__ == "__main__":
    main()
