#!/usr/bin/env python3
"""X2.11: at NWM's spike hours, where is the water CFE never gets? (Q2.10, follows F2.17)

F2.17 found that many NWM spikes (top 1% hourly rises of the T2 target) have no Noah-OWP input water (QINSUR) in
the 24 hours before them, mostly in arid and snow-affected basins. Per spike, this checks where the water is:

  qin24    Noah-OWP's water to the soil surface (QINSUR, rain + melt) > 0.1 mm/h within the 24 h up to the spike
  p24      AORC precipitation over the catchment (bundle series[2], mm/h) > 0.1 mm/h within 24 h
  p72      the same within 72 h
  pbas24   precipitation > 0.1 mm/h in any catchment of the basin within 24 h
  nmelt24  NWM's own snowmelt (LDASOUT MELT_3h, area-weighted per divide) > 1 mm within 24 h
  noah_swe / nwm_swe  snowpack > 1 mm at the spike hour (Noah-OWP SNEQV, NWM SNEQV)
  sfc      NWM's surface part carries more than half of the rise (form m components)

Spikes with no QINSUR are put in the first category that applies:
  held     rain in our forcing within 24 h but Noah-OWP passed none (split: Noah snowpack present or not)
  nwmmelt  no rain within 24 h, NWM melted snow
  late     rain only 1-3 days earlier (NWM responds later than 24 h)
  nearby   no rain on this catchment within 72 h, rain elsewhere in the basin within 24 h
  none     no rain, no NWM melt: NWM makes the spike without water input in either model's forcing

    spike_input.py --runs '<runs>/t2m4-{gage}' --qa '<score>/t2m4/{gage}' --gages G1,G2,... --out spikes.csv
"""
import argparse
import ast
import json
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
import xarray as xr

MMH = 1.0 / 3.6e6  # 1 mm/h in m/s


def window_max(x: np.ndarray, t: int, w: int) -> float:
    return float(x[max(t - w, 0):t + 1].max())


