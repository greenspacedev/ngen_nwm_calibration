"""Where does the time go in one NextGen calibration iteration?

Experiments (all on the Provo basin template, baseline parameters):
  A  component breakdown, one catchment, 5 yr: SLOTH only (framework floor), SLOTH+CFE,
     Noah only, full model; and output variants (all outputs / Q_OUT only / none)
  B  fixed per-process cost: full model for 1 day
  C  parallel scaling: one 53-catchment iteration at several process counts
  D  callgrind: function-level profile of a 1 yr full-model run (needs ngiab-prof:local)
  E  simulated vs scored years: full iteration with end_time cut at the end of scoring
  F  ngen-parallel (MPI, 12 ranks, cache on) vs the per-catchment pool

Usage (from the repo root):
    uv run --no-project --with "pandas,numpy,xarray,netcdf4" python profiling/profile_components.py \
        [--only A,B,...] [--repeats 3]
Writes runs/profile_<date>/ with results.json and a summary.txt.
"""

import argparse
import copy
import json
import os
import re
import shutil
import statistics
import subprocess
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from calibrate import ROOT, ParamSpace, initial_values, load_template, run_ngen, write_realization  # noqa: E402

IMAGE = "awiciroh/ngiab"
PROF_IMAGE = "ngiab-prof:local"
CAT = "cat-2863631"
BASIN = ROOT / "basins" / "gage-10154200_5yr"
CFG = ROOT / "config" / "calib15_gage-10154200.toml"
UID = f"{os.getuid()}:{os.getgid()}"


def fresh_work(dst: Path) -> Path:
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(BASIN, dst, ignore=shutil.ignore_patterns("raw_gridded_data.nc"))
    for sub in ("ngen", "troute"):
        d = dst / "outputs" / sub
        d.mkdir(parents=True, exist_ok=True)
        for f in d.iterdir():
            f.unlink()
    return dst


def docker(work: Path, cmd: str, image: str = IMAGE, log: Path = None) -> float:
    t0 = time.time()
    full = ["docker", "run", "--rm", "--user", UID, "-v", f"{work}:/ngen/ngen/data",
            "--entrypoint", "bash", image, "-c", f"cd /ngen/ngen/data && {cmd}"]
    with open(log or os.devnull, "w") as lf:
        rc = subprocess.run(full, stdout=lf, stderr=subprocess.STDOUT).returncode
    if rc != 0:
        raise RuntimeError(f"failed ({rc}): {cmd}; see {log}")
    return time.time() - t0


def ngen_timings(log: Path) -> dict:
    t = {}
    for k in ("init", "simulation"):
        m = re.search(rf"NGen::{k}:\s*([0-9.]+)", log.read_text())
        t[k] = float(m.group(1)) if m else float("nan")
    return t


def gpkg(work: Path) -> str:
    return str(next((work / "config").glob("*_subset.gpkg")).relative_to(work))


def base_realization(template, space, cats, vals, routing=False) -> dict:
    tmp = ROOT / "runs" / "_tmp_real.json"
    write_realization(template, cats, vals, space, tmp, routing=routing)
    real = json.loads(tmp.read_text())
    tmp.unlink()
    return real


def set_end(real: dict, days: float = None, end: str = None):
    if end:
        real["time"]["end_time"] = end
    else:
        st = datetime.strptime(real["time"]["start_time"], "%Y-%m-%d %H:%M:%S")
        real["time"]["end_time"] = (st + timedelta(days=days)).strftime("%Y-%m-%d %H:%M:%S")


def modules_of(real: dict, cat: str):
    return real["catchments"][cat]["formulations"][0]["params"]


