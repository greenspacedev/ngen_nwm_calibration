#!/usr/bin/env python3
"""Where do NWM's storm spikes come from, and does CFE get the water input at those hours? (storm-shape check)

Per catchment, held-out WY2020-21, T2 target split into NWM's own parts (form m components.f64:
[catchment][qSfcLatRunoff part, qBucket part][bundle step]), CFE's input water (Noah QINSUR from the bundle's
noah.f64) and M4's simulated flow (scorecard `score --series`, series_valid):

  sfc_dvar     var(Δ surface part) / var(Δ target): how much of the hourly variability is surface runoff
  spike_sfc    share of spike hours (top 1% of rising Δ target) where the surface part carries > half the rise
  spike_input  share of spike hours with input water > 1 mm/h in the 3 hours up to and including the spike
               (spike_input01: > 0.1 mm/h; _12h / _24h: within the 12 / 24 hours before)
  cfe_resp     median over spike hours of max Δsim in [t-1, t+2] / Δ target at t: CFE's rise at NWM's spikes
  lag_nwm, lag_cfe  lag (h, 0-12) of the maximum correlation between input water and Δ target / Δ sim

    spike_source.py --bundles '<runs>/t2m4-{gage}/bundle' --comp '<dir>/{gage}' --scored <scored>/M4r \
                    --qa '<runs>/score/t2m4/{gage}' --gages G1,G2,... --out spike_source.csv
"""
import argparse
import ast
import json
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

MMH = 1.0 / 3.6e6  # 1 mm/h in m/s


def lag_max_corr(x, y, max_lag=12):
    """Lag L (h) in 0..max_lag maximizing corr(x[t - L], y[t]); x and y share the time axis."""
    best, arg = -np.inf, 0
    for L in range(max_lag + 1):
        a, b = x[: len(x) - L], y[L:]
        if a.std() > 0 and b.std() > 0:
            r = np.corrcoef(a, b)[0, 1]
            if r > best:
                best, arg = r, L
    return arg, best


def main():
    ap = argparse.ArgumentParser()
    for k in ("bundles", "comp", "scored", "qa", "gages", "out"):
        ap.add_argument("--" + k, required=True)
    a = ap.parse_args()
    rows = []
    for g in a.gages.split(","):
        bd = Path(a.bundles.format(gage=g))
        m = json.loads((bd / "meta.json").read_text())
        n, cats = m["n_steps"], [c["id"] for c in m["catchments"]]
        t0 = datetime.fromisoformat(m["start_time"])
        k0 = int((datetime(2019, 10, 1) - t0).total_seconds() // 3600)
        k1 = int((datetime(2021, 9, 30, 23) - t0).total_seconds() // 3600)
        ser = np.fromfile(bd / "series.f64", "<f8").reshape(len(cats), 3, n)
        noah = np.fromfile(bd / "noah.f64", "<f8").reshape(len(cats), 3, n)
        assert m["noah_vars"][0] == "QINSUR", m["noah_vars"]
        comp = np.fromfile(Path(a.comp.format(gage=g)) / "components.f64", "<f8").reshape(len(cats), 2, n)
        sd = Path(a.scored) / g / "series_valid"
        h = json.loads((sd / "series.json").read_text())
        sim = np.fromfile(sd / "series.f32", np.float32).reshape(len(h["catchments"]), 2, h["n_steps"]).astype(float)
        assert (h["k0"], h["k1"]) == (k0, k1), (h["k0"], h["k1"], k0, k1)
        si = {c: i for i, c in enumerate(h["catchments"])}
        info = json.loads((Path(a.qa.format(gage=g)) / "info.json").read_text())
        qa = info.get("qa_flag", {})
        qa = ast.literal_eval(qa) if isinstance(qa, str) else qa
        for i, c in enumerate(cats):
            if qa.get(c, False) or c not in si:
                continue
            q = ser[i, 0, k0:k1 + 1]
            sfc, bkt = comp[i, 0, k0:k1 + 1], comp[i, 1, k0:k1 + 1]
            qin = noah[i, 0, k0:k1 + 1] / MMH  # mm/h
            s = sim[si[c], 1]
            if not np.isfinite(q).all() or q.mean() <= 0:
                continue
            dq, ds, dsf = np.diff(q), np.diff(s), np.diff(sfc)  # dq[j] = q[j+1] - q[j], the rise into step j+1
            r = {"gage": g, "cat_id": c, "group": info.get("class"),
                 "split_err": float(np.abs(sfc + bkt - q).max() / q.mean()),
                 "sfc_dvar": float(dsf.var() / dq.var()) if dq.var() > 0 else np.nan}
            thr = np.quantile(dq, 0.99)
            sp = np.flatnonzero((dq >= thr) & (dq > 0)) + 1  # step index of the spike hour
            sp = sp[(sp >= 3) & (sp < len(q) - 3)]
            if len(sp) >= 5:
                r["spike_sfc"] = float(np.mean(dsf[sp - 1] > 0.5 * dq[sp - 1]))
                r["spike_input"] = float(np.mean([qin[t - 3:t + 1].max() > 1.0 for t in sp]))
                r["spike_input01"] = float(np.mean([qin[t - 3:t + 1].max() > 0.1 for t in sp]))
                for w in (12, 24):
                    r[f"spike_input01_{w}h"] = float(np.mean([qin[max(t - w, 0):t + 1].max() > 0.1 for t in sp]))
                r["cfe_resp"] = float(np.median([max(ds[t - 2:t + 2].max(), 0) / dq[t - 1] for t in sp]))
            r["lag_nwm"], r["r_nwm"] = lag_max_corr(qin[1:], dq)  # input at step j+1 vs the rise into step j+1
            r["lag_cfe"], r["r_cfe"] = lag_max_corr(qin[1:], ds)
            rows.append(r)
    d = pd.DataFrame(rows)
    d.to_csv(a.out, index=False)
    d["arid"] = d.group.str.startswith("arid")
    cols = ["sfc_dvar", "spike_sfc", "spike_input", "spike_input01", "spike_input01_12h", "spike_input01_24h", "cfe_resp", "lag_nwm", "lag_cfe", "r_nwm", "r_cfe", "split_err"]
    print(f"{len(d)} QA-passing catchments, {d.gage.nunique()} basins; medians")
    print(d.groupby("group")[cols].median().round(3).to_string())
    print(d.groupby("arid")[cols].median().round(3).to_string())
    print("all", d[cols].median().round(3).to_dict())


if __name__ == "__main__":
    main()
