"""Hourly KGE vs the USGS gage for sweep runs, held-out window, from outputs evaluate already wrote.

Evaluate scores the basin sum against USGS daily means only. This reads the same hourly series again:
NWM's summed targets and the calibrated model's last pass (work/outputs/bmi-driver, written by
evaluate's "calibrated" pass, which runs last). It first recomputes the daily KGE vs USGS and checks it
against eval.json, so a run whose outputs were overwritten since is flagged, not scored.
USGS continuous (15-min) discharge comes from the Water Data API, cached next to the daily file.

usage (repo root, ngencal environment):
    python scripts/brief/usgs_hourly.py --workspace <ngencal workspace> --out <usgs_hourly.csv>
"""

import argparse
import json
import sys
import time
import tomllib
from pathlib import Path

import numpy as np
import pandas as pd

CFS = 0.0283168


def kge(s, o):
    m = np.isfinite(s) & np.isfinite(o)
    s, o = np.asarray(s)[m], np.asarray(o)[m]
    if len(o) < 10 or o.std() == 0 or o.mean() == 0:
        return np.nan
    r = np.corrcoef(s, o)[0, 1]
    return 1 - np.sqrt((r - 1) ** 2 + (s.std() / o.std() - 1) ** 2 + (s.mean() / o.mean() - 1) ** 2)


def fetch_iv(gid, a, b, out: Path):
    """USGS 15-min discharge (m3/s), UTC, naive index. Cached as CSV."""
    if out.exists():
        return pd.read_csv(out, index_col=0, parse_dates=True)["q_cms"]
    from dataretrieval import waterdata
    for attempt in range(4):
        try:
            df, _ = waterdata.get_continuous(monitoring_location_id=f"USGS-{gid}", parameter_code="00060",
                                             statistic_id="00011", time=f"{a}/{b}",
                                             properties=["time", "value"])
            break
        except Exception as e:
            print(f"  {gid} USGS attempt {attempt + 1}: {type(e).__name__}: {e}", flush=True)
            time.sleep(30 * (attempt + 1))
    else:
        return None
    if not len(df):
        return None
    t = pd.to_datetime(df["time"], utc=True).dt.tz_localize(None)
    s = pd.Series(pd.to_numeric(df["value"], errors="coerce").to_numpy() * CFS, index=t, name="q_cms").sort_index()
    s = s[~s.index.duplicated()]
    s.to_csv(out)
    return s


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workspace", required=True)
    ap.add_argument("--scripts", default=str(Path.home() / "cal/ngencal/scripts"))
    ap.add_argument("--out", required=True)
    ap.add_argument("--only", nargs="*")
    a = ap.parse_args()
    sys.path.insert(0, a.scripts)
    import calibrate as C  # noqa: E402

    ws = Path(a.workspace)
    rows = []
    for d in sorted((ws / "runs").glob("sweep-*")):
        g = d.name.removeprefix("sweep-")
        if a.only and g not in a.only:
            continue
        row = {"gage": g}
        try:
            e = json.loads((d / "eval.json").read_text())
            p = tomllib.loads((d / "method.toml").read_text())["period"]
            vs, ve = p["valid_start"], p["valid_end"]
            full = pd.date_range(p["calib_start"], p["valid_end"], freq="h")
            _, area = C.load_template(d / "work")
            cats = list(area.index)
            nwm_dir = ws / "data/nwm" / f"gage-{g}_WY2017-2021"
            basin = {"nwm": pd.Series(np.nansum(C.load_target(nwm_dir, cats, full), 1), index=full),
                     "calibrated": pd.Series(np.nansum(C.read_sim(d / "work", cats, area, full, engine="bmi-driver"), 1),
                                             index=full)}
            basin = {k: v.loc[vs:ve] for k, v in basin.items()}
            # check: the stored daily KGE vs USGS must come back from these series
            daily_f = ws / "data/usgs" / f"usgs_{g}_daily_cms.csv"
            stored = e.get("usgs_daily_kge_valid", {})
            if daily_f.exists() and stored:
                ud = pd.read_csv(daily_f, index_col=0, parse_dates=True)["q_cms"].loc[vs:ve]
                for k, v in basin.items():
                    dk = kge(v.resample("D").mean().reindex(ud.index).to_numpy(), ud.to_numpy())
                    row[f"daily_{k}"] = round(dk, 3)
                    row[f"daily_{k}_stored"] = stored.get(k)
                row["outputs_match"] = all(abs(row[f"daily_{k}"] - stored[k]) < 0.005
                                           for k in basin if np.isfinite(row[f"daily_{k}"]) and stored.get(k) is not None)
            last = (pd.Timestamp(ve) - pd.Timedelta("1h")).strftime("%Y-%m-%dT%H:%M:%SZ")
            iv = fetch_iv(g, pd.Timestamp(vs).strftime("%Y-%m-%dT%H:%M:%SZ"), last,
                          ws / "data/usgs" / f"usgs_{g}_iv_cms.csv")
            if iv is None:
                row["note"] = "no USGS continuous data"
            else:
                # hourly mean of the readings in (t-1h, t], labelled t: same convention as NWM's hourly valid time
                uh = iv.resample("h", label="right", closed="right").mean().reindex(basin["nwm"].index)
                row["coverage"] = round(float(uh.notna().mean()), 3)
                for k, v in basin.items():
                    row[f"hourly_{k}"] = round(kge(v.to_numpy(), uh.to_numpy()), 3)
                    # timing diagnostic: lag (h) that maximises correlation, model shifted later = positive
                    cs = {L: pd.Series(v.to_numpy()).shift(L).corr(pd.Series(uh.to_numpy())) for L in range(-6, 25)}
                    L = max(cs, key=lambda L: -np.inf if np.isnan(cs[L]) else cs[L])
                    row[f"best_lag_{k}"] = L
                    row[f"hourly_{k}_at_lag"] = round(kge(pd.Series(v.to_numpy()).shift(L).to_numpy(), uh.to_numpy()), 3)
        except Exception as ex:
            row["note"] = f"{type(ex).__name__}: {ex}"
        print(row, flush=True)
        rows.append(row)
        pd.DataFrame(rows).to_csv(a.out, index=False)


if __name__ == "__main__":
    main()
