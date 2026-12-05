#!/usr/bin/env python3
"""X3.18 / Q3.11: optimizer bake-off under M4's objective, kernel only (`cfe-calib calibrate`).

Arms (1,503 evaluations per catchment and seed: the start point + 1,502; seeds 1-3, best seed per catchment
by the calibration objective, as ngencal's calibrate step):

  arm    [run] keys                              what it is
  DDS    optimizer = "dds", dds_r = 0.2          M4's search (seeds 4-6 too, picked as DDSb: the seed noise)
  NSGA2  optimizer = "nsga2", pop_size = 50      NSGA-II on the scalar objective (optim.rs)
  SA     optimizer = "sa" (sa_init 50,           simulated annealing (optim.rs `sa`)
         sa_t_ratio 1e-4, sa_step 0.3)
  DDSR   optimizer = "dds_r", dds_restarts = 3   DDS restarted from the incumbent, 501 + 501 + 500 candidates

Every arm uses M4's objective from each t2m4 run's stage2.toml (flow_metric nmae, vol_weight / vol_tolerance,
kge_et with et_weight / et_tolerance) and its [params.CFE] ranges. `calibrate` has no cluster terms, so surface
form m (D1.6) is off in every arm: like-for-like with each other, not with the Mac's M4 (which ran `cluster`).

    bakeoff.py prep  --src '<main>/runs/x04_t2/t2m4-{gage}' --gages B-dev --work <dir>
    bakeoff.py run   --work <dir> --kernel rust/target/release/cfe-calib --arms DDS,NSGA2,SA,DDSR --seeds 1,2,3 \
                     [--gages ...] [--threads 4]
    bakeoff.py pick  --work <dir> --arms DDS,NSGA2,SA,DDSR --seeds 1,2,3 [--name DDSb]
    bakeoff.py curves --work <dir> --arms DDS,NSGA2,SA,DDSR --seeds 1,2,3 --out <dir>

`prep` per gage, into <work>/<gage>/:
  bundle/          symlinks to the t2m4 bundle's series, meta.json with `fixed_params` pointing at the local copy
                   of the run's stage 1 file (the Mac path doesn't exist here; it only adds Noah columns)
  config_<arm>.toml from the run's stage2.toml: [run] with iterations = 1502 and the arm's optimizer keys

`run` calls `calibrate ... --no-checkpoint --no-realization` (one job at a time, --threads catchments in parallel) and then
gzips history.csv to history.csv.gz (the original is removed after the compressed copy is written and read back).
`curves` writes the median best-so-far calibration objective by evaluation count per arm (median over
catchment x seed, and over catchments of the best seed's run) from the history files.
"""
import argparse
import gzip
import json
import os
import re
import shutil
import subprocess
import sys
import time
import tomllib
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
SETS = ROOT / "ngencal" / "benchmarks" / "sets.toml"
EVALS = 1503
ARMS = {
    "DDS": {"optimizer": "dds"},
    "NSGA2": {"optimizer": "nsga2", "pop_size": 50},
    "SA": {"optimizer": "sa", "sa_init": 50, "sa_t_ratio": 1e-4, "sa_step": 0.3},
    "DDSR": {"optimizer": "dds_r", "dds_restarts": 3},
}
MAC_RUN = re.compile(r"^/Users/[^/]+/cal/ngencal/workspace/runs/[^/]+/")


def gage_list(spec: str) -> list[str]:
    sets = tomllib.loads(SETS.read_text())
    out = []
    for tok in spec.split(","):
        out += sets[tok]["gages"] if tok in sets else [tok]
    return out


def toml_value(v) -> str:
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, str):
        return json.dumps(v)
    if isinstance(v, float):
        return repr(v)
    if isinstance(v, list):
        return "[" + ", ".join(toml_value(x) for x in v) + "]"
    return str(v)


def write_config(path: Path, run: dict, params: dict):
    lines = ["[run]"] + [f"{k} = {toml_value(v)}" for k, v in run.items()] + ["", "[params.CFE]"]
    lines += [f"{k} = {toml_value(v)}" for k, v in params.items()]
    path.write_text("\n".join(lines) + "\n")


def local_path(p: str, src: Path) -> str:
    """A Mac run path (…/runs/t2m4-<gage>/x) -> the same file in the synced run folder."""
    return str(src / MAC_RUN.sub("", p)) if MAC_RUN.match(p) else p


