"""Calibration-year configurations: does what a basin is calibrated on (wet years, dry years, both)
decide how it does on the years it never saw?

For each finished ngencal run: rank water years 2018-21 by NWM's basin inflow volume (from the run's
bundle, series OBS), then calibrate the run's screened CFE parameters (same objective, 500 DDS
iterations, seed 1) with the Rust kernel on:
    dry   the driest year            -> blind: every other year, the wettest reported
    wet   the wettest year           -> blind: every other year, the driest reported
    mixed an adjacent pair with one wet and one dry year (top two vs bottom two) -> blind: the other two
          (skipped when no adjacent pair mixes)
    std   WY2018-19, the sweep's own window (reference; same code path)
Each configuration gets its own bundle (the calibration window and its ET sum live in the bundle),
made from the run's saved Noah outputs. Every water year is then scored on its own.

usage: python scripts/year_configs.py --runs ~/cal/ngencal/workspace/runs --gages 10321590 06853800 ...
           --out ~/cal/yearcfg --cfe-calib <binary> --threads 4
       [--configs y1819=2018-2019 y1820=2018-2020 ...]   explicit windows instead of dry/wet/mixed/std
       [--split dev --split-file split.csv]              instead of --gages: every finished run on that side
Writes <out>/<gage>/<config>/{config.toml, bundle/, seed1/, score_WY<y>.csv} and <out>/results.csv:
one row per gage, config and water year: role (calib/blind), NWM volume rank, median flow KGE vs NWM
over QA-passing catchments.
"""

import argparse
import json
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
from ngencal.method import to_toml  # noqa: E402

YEARS = [2018, 2019, 2020, 2021]


def wy_window(y0, y1):
    return f"{y0 - 1}-10-01", f"{y1}-09-30 23:00"


def wy_volumes(bundle: Path) -> dict:
    """NWM basin inflow summed per water year (m3/s-hours; only the ranking matters)."""
    meta = json.loads((bundle / "meta.json").read_text())
    n, cats = meta["n_steps"], meta["catchments"]
    s = np.fromfile(bundle / "series.f64", dtype="<f8").reshape(len(cats), 3, n)
    obs = np.nansum(s[:, 0, :], axis=0)
    t = pd.to_datetime(meta["start_time"]) + pd.to_timedelta(np.arange(n), unit="h")
    wy = t.year + (t.month >= 10)
    return {y: float(obs[wy == y].sum()) for y in YEARS}


def configs(vol: dict) -> dict:
    order = sorted(YEARS, key=lambda y: vol[y])  # dry -> wet
    dry, wet = order[0], order[-1]
    out = {"std": [2018, 2019], "dry": [dry], "wet": [wet]}
    low, high = set(order[:2]), set(order[2:])
    for y in YEARS[:-1]:
        pair = {y, y + 1}
        if pair & low and pair & high:
            out["mixed"] = [y, y + 1]
            break
    return out


def run(cmd, log: Path):
    with open(log, "a") as f:
        f.write("$ " + " ".join(map(str, cmd)) + "\n")
        f.flush()
        r = subprocess.run([str(c) for c in cmd], stdout=f, stderr=subprocess.STDOUT)
    if r.returncode != 0:
        raise RuntimeError(f"{Path(str(cmd[1])).name} failed (exit {r.returncode}); see {log}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", required=True)
    ap.add_argument("--gages", nargs="+", default=[])
    ap.add_argument("--configs", nargs="*", default=[], help="NAME=Y0-Y1 calibration windows (water years)")
    ap.add_argument("--split", choices=["dev", "confirm"])
    ap.add_argument("--split-file")
    ap.add_argument("--out", required=True)
    ap.add_argument("--cfe-calib", required=True)
    ap.add_argument("--threads", type=int, default=4)
    a = ap.parse_args()
    out = Path(a.out).expanduser()
    out.mkdir(parents=True, exist_ok=True)
    res_f = out / "results.csv"
    done = set(pd.read_csv(res_f, dtype={"gage": str}).gage) if res_f.exists() else set()
    gages = list(a.gages)
    if a.split:
        sp = pd.read_csv(a.split_file, dtype=str)
        gages += [g for g in sp[sp.split == a.split].gage if g not in gages]
    explicit = {}
    for c in a.configs:
        name, yy = c.split("=")
        y0, y1 = map(int, yy.split("-"))
        explicit[name] = list(range(y0, y1 + 1))
    for g in gages:
        rd = Path(a.runs).expanduser() / f"sweep-{g}"
        if g in done:
            continue
        if not (rd / "bundle" / "meta.json").exists():
            print(f"{g}: no finished run, skipped", flush=True)
            continue
        base = tomllib.loads((rd / "stage2.toml").read_text())
        noah = rd / "work" / "outputs" / ("noah_snow" if (rd / "work" / "outputs" / "noah_snow").exists() else "noah_baseline")
        vol = wy_volumes(rd / "bundle")
        rank = {y: i + 1 for i, y in enumerate(sorted(YEARS, key=lambda y: vol[y]))}  # 1 = driest
        tc = pd.read_csv(Path(base["run"]["nwm_dir"]) / "target_check.csv").set_index("divide_id")["flag"]
        rows = []
        for name, cal in (explicit or configs(vol)).items():
            cd = out / g / name
            cd.mkdir(parents=True, exist_ok=True)
            log = cd / "log.txt"
            cfg = json.loads(json.dumps(base))
            cfg["run"]["score_start"], cfg["run"]["score_end"] = wy_window(cal[0], cal[-1])
            cfg_f = cd / "config.toml"
            cfg_f.write_text(f"# year configuration {name} of {rd / 'stage2.toml'}\n" + to_toml(cfg))
            b = cd / "bundle"
            if not (b / "meta.json").exists():
                if b.exists():
                    shutil.rmtree(b)  # this script's own unfinished bundle
                run([sys.executable, REPO / "rust" / "validation" / "make_bundle.py", cfg_f, noah, b], log)
            if not (cd / "seed1" / "best_params.csv").exists():
                run([a.cfe_calib, "calibrate", cfg_f, "--bundle", b, "--name", "seed1", "--out-root", cd,
                     "--repo", "/", "--seed", 1, "--threads", a.threads], log)
            for y in YEARS:
                f = cd / f"score_WY{y}.csv"
                s0, s1 = wy_window(y, y)
                run([a.cfe_calib, "score", "--bundle", b, "--config", cfg_f, "--params", cd / "seed1" / "best_params.csv",
                     "--start", s0, "--end", s1, "--out", f], log)
                sc = pd.read_csv(f).set_index("cat_id")
                ok = [c for c in sc.index if not bool(tc.get(c, True))]
                rows.append({"gage": g, "config": name, "cal_years": "+".join(map(str, cal)), "wy": y,
                             "role": "calib" if y in cal else "blind", "wet_rank": rank[y],
                             "kge": round(float(sc.loc[ok, "kge"].median()), 4)})
            shutil.rmtree(b)  # the bundle is rebuilt in seconds if needed; keeps the Mac's disk use small
        pd.DataFrame(rows).to_csv(res_f, mode="a", header=not res_f.exists(), index=False)
        r = pd.DataFrame(rows)
        brief = r[r.role == "blind"].groupby("config").kge.median().round(2).to_dict()
        print(f"{g}: wet ranks {rank}; blind-year median KGE {brief}", flush=True)


if __name__ == "__main__":
    main()