def main():
    ap = argparse.ArgumentParser()
    for k in ("runs", "qa", "gages", "out"):
        ap.add_argument("--" + k, required=True)
    a = ap.parse_args()
    rows, cats_out = [], []
    for g in a.gages.split(","):
        run = Path(a.runs.format(gage=g))
        bd = run / "bundle"
        m = json.loads((bd / "meta.json").read_text())
        n, cats = m["n_steps"], [c["id"] for c in m["catchments"]]
        t0 = datetime.fromisoformat(m["start_time"])
        k0 = int((datetime(2019, 10, 1) - t0).total_seconds() // 3600)
        k1 = int((datetime(2021, 9, 30, 23) - t0).total_seconds() // 3600)
        ser = np.fromfile(bd / "series.f64", "<f8").reshape(len(cats), 3, n)
        noah = np.fromfile(bd / "noah.f64", "<f8").reshape(len(cats), 3, n)
        assert m["noah_vars"] == ["QINSUR", "EVAPOTRANS", "SNEQV"], m["noah_vars"]
        comp = np.fromfile(run / "surface" / "components.f64", "<f8").reshape(len(cats), 2, n)
        times = pd.date_range(t0, periods=n, freq="h")[k0:k1 + 1]
        # NWM land output: 3-hourly, area-weighted per divide; melt per 3 h -> hourly series (3h total at the step)
        lds = xr.open_dataset(Path(m["nwm_dir"]) / [f for f in sorted(p.name for p in Path(m["nwm_dir"]).iterdir())
                                                    if f.startswith("nwm_ldasout")][0])
        lc = {c: i for i, c in enumerate(lds.cat_id.values)}
        ltime = pd.DatetimeIndex(lds.time.values)
        melt3 = lds.MELT_3h.values  # (time, cat)
        swe3 = lds.SNEQV.values
        info = json.loads((Path(a.qa.format(gage=g)) / "info.json").read_text())
        qa = info.get("qa_flag", {})
        qa = ast.literal_eval(qa) if isinstance(qa, str) else qa
        pw = ser[:, 2, k0:k1 + 1]  # mm/h
        p_basin = pw.max(axis=0)
        for i, c in enumerate(cats):
            if qa.get(c, False) or c not in lc:
                continue
            q = ser[i, 0, k0:k1 + 1]
            if not np.isfinite(q).all() or q.mean() <= 0:
                continue
            sfc = comp[i, 0, k0:k1 + 1]
            qin = noah[i, 0, k0:k1 + 1] / MMH
            nswe = noah[i, 2, k0:k1 + 1]
            p = pw[i]
            # NWM melt as an hourly series: each 3-hour total placed at its time stamp, 0 elsewhere
            j = lc[c]
            mser = pd.Series(melt3[:, j], index=ltime).reindex(times).fillna(0.0).to_numpy()
            sser = pd.Series(swe3[:, j], index=ltime).reindex(times, method="ffill").to_numpy()
            dq, dsf = np.diff(q), np.diff(sfc)
            thr = np.quantile(dq, 0.99)
            sp = np.flatnonzero((dq >= thr) & (dq > 0)) + 1
            sp = sp[(sp >= 72) & (sp < len(q) - 3)]
            if len(sp) < 5:
                continue
            for t in sp:
                r = {"gage": g, "cat_id": c, "group": info.get("class"), "t": str(times[t]),
                     "qin24": window_max(qin, t, 24) > 0.1, "p24": window_max(p, t, 24) > 0.1,
                     "p72": window_max(p, t, 72) > 0.1, "pbas24": window_max(p_basin, t, 24) > 0.1,
                     "psum24": float(p[t - 24:t + 1].sum()), "qinsum24": float(qin[t - 24:t + 1].sum()),
                     "nmelt24": float(mser[t - 24:t + 1].sum()) > 1.0, "noah_swe": float(nswe[t]) > 1.0,
                     "nwm_swe": float(sser[t]) > 1.0 if np.isfinite(sser[t]) else False,
                     "sfc": bool(dsf[t - 1] > 0.5 * dq[t - 1]), "month": int(times[t].month),
                     "rise_rel": float(dq[t - 1] / q.mean())}
                if r["qin24"]:
                    k = "input"
                elif r["p24"]:
                    k = "held_snow" if r["noah_swe"] else "held"
                elif r["nmelt24"]:
                    k = "nwmmelt"
                elif r["p72"]:
                    k = "late"
                elif r["pbas24"]:
                    k = "nearby"
                else:
                    k = "none"
                r["kind"] = k
                rows.append(r)
            cats_out.append({"gage": g, "cat_id": c, "group": info.get("class"),
                             "p_mm_yr": float(p.sum() / 2), "qin_mm_yr": float(qin.sum() / 2)})
    d = pd.DataFrame(rows)
    d.to_csv(a.out, index=False)
    cd = pd.DataFrame(cats_out)
    kinds = ["input", "held", "held_snow", "nwmmelt", "late", "nearby", "none"]
    # per catchment shares, then the mean over catchments per class (every catchment weighs the same)
    sh = (d.groupby(["group", "gage", "cat_id"]).kind.value_counts(normalize=True).unstack(fill_value=0.0)
          .reindex(columns=kinds, fill_value=0.0))
    print(f"{d.cat_id.nunique()} catchments, {d.gage.nunique()} basins, {len(d)} spikes; held-out WY2020-21")
    print("\nPrecipitation vs Noah-OWP input, mm/yr (median over catchments):")
    print(cd.groupby("group")[["p_mm_yr", "qin_mm_yr"]].median().round(0).to_string())
    print("\nShare of NWM spikes by kind (mean over catchments):")
    tab = sh.groupby(level="group").mean()
    tab.loc["all"] = sh.mean()
    tab["n_cat"] = sh.groupby(level="group").size().reindex(tab.index).fillna(len(sh)).astype(int)
    print(tab.round(3).to_string())
    noin = d[d.kind != "input"]
    print("\nSpikes without Noah input: share carried by NWM's surface part, by kind")
    print(noin.groupby("kind").sfc.mean().round(3).to_string())
    print("\nRise size / mean target flow (median) and share of the summed rise, by kind:")
    rs = d.groupby("kind").rise_rel.agg(["median", "sum"])
    rs["share_of_rise"] = rs["sum"] / rs["sum"].sum()
    print(rs[["median", "share_of_rise"]].round(3).to_string())
    print("by class, share of the summed rise:")
    rc = d.groupby(["group", "kind"]).rise_rel.sum().unstack(fill_value=0.0).reindex(columns=kinds, fill_value=0.0)
    print(rc.div(rc.sum(axis=1), axis=0).round(3).to_string())
    print("\nSpikes without Noah input, by month (share of those spikes):")
    print(noin.month.value_counts(normalize=True).sort_index().round(3).to_string())
    print("\nSpikes without Noah input: by class and kind, NWM snowpack present (share)")
    print(noin.groupby(["group", "kind"]).nwm_swe.mean().round(2).to_string())


if __name__ == "__main__":
    main()