def variant(real: dict, cat: str, kind: str) -> dict:
    r = copy.deepcopy(real)
    p = modules_of(r, cat)
    mods = {m["params"]["model_type_name"]: m for m in p["modules"]}
    if kind == "full_qout":
        pass
    elif kind == "full_all_outputs":
        p.pop("output_variables", None)
    elif kind == "full_no_output":
        r["output"]["catchment"]["enable"] = False
    elif kind == "noah_only":
        p["modules"] = [mods["NoahOWP"]]
        p["main_output_variable"] = "QINSUR"
        p["output_variables"] = ["QINSUR"]
    elif kind == "sloth_only":
        p["modules"] = [mods["SLOTH"]]
        p["main_output_variable"] = "sloth_ice_fraction_schaake"
        p["output_variables"] = ["sloth_ice_fraction_schaake"]
    elif kind == "sloth_cfe":
        sloth = copy.deepcopy(mods["SLOTH"])
        sloth["params"]["model_params"]["sloth_pet(1,double,m s-1,node)"] = "3.0e-8"  # ~2.6 mm/day PET
        cfe = copy.deepcopy(mods["CFE"])
        vm = cfe["params"]["variables_names_map"]
        vm["water_potential_evaporation_flux"] = "sloth_pet"
        vm["atmosphere_water__liquid_equivalent_precipitation_rate"] = "precip_rate"
        p["modules"] = [sloth, cfe]
    else:
        raise ValueError(kind)
    return r


def exp_A(out, template, space, vals_all, cats, repeats, tag="A"):
    i = cats.index(CAT)
    real = base_realization(template, space, [CAT], vals_all[i:i + 1])
    work = fresh_work(out / f"work_{tag}")
    res = {}
    for kind in ["sloth_only", "sloth_cfe", "noah_only", "full_qout", "full_all_outputs", "full_no_output"]:
        (work / "config" / "realization.json").write_text(json.dumps(variant(real, CAT, kind), indent=1))
        walls, inits, sims = [], [], []
        for k in range(repeats):
            for f in (work / "outputs" / "ngen").glob("*"):
                f.unlink()
            log = out / f"{tag}_{kind}_{k}.log"
            walls.append(docker(work, f"/dmod/bin/ngen-serial {gpkg(work)} {CAT} {gpkg(work)} all config/realization.json", log=log))
            t = ngen_timings(log)
            inits.append(t["init"])
            sims.append(t["simulation"])
        res[kind] = dict(wall=statistics.median(walls), init=statistics.median(inits), sim=statistics.median(sims))
        print(f"  {tag} {kind:18s} wall {res[kind]['wall']:6.2f}s  init {res[kind]['init']:5.2f}s  sim {res[kind]['sim']:6.2f}s", flush=True)
    return res


def exp_B(out, template, space, vals_all, cats, repeats):
    i = cats.index(CAT)
    real = base_realization(template, space, [CAT], vals_all[i:i + 1])
    set_end(real, days=1)
    work = fresh_work(out / "work_B")
    (work / "config" / "realization.json").write_text(json.dumps(real, indent=1))
    walls, inits, sims = [], [], []
    for k in range(repeats):
        log = out / f"B_{k}.log"
        walls.append(docker(work, f"/dmod/bin/ngen-serial {gpkg(work)} {CAT} {gpkg(work)} all config/realization.json", log=log))
        t = ngen_timings(log)
        inits.append(t["init"])
        sims.append(t["simulation"])
    t0 = time.time()
    for _ in range(repeats):
        subprocess.run(["docker", "run", "--rm", "--entrypoint", "true", IMAGE], check=True)
    container = (time.time() - t0) / repeats
    res = dict(wall_1day=statistics.median(walls), init=statistics.median(inits), sim_1day=statistics.median(sims),
               empty_container=container)
    print(f"  B 1-day run wall {res['wall_1day']:.2f}s (init {res['init']:.2f}s, sim {res['sim_1day']:.3f}s); "
          f"empty container {container:.2f}s", flush=True)
    return res


def exp_C(out, template, space, vals_all, cats, procs_list):
    real = base_realization(template, space, cats, vals_all)
    work = fresh_work(out / "work_C")
    (work / "config" / "realization.json").write_text(json.dumps(real, indent=1))
    res = {}
    for n in procs_list:
        res[n] = run_ngen(work, IMAGE, n, cats, out / f"C_{n}.log")
        print(f"  C procs {n:2d}: {res[n]:6.1f}s  ({res[n] * n / len(cats):.2f} core-s per catchment)", flush=True)
    return res