def gages_in(work: Path, spec: str | None) -> list[str]:
    return gage_list(spec) if spec else sorted(p.name for p in work.iterdir() if (p / "prep.json").exists())


# ---------------------------------------------------------------- prep
def prep(a):
    work = Path(a.work)
    for gage in gage_list(a.gages):
        src = Path(a.src.format(gage=gage))
        d = work / gage
        (d / "bundle").mkdir(parents=True, exist_ok=True)
        meta = json.loads((src / "bundle" / "meta.json").read_text())
        fx = meta.get("fixed_params")
        if fx:
            fx = local_path(fx, src)
            if not Path(fx).exists():
                raise SystemExit(f"{gage}: fixed_params {fx} not found")
            meta["fixed_params"] = fx
        (d / "bundle" / "meta.json").write_text(json.dumps(meta, indent=1))
        for f in ("series.f64", "noah.f64"):
            link = d / "bundle" / f
            if not link.exists():
                link.symlink_to(src / "bundle" / f)
        cfg = tomllib.loads((src / "stage2.toml").read_text())
        run = dict(cfg["run"])
        if run.get("fixed_params"):
            run["fixed_params"] = meta["fixed_params"]
        elif meta.get("fixed_params"):
            raise SystemExit(f"{gage}: bundle has fixed_params but stage2.toml doesn't")
        for k in ("flow_metric", "vol_weight", "vol_tolerance", "objective", "et_weight", "et_tolerance"):
            if k not in run:
                raise SystemExit(f"{gage}: stage2.toml has no {k}: not an M4 run?")
        run.pop("seed", None)  # set per run with --seed
        run["iterations"] = EVALS - 1
        for arm, keys in ARMS.items():
            write_config(d / f"config_{arm}.toml", {**run, **keys}, cfg["params"]["CFE"])
        info = {"gage": gage, "src": str(src), "n_cat": len(meta["catchments"]), "fixed_params": meta.get("fixed_params"),
                "objective": {k: run[k] for k in ("objective", "et_weight", "et_tolerance", "flow_metric", "vol_weight", "vol_tolerance")}}
        (d / "prep.json").write_text(json.dumps(info, indent=1))
        print(f"{gage}: {info['n_cat']} catchments; {info['objective']}")


# ---------------------------------------------------------------- run
def gzip_history(od: Path):
    h, z = od / "history.csv", od / "history.csv.gz"
    if not h.exists():
        return
    with open(h, "rb") as fi, gzip.open(z, "wb", compresslevel=6) as fo:
        shutil.copyfileobj(fi, fo, 1 << 22)
    with gzip.open(z, "rb") as f:  # read back before removing the original
        n = sum(len(b) for b in iter(lambda: f.read(1 << 22), b""))
    if n != h.stat().st_size:
        raise SystemExit(f"{z}: decompressed size {n} != {h.stat().st_size}")
    h.unlink()


def run_one(a, gage: str, arm: str, seed: int) -> str:
    d = Path(a.work) / gage
    od = d / "runs" / f"{arm}_seed{seed}"
    if (od / "best_params.csv").exists():
        gzip_history(od)
        return f"{gage} {arm} seed {seed}: done before"
    if od.exists():
        raise SystemExit(f"{od} exists without best_params.csv (interrupted run): remove it and rerun")
    t0 = time.time()
    cmd = [a.kernel, "calibrate", d / f"config_{arm}.toml", "--bundle", d / "bundle", "--name", od.name,
           "--out-root", d / "runs", "--repo", d, "--seed", seed, "--threads", a.threads, "--no-checkpoint", "--no-realization"]
    r = subprocess.run(list(map(str, cmd)), capture_output=True, text=True)
    if r.returncode:
        raise SystemExit(f"{gage} {arm} seed {seed}: {r.stderr.strip()[-800:]}")
    gzip_history(od)
    return f"{gage} {arm} seed {seed}: {time.time() - t0:.1f} s"


def run(a):
    work = Path(a.work)
    jobs = [(g, arm, int(s)) for g in gages_in(work, a.gages) for arm in a.arms.split(",") for s in a.seeds.split(",")]
    t0 = time.time()
    for j in jobs:
        print(run_one(a, *j), flush=True)
    print(f"{len(jobs)} gage-arm-seeds in {time.time() - t0:.0f} s")


