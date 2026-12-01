"""Screening at the calibrated optimum (test 2 of the all-13 question).

ngencal screens with global Morris over the full ranges, before calibration. This measures each CFE
parameter's sensitivity at the all-13 optimum instead: per catchment, nudge one parameter at a time by
+/- STEP of its range (unit space; log parameters in log space) and record |change in bounded flow KGE|
/ STEP over the calibration years (kernel score). Then the same keep rule as ngencal: median over the
basin's catchments >= keep_frac x the top parameter's, at least keep_min kept.

Writes <variant>/<gage>/rescreen.csv (median sensitivity per parameter) and selected.txt.
  python scripts/brief/rescreen.py --variant <variant_sweep output> --runs <ngencal workspace>/runs \
      --cfe-calib <cfe-calib binary>
"""

import argparse
import subprocess
import tomllib
from pathlib import Path

import numpy as np
import pandas as pd

STEP = 0.1


def bkge(k):
    k = np.asarray(k, float)
    return np.where(np.isfinite(k), k / (2 - k), -1.0)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--variant", required=True)
    ap.add_argument("--runs", required=True)
    ap.add_argument("--cfe-calib", required=True)
    ap.add_argument("--keep-frac", type=float, default=0.05)
    ap.add_argument("--keep-min", type=int, default=5)
    a = ap.parse_args()
    for gd in sorted(p for p in Path(a.variant).iterdir() if (p / "best_params.csv").exists()):
        g = gd.name
        if (gd / "selected.txt").exists():
            continue
        cfg_f = gd / "config.toml"
        cfg = tomllib.loads(cfg_f.read_text())
        rng = cfg["params"]["CFE"]
        bundle = Path(a.runs) / f"sweep-{g}" / "bundle"
        t0, t1 = cfg["run"]["score_start"], cfg["run"]["score_end"]
        best = pd.read_csv(gd / "best_params.csv").set_index("cat_id")
        cols = [f"CFE.{n}" for n in rng]
        best = best[cols]
        tmp = gd / "_rescreen"
        tmp.mkdir(exist_ok=True)

        def score(df):
            pf, sf = tmp / "p.csv", tmp / "s.csv"
            df.to_csv(pf)
            subprocess.run([a.cfe_calib, "score", "--bundle", bundle, "--config", cfg_f, "--params", pf,
                            "--start", t0, "--end", t1, "--out", sf], check=True, capture_output=True)
            return bkge(pd.read_csv(sf).set_index("cat_id").reindex(df.index)["kge"])

        def to_u(n, v):
            lo, hi = rng[n][0], rng[n][1]
            log = len(rng[n]) > 2 and rng[n][2] == "log"
            return (np.log(v) - np.log(lo)) / (np.log(hi) - np.log(lo)) if log else (v - lo) / (hi - lo)

        def from_u(n, u):
            lo, hi = rng[n][0], rng[n][1]
            log = len(rng[n]) > 2 and rng[n][2] == "log"
            return np.exp(np.log(lo) + u * (np.log(hi) - np.log(lo))) if log else lo + u * (hi - lo)

        b0 = score(best)
        sens = {}
        for n in rng:
            u = np.clip(to_u(n, best[f"CFE.{n}"].to_numpy()), 0, 1)
            effs = []
            for d in (STEP, -STEP):
                u2 = np.clip(u + d, 0, 1)
                du = np.abs(u2 - u)
                df = best.copy()
                df[f"CFE.{n}"] = from_u(n, u2)
                with np.errstate(divide="ignore", invalid="ignore"):
                    effs.append(np.where(du > 1e-9, np.abs(score(df) - b0) / du, np.nan))
            sens[n] = np.nanmean(np.vstack(effs), axis=0)
        s = pd.DataFrame(sens, index=best.index)
        s.to_csv(gd / "rescreen_per_catchment.csv")
        med = s.median().sort_values(ascending=False)
        keep = med[med >= a.keep_frac * med.iloc[0]].index.tolist()
        for n in med.index:
            if len(keep) >= a.keep_min:
                break
            if n not in keep:
                keep.append(n)
        med.rename("median_sensitivity").to_csv(gd / "rescreen.csv")
        (gd / "selected.txt").write_text("\n".join(keep) + "\n")
        for f in tmp.iterdir():
            f.unlink()
        tmp.rmdir()
        print(g, len(keep), " ".join(keep), flush=True)


if __name__ == "__main__":
    main()