def exp_D(out, template, space, vals_all, cats):
    i = cats.index(CAT)
    real = base_realization(template, space, [CAT], vals_all[i:i + 1])
    set_end(real, days=365)
    work = fresh_work(out / "work_D")
    (work / "config" / "realization.json").write_text(json.dumps(real, indent=1))
    log = out / "D_callgrind.log"
    t = docker(work, "valgrind --tool=callgrind --callgrind-out-file=outputs/callgrind.out "
                     f"/dmod/bin/ngen-serial {gpkg(work)} {CAT} {gpkg(work)} all config/realization.json",
               image=PROF_IMAGE, log=log)
    shutil.copy(work / "outputs" / "callgrind.out", out / "callgrind.out")
    ann = subprocess.run(["docker", "run", "--rm", "-v", f"{out}:/p", "--entrypoint", "bash", PROF_IMAGE, "-c",
                          "callgrind_annotate --inclusive=no /p/callgrind.out | head -60; echo =====INCLUSIVE; "
                          "callgrind_annotate --inclusive=yes /p/callgrind.out | head -70"],
                         capture_output=True, text=True).stdout
    (out / "D_callgrind_annotate.txt").write_text(ann)
    print(f"  D callgrind 1-yr run took {t:.0f}s; annotation -> {out / 'D_callgrind_annotate.txt'}", flush=True)
    return dict(wall=t)


def exp_E(out, template, space, vals_all, cats, procs, score_end):
    real = base_realization(template, space, cats, vals_all)
    work = fresh_work(out / "work_E")
    res = {}
    for label, end in [("to_2021_full", None), ("to_score_end", score_end)]:
        r = copy.deepcopy(real)
        if end:
            set_end(r, end=end)
        (work / "config" / "realization.json").write_text(json.dumps(r, indent=1))
        res[label] = run_ngen(work, IMAGE, procs, cats, out / f"E_{label}.log")
        print(f"  E {label:14s} end {r['time']['end_time']}: {res[label]:6.1f}s", flush=True)
    return res


def exp_F(out, template, space, vals_all, cats, procs):
    real = base_realization(template, space, cats, vals_all)
    work = fresh_work(out / "work_F")
    (work / "config" / "realization.json").write_text(json.dumps(real, indent=1))
    for f in work.glob("partitions_*.json"):
        f.unlink()
    t = docker(work, f"/ngen/HelloNGEN.sh /ngen/ngen/data/ auto {procs} local", log=out / "F_mpi.log")
    tm = ngen_timings(out / "F_mpi.log")
    print(f"  F MPI {procs} ranks: wall {t:.1f}s (init {tm['init']:.2f}s, sim {tm['simulation']:.1f}s)", flush=True)
    return dict(wall=t, **tm)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="A,B,C,D,E,F")
    ap.add_argument("--repeats", type=int, default=3)
    ap.add_argument("--name", default=f"profile_{time.strftime('%Y%m%d-%H%M')}")
    args = ap.parse_args()
    import tomllib
    cfg = tomllib.loads(CFG.read_text())
    space = ParamSpace(cfg["params"])
    template, area = load_template(BASIN)
    cats = list(area.index)
    vals = initial_values(template, space, BASIN, cats, IMAGE)
    out = ROOT / "runs" / args.name
    out.mkdir(parents=True, exist_ok=True)
    rpath = out / "results.json"
    results = json.loads(rpath.read_text()) if rpath.exists() else {}
    which = args.only.split(",")
    print(f"== profiling -> {out}", flush=True)
    if "A" in which:
        results["A"] = exp_A(out, template, space, vals, cats, args.repeats)
    if "B" in which:
        results["B"] = exp_B(out, template, space, vals, cats, args.repeats)
    if "C" in which:
        results["C"] = exp_C(out, template, space, vals, cats, [1, 2, 3, 6, 9, 12])
    if "D" in which:
        results["D"] = exp_D(out, template, space, vals, cats)
    if "E" in which:
        results["E"] = exp_E(out, template, space, vals, cats, 12, cfg["run"]["score_end"])
    if "F" in which:
        results["F"] = exp_F(out, template, space, vals, cats, 12)
    rpath.write_text(json.dumps(results, indent=1, default=str))


if __name__ == "__main__":
    main()
