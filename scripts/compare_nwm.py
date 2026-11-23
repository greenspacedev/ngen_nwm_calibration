"""Compare an NGIAB run against NWM Retrospective v3.0 (and USGS at the outlet).

Usage:
    uv run --no-project --with "xarray,netcdf4,pandas,numpy" python compare_nwm.py \
        <ngiab_run_dir> <nwm_dir> <usgs_csv> <score_start YYYY-MM-DD>

Prints:
    1. NWM self-check: sum of q_lateral over the subset vs NWM outlet streamflow
    2. lag check (ngen vs NWM) at the outlet and for per-catchment lateral flow
    3. outlet scores: ngen/t-route vs NWM, ngen vs USGS, NWM vs USGS
    4. per-catchment lateral inflow: CFE Q_OUT * area vs sum of NWM q_lateral
Writes per_catchment_scores.csv into <nwm_dir>.
"""

import sqlite3
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import xarray as xr


def kge(sim, obs):
    sim, obs = np.asarray(sim, float), np.asarray(obs, float)
    ok = np.isfinite(sim) & np.isfinite(obs)
    sim, obs = sim[ok], obs[ok]
    r = np.corrcoef(sim, obs)[0, 1]
    return 1 - np.sqrt((r - 1) ** 2 + (sim.std() / obs.std() - 1) ** 2 + (sim.mean() / obs.mean() - 1) ** 2)


def nse(sim, obs):
    sim, obs = np.asarray(sim, float), np.asarray(obs, float)
    ok = np.isfinite(sim) & np.isfinite(obs)
    return 1 - ((sim[ok] - obs[ok]) ** 2).sum() / ((obs[ok] - obs[ok].mean()) ** 2).sum()


def pbias(sim, obs):
    return 100 * (np.nansum(sim) - np.nansum(obs)) / np.nansum(obs)


def scores(sim, obs):
    df = pd.concat([sim.rename("s"), obs.rename("o")], axis=1).dropna()
    return dict(
        n=len(df), KGE=kge(df.s, df.o), NSE=nse(df.s, df.o), PBIAS=pbias(df.s, df.o),
        r=df.s.corr(df.o), mean_sim=df.s.mean(), mean_obs=df.o.mean(),
    )


def best_lag(a, b, lags=range(-6, 7)):
    """Lag (hours) to shift a by (a.shift(lag)) that maximizes correlation with b.
    Uses hour-to-hour differences so the seasonal snowmelt cycle doesn't flatten the curve."""
    a, b = a.diff(), b.diff()
    c = {lag: a.shift(lag).corr(b) for lag in lags}
    best = max(c, key=c.get)
    return best, c[best], c[0]


