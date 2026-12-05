#!/usr/bin/env python3
"""X3.17 / Q3.12: ping-pong calibration (base flow, then events, then all) vs M4, kernel only.

Runs `cfe-calib cluster` (M4's code path, surface form m, D1.6) on the t2m4 bundles in phases:

  arm   phase  free params                                   hours            iterations  starts from
  M4r   1      all 13                                        all              500         template
  PP    1      Cgw, expon, max_gw_storage, Klf (GW)          base-flow (X0.7) 125         template
        2      the 9 others (surface/soil)                   event            125         GW locked at phase 1's best
        3      all 13                                        all              248         phases 1 + 2 best
  PPc   1-3    as PP                                         all              as PP       as PP

Evaluations per catchment and seed: M4r 1 + 500 = 501; PP / PPc (1 + 125) + (1 + 125) + (1 + 248) = 501.
M4r is M4 rerun on this machine through the same inputs as PP/PPc, so form m matches across arms (see
`prep`); seeds 4-6 of M4r give a second best-of-3 realization for the seed noise.

    pingpong.py prep  --src '<main>/runs/x04_t2/t2m4-{gage}' --gages G1,G2 --masks <dir> \
                      [--comp-from '<main>/runs/x17/in_{gage}'] --work <dir>
    pingpong.py run   --work <dir> --kernel rust/target/release/cfe-calib --arms M4r,PP,PPc --seeds 1,2,3 \
                      [--gages ...] [--threads 12] [--jobs 1]
    pingpong.py pick  --work <dir> --arms M4r,PP,PPc --seeds 1,2,3 [--name M4r]

`prep` per gage, into <work>/<gage>/:
  bundle/   symlinks to the t2m4 bundle's series, meta.json with `fixed_params` pointing at the local copy of
            the run's stage 1 file (the Mac path doesn't exist here; it only adds Noah columns to the output)
  inputs/   groups.csv + components.f64 (form m). components.f64 is not in the synced t2m4 runs. Where
            --comp-from has one for the same groups.csv it is linked (form m as on the Mac); where no member
            has a lambda > 0 a zero file stands in (not read by the search); otherwise the zero file is used
            and every member lambda is set to 0 (form m off), recorded in form.json.
  config_*.toml per arm and phase, from the run's stage2.toml (objective, flow metric, bands, ranges)

`pick`: per arm and gage, the seed with the best final-phase calibration objective per catchment, and for
clusters with flagged members one seed for the whole cluster (best cluster objective), as ngencal's
calibrate step does. Writes <work>/arms/<arm>/<gage>/best_params.csv + best_seed.csv (scorecard layout).
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
import tomllib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

GW = ["Cgw", "expon", "max_gw_storage", "Klf"]
SURF = ["satdk", "refkdt", "b", "maxsmc", "satpsi", "slope", "Kn", "wltsmc", "alpha_fc"]
ITERS = {"M4r": [500], "PP": [125, 125, 248], "PPc": [125, 125, 248]}
FREE = {"M4r": [None], "PP": [GW, SURF, None], "PPc": [GW, SURF, None]}  # None = all of [params.CFE]
MASK = {"PP": ["baseflow", "event", None], "PPc": [None, None, None], "M4r": [None]}
MAC_RUN = re.compile(r"^/Users/[^/]+/cal/ngencal/workspace/runs/[^/]+/")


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


# ---------------------------------------------------------------- prep
def prep(a):
    work = Path(a.work)
    for gage in a.gages.split(","):
        src = Path(a.src.format(gage=gage))
        d = work / gage
        (d / "bundle").mkdir(parents=True, exist_ok=True)
        (d / "inputs").mkdir(exist_ok=True)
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
        # form m inputs
        shutil.copy(src / "surface" / "groups.csv", d / "inputs" / "groups.csv")
        shutil.copy(src / "surface" / "lambda_none.csv", d / "inputs" / "lambda_none.csv")
        mm = pd.read_csv(src / "surface" / "member_m.csv")
        n_flag = int((mm["lambda"] > 0).sum())
        comp = d / "inputs" / "components.f64"
        cf = Path(a.comp_from.format(gage=gage)) if a.comp_from else None
        size = len(meta["catchments"]) * 2 * meta["n_steps"] * 8
        if comp.exists() or comp.is_symlink():
            comp.unlink()
        if cf and (cf / "components.f64").exists() and (cf / "groups.csv").read_bytes() == (src / "surface" / "groups.csv").read_bytes() \
                and (cf / "components.f64").stat().st_size == size:
            comp.symlink_to(cf / "components.f64")
            form = "m (components from %s)" % cf
            mm.to_csv(d / "inputs" / "member_m.csv", index=False)
        else:
            np.zeros(size // 8, "<f8").tofile(comp)
            if n_flag == 0:
                form = "m (no flagged members: components unused)"
                mm.to_csv(d / "inputs" / "member_m.csv", index=False)
            else:
                form = "off (no components on this machine): member lambdas set to 0"
                mm.assign(**{"lambda": 0.0}).to_csv(d / "inputs" / "member_m.csv", index=False)
        cfg = tomllib.loads((src / "stage2.toml").read_text())
        run = dict(cfg["run"])
        if run.get("fixed_params"):
            run["fixed_params"] = meta["fixed_params"]
        params = cfg["params"]["CFE"]
        missing = set(GW + SURF) ^ set(params)
        if missing:
            raise SystemExit(f"{gage}: [params.CFE] differs from the 13 expected: {missing}")
        for arm in ITERS:
            for ph, (it, free, msk) in enumerate(zip(ITERS[arm], FREE[arm], MASK[arm]), 1):
                r = dict(run, iterations=it)
                if msk:
                    r.update(hour_mask=str(Path(a.masks).resolve() / gage), mask_select=msk, mask_min_hours=a.min_hours)
                if ph > 1:
                    r["init_from"] = str(d / "init" / f"{arm}_seed{{seed}}_p{ph}.csv")
                p = {k: v for k, v in params.items() if free is None or k in free}
                write_config(d / f"config_{arm}_p{ph}.toml", r, p)
        info = {"gage": gage, "src": str(src), "form": form, "flagged_members": n_flag, "n_cat": len(meta["catchments"]),
                "fixed_params": meta.get("fixed_params")}
        (d / "form.json").write_text(json.dumps(info, indent=1))
        print(f"{gage}: {len(meta['catchments'])} catchments, {n_flag} flagged; form {form}")


# ---------------------------------------------------------------- run
def cfe_cols(df: pd.DataFrame) -> list[str]:
    return [c for c in df.columns if c.startswith("CFE.")]


def run_one(a, gage: str, arm: str, seed: int) -> str:
    work = Path(a.work)
    d = work / gage
    out = d / "runs" / f"{arm}_seed{seed}"
    t0 = time.time()
    n_ph = len(ITERS[arm])
    for ph in range(1, n_ph + 1):
        od = out / f"p{ph}"
        if (od / "best_params.csv").exists():
            continue
        cfg_text = (d / f"config_{arm}_p{ph}.toml").read_text().replace("{seed}", str(seed))
        if ph > 1:
            # phase ph starts from the merged best of the earlier phases (CFE columns only)
            (d / "init").mkdir(exist_ok=True)
            merged = None
            for q in range(1, ph):
                bp = pd.read_csv(out / f"p{q}" / "best_params.csv")
                bp = bp[["cat_id"] + cfe_cols(bp)].set_index("cat_id")
                # later phases win for the columns they calibrated
                merged = bp if merged is None else merged.drop(columns=[c for c in bp.columns if c in merged.columns]).join(bp, how="outer")
            merged.reset_index().to_csv(d / "init" / f"{arm}_seed{seed}_p{ph}.csv", index=False, float_format="%.17g")
        od.mkdir(parents=True, exist_ok=True)
        cfg = od / "config.toml"
        cfg.write_text(cfg_text)
        cmd = [a.kernel, "cluster", cfg, "--bundle", d / "bundle", "--inputs", d / "inputs",
               "--lambdas", d / "inputs" / "lambda_none.csv", "--member-lambdas", d / "inputs" / "member_m.csv",
               "--out", od, "--seed", seed, "--threads", a.threads, "--repo", d]
        r = subprocess.run(list(map(str, cmd)), capture_output=True, text=True)
        (od / "run.log").write_text(r.stdout + r.stderr)
        if r.returncode:
            raise SystemExit(f"{gage} {arm} seed {seed} p{ph}: {r.stderr.strip()[-500:]}")
    return f"{gage} {arm} seed {seed}: {time.time() - t0:.1f} s"


def run(a):
    work = Path(a.work)
    gages = a.gages.split(",") if a.gages else sorted(p.name for p in work.iterdir() if (p / "form.json").exists())
    jobs = [(g, arm, int(s)) for g in gages for arm in a.arms.split(",") for s in a.seeds.split(",")]
    t0 = time.time()
    with ThreadPoolExecutor(max_workers=a.jobs) as ex:
        for msg in ex.map(lambda j: run_one(a, *j), jobs):
            print(msg, flush=True)
    print(f"{len(jobs)} gage-arm-seeds in {time.time() - t0:.0f} s")


# ---------------------------------------------------------------- pick
def pick(a):
    work = Path(a.work)
    seeds = [int(s) for s in a.seeds.split(",")]
    for arm in a.arms.split(","):
        name = a.name or arm
        for d in sorted(p for p in work.iterdir() if (p / "form.json").exists()):
            last = f"p{len(ITERS[arm])}"
            per_seed, obj = {}, {}
            for s in seeds:
                od = d / "runs" / f"{arm}_seed{s}" / last
                if not (od / "best_params.csv").exists():
                    break
                per_seed[s] = pd.read_csv(od / "best_params.csv")
                obj[s] = pd.read_csv(od / "cluster_objective.csv").set_index("group")
            if len(per_seed) != len(seeds):
                print(f"{name} {d.name}: unfinished; skipped", file=sys.stderr)
                continue
            # as ngencal/steps/kernel.py calibrate()
            stack = pd.concat([df.assign(seed=s) for s, df in per_seed.items()])
            best = stack.sort_values("kge", ascending=False).groupby("cat_id", sort=False).head(1).set_index("cat_id")
            g = pd.read_csv(d / "inputs" / "groups.csv").set_index("cat_id")
            o = pd.DataFrame({s: x.objective for s, x in obj.items()})
            lam = obj[seeds[0]].lambda_mean
            grouped = lam[lam > 0].index
            pk = o.loc[grouped].dropna(how="all").idxmax(axis=1)
            st = stack.set_index("cat_id")
            for grp, s in pk.items():
                mem = g.index[g.group == grp].intersection(best.index)
                rows = st[st.seed == s].loc[mem]
                best.loc[mem, rows.columns] = rows
            best = best.reindex(per_seed[seeds[0]].cat_id)
            od = work / "arms" / name / d.name
            od.mkdir(parents=True, exist_ok=True)
            best.reset_index().drop(columns="seed").to_csv(od / "best_params.csv", index=False)
            best[["seed"]].to_csv(od / "best_seed.csv")
        print(f"{name}: picked")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("prep")
    p.add_argument("--src", required=True)
    p.add_argument("--gages", required=True)
    p.add_argument("--masks", required=True)
    p.add_argument("--comp-from")
    p.add_argument("--work", required=True)
    p.add_argument("--min-hours", type=int, default=200)
    r = sub.add_parser("run")
    r.add_argument("--work", required=True)
    r.add_argument("--kernel", required=True)
    r.add_argument("--arms", default="M4r,PP,PPc")
    r.add_argument("--seeds", default="1,2,3")
    r.add_argument("--gages")
    r.add_argument("--threads", type=int, default=12)
    r.add_argument("--jobs", type=int, default=1)
    k = sub.add_parser("pick")
    k.add_argument("--work", required=True)
    k.add_argument("--arms", default="M4r,PP,PPc")
    k.add_argument("--seeds", default="1,2,3")
    k.add_argument("--name", help="arm name to write (default: the arm)")
    a = ap.parse_args()
    {"prep": prep, "run": run, "pick": pick}[a.cmd](a)


if __name__ == "__main__":
    main()
