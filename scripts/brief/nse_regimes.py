"""NSE split into high and low flows, calibrated model vs NWM, per basin (advisor, 2026-12-01).

Uses rerun_eval.py's basin_hourly.csv (unrouted basin sums of catchment flow: NWM target and the
calibrated model), so this is the basin-total flow, not routed streamflow. For each window (calibration
WY2018-19, held-out WY2020-21) and time step (hourly, daily mean):

  nse        all time steps
  nse_high   time steps where NWM flow is in its top --high share (default 10%: flows exceeded 10% of
             the time), with that subset's own mean as the reference
  nse_low    time steps where NWM flow is in its bottom --low share (default 30%)
  log_nse    NSE of log(Q + 1% of mean NWM flow): weights all flows by relative error, so low flows count
  inv_nse    NSE of 1 / (Q + 1% of mean NWM flow): dominated by the lowest flows (Pushpalatha et al. 2012,
             J. Hydrol. 420-421, recommend it as the low-flow NSE)
  bias_high, bias_low   volume error (%) in each regime: sum(model - NWM) / sum(NWM)

A regime NSE compares the model against that regime's own mean, so it asks "does the model follow the
ups and downs within the high (or low) flows". Low-flow variance is small, so nse_low can be very
negative for small absolute errors: read it with bias_low and log_nse.

usage: nse_regimes.py <eval folder> <results_variant> --sweep-csv sweep_basins.csv --out <folder>
"""

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from collect import CLASS_SHORT, basins  # noqa: E402

WINDOWS = {"calib": ("2017-10-01", "2019-09-30 23:00"), "valid": ("2019-10-01", "2021-09-30 23:00")}


def nse(o, s):
    d = np.sum((o - o.mean()) ** 2)
    return float(1 - np.sum((s - o) ** 2) / d) if d > 0 else np.nan


def scores(o, s, high, low):
    o, s = np.asarray(o, float), np.asarray(s, float)
    ok = np.isfinite(o) & np.isfinite(s)
    o, s = o[ok], s[ok]
    hi = o >= np.quantile(o, 1 - high)
    lo = o <= np.quantile(o, low)
    eps = 0.01 * o.mean()
    return {
        "nse": nse(o, s), "nse_high": nse(o[hi], s[hi]), "nse_low": nse(o[lo], s[lo]),
        "log_nse": nse(np.log(o + eps), np.log(s + eps)),
        "inv_nse": nse(1 / (o + eps), 1 / (s + eps)),
        "bias_high": float(100 * (s[hi].sum() - o[hi].sum()) / o[hi].sum()) if o[hi].sum() > 0 else np.nan,
        "bias_low": float(100 * (s[lo].sum() - o[lo].sum()) / o[lo].sum()) if o[lo].sum() > 0 else np.nan,
        "low_flow_zero_frac": float((o[lo] <= 1e-6).mean()),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("eval")
    ap.add_argument("root")
    ap.add_argument("--sweep-csv", required=True)
    ap.add_argument("--high", type=float, default=0.10)
    ap.add_argument("--low", type=float, default=0.30)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    b = basins(Path(a.root), a.sweep_csv)
    b = b[~b.excluded]
    rows = []
    for g, grp, nm in zip(b.gage, b.group, b.basin):
        f = Path(a.eval) / g / "basin_hourly.csv"
        if not f.exists():
            continue
        h = pd.read_csv(f, index_col=0, parse_dates=True)
        for w, (t0, t1) in WINDOWS.items():
            x = h.loc[t0:t1]
            for step, y in (("hourly", x), ("daily", x.resample("D").mean())):
                rows.append({"gage": g, "basin": nm, "group": grp, "window": w, "step": step,
                             **scores(y.nwm, y.variant, a.high, a.low)})
    r = pd.DataFrame(rows)
    r.to_csv(out / "nse_regimes_per_basin.csv", index=False)
    cols = ["nse", "nse_high", "nse_low", "log_nse", "inv_nse", "bias_high", "bias_low"]
    order = [c for c in CLASS_SHORT if c in set(r.group)]
    lines = [f"# NSE by flow regime, calibrated vs NWM (unrouted basin sums)\n",
             f"high = NWM's top {a.high:.0%} of time steps, low = bottom {a.low:.0%}; medians over basins; "
             "bias in %\n"]
    for w in ("valid", "calib"):
        for step in ("daily", "hourly"):
            s = r[(r.window == w) & (r.step == step)]
            t = s.groupby("group")[cols].median().reindex(order)
            t.insert(0, "basins", s.groupby("group").size().reindex(order))
            t.loc["all"] = [len(s)] + s[cols].median().tolist()
            t.index = [CLASS_SHORT.get(i, i) for i in t.index]
            lines += [f"\n## {'held-out WY2020-21' if w == 'valid' else 'calibration WY2018-19'}, {step}\n",
                      t.round(2).to_markdown(), ""]
    (out / "summary.md").write_text("\n".join(lines))
    print("\n".join(lines))


if __name__ == "__main__":
    main()