def main():
    run_dir, nwm_dir, usgs_csv, score_start = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[4]

    xw = pd.read_csv(nwm_dir / "crosswalk.csv")
    nwm = xr.open_dataset(next(nwm_dir.glob("nwm_chrtout_*.nc")))
    gpkg = next((run_dir / "config").glob("*_subset.gpkg"))
    con = sqlite3.connect(gpkg)
    area = pd.read_sql("SELECT divide_id, areasqkm FROM divides", con).set_index("divide_id")["areasqkm"]
    con.close()

    # --- NWM series
    ql = nwm["q_lateral"].to_pandas()  # time x feature_id
    sf = nwm["streamflow"].to_pandas()
    gage_wb = xw.dropna(subset=["gage"])
    outlet_wb = "wb-2863631"
    outlet_fid = int(xw[(xw.wb_id == outlet_wb) & xw.is_wb_outlet].nwm_feature_id.iloc[0])
    nwm_out = sf[outlet_fid]

    # --- ngen / t-route
    tr = xr.open_dataset(next((run_dir / "outputs" / "troute").glob("*.nc")))
    ng_out = tr["flow"].sel(feature_id=int(outlet_wb.split("-")[1])).to_series()
    ng_out.index = pd.to_datetime(tr.time.values)

    cat = {}
    for f in (run_dir / "outputs" / "ngen").glob("cat-*.csv"):
        d = pd.read_csv(f, usecols=["Time", "Q_OUT"], parse_dates=["Time"]).set_index("Time")["Q_OUT"]
        cat[f.stem] = d * area[f.stem] * 1e6 / 3600.0  # m/h over the divide -> m3/s
    ng_lat = pd.DataFrame(cat)

    # Per-catchment NWM inflow to the channel. q_lateral alone does not close NWM's balance
    # (sum is ~16% below outlet streamflow and it is zero on some reaches whose bucket drains);
    # qSfcLatRunoff + qBucket matches the outlet to ~1%, so that is the target.
    inflow = nwm["qSfcLatRunoff"].to_pandas() + nwm["qBucket"].to_pandas()
    to_cat = xw.set_index("nwm_feature_id").loc[inflow.columns, "cat_id"].values
    nwm_lat = inflow.T.groupby(to_cat).sum().T

    usgs = pd.read_csv(usgs_csv, index_col=0, parse_dates=True)["q_cms"]

    win = slice(score_start, None)

    print("== 1. NWM self-check (whole period)")
    print(f"  NWM outlet streamflow mean {nwm_out.mean():.3f} m3/s; sum over reaches: q_lateral {ql.sum(axis=1).mean():.3f}, "
          f"qSfcLatRunoff+qBucket {inflow.sum(axis=1).mean():.3f} m3/s")
    print(f"  qSfcLatRunoff share of q_lateral: {nwm['qSfcLatRunoff'].sum().item() / nwm['q_lateral'].sum().item():.2f}; "
          f"qBucket share: {nwm['qBucket'].sum().item() / nwm['q_lateral'].sum().item():.2f}")
    print(f"  area: NextGen divides {area.sum():.1f} km2")

    print("== 2. lag check on hourly differences: lag = hours to shift the first series to best match the second (positive = first is early)")
    lag, rb, r0 = best_lag(ng_out[win], nwm_out[win])
    print(f"  outlet streamflow: best lag {lag:+d} h (r={rb:.4f}, r at 0 = {r0:.4f})")
    tot_ng, tot_nwm = ng_lat.sum(axis=1)[win], nwm_lat.sum(axis=1)[win]
    lag, rb, r0 = best_lag(tot_ng, tot_nwm)
    print(f"  basin-total lateral: best lag {lag:+d} h (r={rb:.4f}, r at 0 = {r0:.4f})")
    lag, rb, r0 = best_lag(ng_out[win], usgs[win])
    print(f"  ngen outlet vs USGS: best lag {lag:+d} h (r={rb:.4f}, r at 0 = {r0:.4f})")
    lag, rb, r0 = best_lag(nwm_out[win], usgs[win])
    print(f"  NWM outlet vs USGS:  best lag {lag:+d} h (r={rb:.4f}, r at 0 = {r0:.4f})")

    print(f"== 3. outlet scores, {score_start} onward (no shift applied)")
    rows = {
        "ngen vs NWM": scores(ng_out[win], nwm_out[win]),
        "ngen vs USGS": scores(ng_out[win], usgs[win]),
        "NWM  vs USGS": scores(nwm_out[win], usgs[win]),
    }
    print(pd.DataFrame(rows).T.round(3).to_string())

    def wy(s):
        return s.groupby(s.index.year + (s.index.month >= 10)).mean()

    print("  water-year mean flow (m3/s):")
    print(pd.DataFrame({"ngen": wy(ng_out), "NWM": wy(nwm_out), "USGS": wy(usgs)}).loc[2017:2021].round(2).to_string())
    m = lambda s: s[win].groupby(s[win].index.month).mean()
    print("  mean flow by calendar month, scoring window (m3/s):")
    print(pd.DataFrame({"ngen": m(ng_out), "NWM": m(nwm_out), "USGS": m(usgs)}).round(2).T.to_string())

    print(f"== 4. per-catchment lateral inflow, {score_start} onward")
    per = {}
    for c in ng_lat.columns:
        s = scores(ng_lat[c][win], nwm_lat[c][win])
        s["area_km2"] = area[c]
        s["nwm_reaches"] = int((xw.cat_id == c).sum())
        per[c] = s
    per = pd.DataFrame(per).T
    per.to_csv(nwm_dir / "per_catchment_scores.csv")
    print(per[["KGE", "NSE", "PBIAS", "r", "mean_sim", "mean_obs"]].astype(float).describe().round(3).to_string())
    print("  basin total lateral:", {k: round(v, 3) for k, v in scores(tot_ng, tot_nwm).items()})
    print("  runoff depth, mm/yr over scoring window: ngen %.0f, NWM %.0f" % (
        tot_ng.mean() * 3600 * 24 * 365.25 / (area.sum() * 1e6) * 1000,
        tot_nwm.mean() * 3600 * 24 * 365.25 / (area.sum() * 1e6) * 1000))


if __name__ == "__main__":
    main()
