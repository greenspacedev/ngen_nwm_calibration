"""Run 6: basin-scale acceptance test at Susie Ck NV (10321590). Scores routed outlet flow
(scripts/route_run.py -> <run>/outlet_routed.csv) against USGS daily values, next to three
benchmarks: NWM streamflow (CHRTOUT) at the outlet reach, NWM's own inflow routed by t-route on the
NextGen hydrofabric (runs/route_nwm_10321590), and the USGS daily climatology for WY1993-2016
(day-of-year mean, 15-day smoothed; the years before any of our windows).

    python scripts/summarize_run6.py runs/run6 [--out results/basin_acceptance/scores.csv]

Windows: WY2018-19 and WY2020-21. "held-out" = the window the run didn't calibrate on.
"""
import argparse
import glob
import json
import tomllib
from pathlib import Path

import numpy as np
import pandas as pd
import xarray as xr

G = "10321590"
WIN = {"WY2018-19": ("2017-10-01", "2019-09-30"), "WY2020-21": ("2019-10-01", "2021-09-30")}
ZERO = 0.003  # m3/s; USGS reports 0.00 cfs as 0, the smallest nonzero is 0.01 cfs = 0.0003 m3/s


def kge(s, o):
    r = np.corrcoef(s, o)[0, 1]
    return 1 - np.sqrt((r - 1) ** 2 + (s.std() / o.std() - 1) ** 2 + (s.mean() / o.mean() - 1) ** 2)


def nse(s, o):
    return 1 - ((s - o) ** 2).sum() / ((o - o.mean()) ** 2).sum()


def score(sim_d: pd.Series, obs_d: pd.Series, a, b) -> dict:
    d = pd.DataFrame({"s": sim_d, "o": obs_d}).loc[a:b].dropna()
    m = d.resample("MS").mean()
    lo = lambda x: np.log(x + 0.01)  # noqa: E731
    return {"kge_daily": kge(d.s, d.o), "nse_daily": nse(d.s, d.o), "lognse_daily": nse(lo(d.s), lo(d.o)),
            "kge_monthly": kge(m.s, m.o), "nse_monthly": nse(m.s, m.o), "vol": d.s.sum() / d.o.sum(),
            "zero_days_sim": (d.s < ZERO).mean(), "zero_days_obs": (d.o < ZERO).mean(),
            "peak_ratio": d.s.max() / d.o.max(), "q90_ratio": d.s.quantile(0.9) / d.o.quantile(0.9),
            "peak_month_match": int(m.s.idxmax().month == m.o.idxmax().month)}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("runs", type=Path)
    ap.add_argument("--out", type=Path, default=Path("results/basin_acceptance/scores.csv"))
    a = ap.parse_args()
    obs = pd.read_csv(f"data/usgs/usgs_{G}_daily_cms_1990_2021.csv", index_col=0, parse_dates=True)["q_cms"]

    sims = {}
    for f in sorted(glob.glob(str(a.runs / f"run*_{G}" / "outlet_routed.csv"))):
        run = Path(f).parent
        cfg = tomllib.loads((run / "config.toml").read_text())["run"]
        cal = next(k for k, (s, _) in WIN.items() if pd.Timestamp(s) == pd.Timestamp(cfg["score_start"]))
        q = pd.read_csv(f, index_col=0, parse_dates=True)["q_cms"]
        name = run.name.split("_")
        sims[run.name] = (f"{name[0]}_{name[1]}", name[2], cal, q.resample("D").mean())

    # benchmarks
    outlet = json.loads(Path(f"results/basins/{G}.json").read_text())["outlet"]
    xw = pd.read_csv(f"data/nwm/gage-{G}/crosswalk.csv")
    fid = int(xw[(xw.wb_id == outlet) & xw.is_wb_outlet].nwm_feature_id.iloc[0])
    ds = xr.open_dataset(glob.glob(f"data/nwm/gage-{G}/nwm_chrtout_*.nc")[0])
    ds = ds.isel(feature_id=np.sort(np.unique(ds.feature_id.values, return_index=True)[1]))
    nwm = ds["streamflow"].sel(feature_id=fid).to_series()
    rt = xr.open_dataset(glob.glob(f"runs/route_nwm_{G}/outputs/troute/*.nc")[0])
    rn = rt["flow"].sel(feature_id=int(outlet.split("-")[1])).to_series()
    rn.index = pd.to_datetime(rt.time.values) - pd.Timedelta(hours=1)
    hist = obs.loc["1992-10-01":"2016-09-30"]
    doy = hist.groupby(hist.index.dayofyear).mean()
    doy = pd.concat([doy.iloc[-7:], doy, doy.iloc[:7]]).rolling(15, center=True).mean().iloc[7:-7]
    clim = pd.Series(doy.reindex(obs.index.dayofyear).to_numpy(), index=obs.index)
    for k, q in {"NWM streamflow": nwm, "NWM inflow routed (t-route)": rn}.items():
        sims[k] = (k, "-", None, q.resample("D").mean())
    sims["USGS climatology WY1993-2016"] = ("USGS climatology WY1993-2016", "-", None, clim)

    rows = []
    for key, (var, seed, cal, q) in sims.items():
        for w, (s, e) in WIN.items():
            rows.append(dict(variant=var, seed=seed, window=w,
                             role="benchmark" if cal is None else ("calibration" if w == cal else "held-out"),
                             **score(q, obs, s, e)))
    df = pd.DataFrame(rows)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(a.out, index=False)
    pd.set_option("display.width", 250)
    pd.set_option("display.max_columns", 30)
    num = [c for c in df.columns if c not in ("variant", "seed", "window", "role")]
    for role in ("held-out", "calibration"):
        print(f"\n== {role} (runs) and benchmarks, by window: mean over seeds")
        sub = df[df.role.isin([role, "benchmark"])]
        print(sub.groupby(["window", "variant"])[num].mean().round(2).to_string())


if __name__ == "__main__":
    main()