# ---------------------------------------------------------------- pick
def pick(a):
    work = Path(a.work)
    seeds = [int(s) for s in a.seeds.split(",")]
    for arm in a.arms.split(","):
        name = a.name or arm
        for g in gages_in(work, a.gages):
            d = work / g
            per = {}
            for s in seeds:
                f = d / "runs" / f"{arm}_seed{s}" / "best_params.csv"
                if not f.exists():
                    break
                per[s] = pd.read_csv(f)
            if len(per) != len(seeds):
                print(f"{name} {g}: unfinished; skipped", file=sys.stderr)
                continue
            # as ngencal/steps/kernel.py calibrate(): per catchment the seed with the best objective
            stack = pd.concat([df.assign(seed=s) for s, df in per.items()])
            best = stack.sort_values("kge", ascending=False, kind="stable").groupby("cat_id", sort=False).head(1).set_index("cat_id")
            best = best.reindex(per[seeds[0]].cat_id)
            od = work / "arms" / name / g
            od.mkdir(parents=True, exist_ok=True)
            best.reset_index().drop(columns="seed").to_csv(od / "best_params.csv", index=False)
            best[["seed"]].to_csv(od / "best_seed.csv")
            shutil.copy(d / f"config_{arm}.toml", od / "config.toml")
        print(f"{name}: picked")


# ---------------------------------------------------------------- curves
def read_best_so_far(f: Path) -> pd.DataFrame:
    """history -> best_kge as [iteration x cat_id]."""
    h = pd.read_csv(f, usecols=["iteration", "cat_id", "best_kge"])
    return h.pivot(index="iteration", columns="cat_id", values="best_kge")


def curves(a):
    work, out = Path(a.work), Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    seeds = [int(s) for s in a.seeds.split(",")]
    rows = []
    for arm in a.arms.split(","):
        per_seed, best_of = [], []
        for g in gages_in(work, a.gages):
            d = work / g
            mats = {}
            for s in seeds:
                mats[s] = read_best_so_far(d / "runs" / f"{arm}_seed{s}" / "history.csv.gz")
            per_seed += [m for m in mats.values()]
            # best seed by final objective, per catchment; its curve
            fin = pd.DataFrame({s: m.iloc[-1] for s, m in mats.items()})
            pick_s = fin.idxmax(axis=1)
            best_of.append(pd.DataFrame({c: mats[s][c] for c, s in pick_s.items()}))
        ps = pd.concat(per_seed, axis=1).replace(-np.inf, np.nan)
        bo = pd.concat(best_of, axis=1).replace(-np.inf, np.nan)
        for n_eval, (r1, r2) in enumerate(zip(ps.itertuples(index=False), bo.itertuples(index=False)), 1):
            rows.append({"arm": arm, "evaluations": n_eval, "median_per_seed": float(np.nanmedian(r1)),
                         "median_best_seed": float(np.nanmedian(r2)), "n_cat_seed": ps.shape[1], "n_cat": bo.shape[1]})
        print(f"{arm}: {ps.shape[1]} catchment-seeds, final median {np.nanmedian(ps.iloc[-1]):.4f}; best seed {np.nanmedian(bo.iloc[-1]):.4f}")
    pd.DataFrame(rows).to_csv(out / "convergence.csv", index=False, float_format="%.6g")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("prep")
    p.add_argument("--src", required=True)
    p.add_argument("--gages", required=True)
    p.add_argument("--work", required=True)
    r = sub.add_parser("run")
    r.add_argument("--work", required=True)
    r.add_argument("--kernel", required=True)
    r.add_argument("--arms", default="DDS,NSGA2,SA,DDSR")
    r.add_argument("--seeds", default="1,2,3")
    r.add_argument("--gages")
    r.add_argument("--threads", type=int, default=4)
    k = sub.add_parser("pick")
    k.add_argument("--work", required=True)
    k.add_argument("--arms", default="DDS,NSGA2,SA,DDSR")
    k.add_argument("--seeds", default="1,2,3")
    k.add_argument("--gages")
    k.add_argument("--name", help="arm name to write (default: the arm)")
    c = sub.add_parser("curves")
    c.add_argument("--work", required=True)
    c.add_argument("--arms", default="DDS,NSGA2,SA,DDSR")
    c.add_argument("--seeds", default="1,2,3")
    c.add_argument("--gages")
    c.add_argument("--out", required=True)
    a = ap.parse_args()
    {"prep": prep, "run": run, "pick": pick, "curves": curves}[a.cmd](a)


if __name__ == "__main__":
    main()
