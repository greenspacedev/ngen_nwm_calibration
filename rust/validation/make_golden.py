"""Golden data for the Rust CFE kernel (docs/cfe_rust_plan.md, phase 0).

Runs Noah-OWP-Modular + CFE through bmi-driver with lossless f64 output (fork branch f64-output,
image ngiab-bmidriver-fork:f64-<sha>; see rust/validation/REFERENCE.md) for six basins and these
parameter sets:

    baseline   the template realization as is                     full period, all variables
    calib15    runs/calib15_<gage>/best_params.csv (CFE + Noah)   full period, all variables
    stage2     runs/stage2_<gage>/best_params.csv (CFE + stage-1 Noah)   full period, all variables
    random     --draws runs; Noah at template values; CFE drawn over the stage-2 ranges:
               draws 0..n-11 uniform in the unit cube (log10 for log ranges), the last 10 pinned
               at the edges DDS finds (Kn = 0, Klf = 0, slope = 0, maxsmc high, Cgw high, ...).
               Runs to score_end (what calibration simulates); keeps Q_OUT, ACTUAL_ET,
               SOIL_STORAGE, GW_STORAGE after checking that Noah's QINSUR/EVAPOTRANS are
               bit-identical to the baseline run's.

All model_params are written as JSON strings: bmi-driver parses strings with Rust's str::parse
(correctly rounded, like Python's repr round trip), so the values the models receive are exactly
the ones recorded in params.json. serde_json's default number parser is not guaranteed to be.

Output (not in git): <out>/<basin>/<set>/<run>/{<cat>.f64, <cat>.json, params.json, realization.json}
plus <out>/manifest_files.csv and <out>/manifest_columns.csv (sha256 per file and per column).
In git: rust/validation/golden_manifest.csv, one sha256 per (basin, set, run) over its files.

Usage (from the repo root):
    uv run --no-project --with "pandas,numpy,xarray,netcdf4" python rust/validation/make_golden.py \
        [--out runs/golden_cfe_v1] [--basins 10154200 ...] [--sets baseline,calib15,stage2,random]
"""

import argparse
import copy
import hashlib
import json
import math
import os
import shutil
import subprocess
import sys
import time
import tomllib
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts"))
from calibrate import ParamSpace, load_template, write_realization  # noqa: E402

IMAGE = "ngiab-bmidriver-fork:f64-86d6b46"
BASINS = ["10154200", "04296000", "12020000", "03180500", "05592050", "02450250"]
CFE_VARS = ["Q_OUT", "ACTUAL_ET", "POTENTIAL_ET", "SOIL_STORAGE", "GW_STORAGE", "SOIL_STORAGE_CHANGE",
            "RAIN_RATE", "INFILTRATION_EXCESS", "DIRECT_RUNOFF", "GIUH_RUNOFF", "NASH_LATERAL_RUNOFF",
            "DEEP_GW_TO_CHANNEL_FLUX", "SOIL_TO_GW_FLUX", "NWM_PONDED_DEPTH"]
NOAH_VARS = ["QINSUR", "EVAPOTRANS", "SNEQV"]
RANDOM_KEEP = ["Q_OUT", "ACTUAL_ET", "SOIL_STORAGE", "GW_STORAGE"]
RANDOM_VARS = RANDOM_KEEP + ["QINSUR", "EVAPOTRANS"]
PARAM_MODELS = ("CFE", "NoahOWP")

# Edge draws, as unit-cube settings (0 = lower bound, 1 = upper); unlisted parameters stay random.
EDGES = [
    {"Kn": 0},
    {"Klf": 0},
    {"slope": 0},                                  # no percolation: flux_perc stays 0 (cfe.c:165/202)
    {"maxsmc": 1},
    {"Cgw": 1},
    {"Kn": 0, "Klf": 0},
    "all0",
    "all1",
    {"slope": 0, "satdk": 1, "maxsmc": 0},         # soil fills fast and never drains down
    {"expon": 1, "max_gw_storage": 0, "Cgw": 1},   # small, fast groundwater reservoir
]


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def read_f64(d: Path, cat: str):
    meta = json.loads((d / f"{cat}.json").read_text())
    a = np.fromfile(d / f"{cat}.f64", dtype="<f8").reshape(len(meta["columns"]), meta["n_steps"])
    return meta, a


def write_f64(d: Path, cat: str, meta: dict, a: np.ndarray):
    a = np.ascontiguousarray(a, dtype="<f8")
    (d / f"{cat}.f64").write_bytes(a.tobytes())
    (d / f"{cat}.json").write_text(json.dumps({**meta, "columns": list(meta["columns"]),
                                               "n_steps": int(a.shape[1])}))


def best_params(path: Path, cats) -> dict:
    """{cat: {model: {name: value}}} from a best_params.csv; blanks (untouched by a stage) skipped."""
    bp = pd.read_csv(path).set_index("cat_id")
    out = {}
    for cat in cats:
        for col in bp.columns:
            if "." not in col:
                continue
            v = float(bp.at[cat, col])
            if np.isfinite(v):
                model, name = col.split(".", 1)
                out.setdefault(cat, {}).setdefault(model, {})[name] = v
    return out


def random_draws(cfg_path: Path, cats, n_draws: int, rng) -> list:
    """n_draws dicts {cat: {"CFE": {name: value}}}; the last len(EDGES) pinned at edges."""
    space = ParamSpace(tomllib.loads(cfg_path.read_text())["params"])
    assert set(space.models) == {"CFE"}, space.models
    n_rand = n_draws - len(EDGES)
    assert n_rand >= 0
    draws = []
    for k in range(n_draws):
        u = rng.random((len(cats), len(space.names)))
        if k >= n_rand:
            e = EDGES[k - n_rand]
            if e == "all0":
                u[:] = 0.0
            elif e == "all1":
                u[:] = 1.0
            else:
                for name, val in e.items():
                    u[:, space.names.index(name)] = float(val)
        v = space.from_unit(u)
        draws.append({c: {"CFE": dict(zip(space.names, map(float, v[i])))} for i, c in enumerate(cats)})
    return draws


def stringify_params(real: dict):
    """Model params as repr strings (see module docstring)."""
    forms = [real["global"]["formulations"][0]] + [c["formulations"][0] for c in real["catchments"].values()]
    for f in forms:
        for m in f["params"]["modules"]:
            p = m["params"]
            if p["model_type_name"] in PARAM_MODELS and "model_params" in p:
                p["model_params"] = {k: (repr(float(v)) if isinstance(v, (int, float)) else v)
                                     for k, v in p["model_params"].items()}


def effective_params(real: dict) -> dict:
    """{cat: {model: {name: str}}}: global model_params overlaid with the catchment's own."""
    glob = {m["params"]["model_type_name"]: m["params"].get("model_params", {})
            for m in real["global"]["formulations"][0]["params"]["modules"]}
    out = {}
    for cat, c in real["catchments"].items():
        out[cat] = {}
        for m in c["formulations"][0]["params"]["modules"]:
            mt = m["params"]["model_type_name"]
            if mt in PARAM_MODELS:
                out[cat][mt] = {**glob.get(mt, {}), **m["params"].get("model_params", {})}
    return out


def run_driver(work: Path, gold: Path, configs: list, procs: int, log: Path) -> float:
    """Run bmi-driver once per realization (paths relative to /ngen/ngen/data) in one container."""
    script = "set -e; cd /ngen/ngen/data\n" + "\n".join(
        f"bmi-driver /ngen/ngen/data --config {c} -j {procs} --progress none" for c in configs)
    cmd = ["docker", "run", "--rm", "--user", f"{os.getuid()}:{os.getgid()}",
           "-v", f"{work}:/ngen/ngen/data", "-v", f"{gold}:/ngen/ngen/data/outputs/golden",
           "--entrypoint", "bash", IMAGE, "-c", script]
    t0 = time.time()
    with open(log, "w") as lf:
        rc = subprocess.run(cmd, stdout=lf, stderr=subprocess.STDOUT).returncode
    if rc != 0:
        raise RuntimeError(f"bmi-driver failed (exit {rc}); see {log}")
    return time.time() - t0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="runs/golden_cfe_v1")
    ap.add_argument("--basins", nargs="+", default=BASINS)
    ap.add_argument("--sets", default="baseline,calib15,stage2,random")
    ap.add_argument("--draws", type=int, default=50)
    ap.add_argument("--seed", type=int, default=20261125)
    ap.add_argument("--procs", type=int, default=12)
    args = ap.parse_args()
    sets = args.sets.split(",")
    out = (REPO / args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    timings, files_rows, col_rows = [], [], []

    for gage in args.basins:
        basin = REPO / "basins" / f"gage-{gage}_5yr"
        gold = out / f"gage-{gage}"
        if gold.exists():
            sys.exit(f"{gold} exists; remove it or use another --out")
        work = out / "_work" / f"gage-{gage}"
        if not work.exists():
            shutil.copytree(basin, work, ignore=shutil.ignore_patterns("raw_gridded_data.nc", "outputs"))
        (work / "outputs" / "golden").mkdir(parents=True, exist_ok=True)
        gold.mkdir()
        template, area = load_template(basin)
        cats = list(area.index)
        s2cfg = REPO / "runs" / f"stage2_{gage}" / "config.toml"
        score_end = pd.Timestamp(tomllib.loads(s2cfg.read_text())["run"]["score_end"])

        # (set, run, end_time or None, per-catchment params, output variables)
        runs = []
        allv = CFE_VARS + NOAH_VARS
        if "baseline" in sets:
            runs.append(("baseline", "run", None, {}, allv))
        if "calib15" in sets:
            runs.append(("calib15", "run", None, best_params(REPO / "runs" / f"calib15_{gage}" / "best_params.csv", cats), allv))
        if "stage2" in sets:
            runs.append(("stage2", "run", None, best_params(REPO / "runs" / f"stage2_{gage}" / "best_params.csv", cats), allv))
        if "random" in sets:
            rng = np.random.default_rng([args.seed, int(gage)])
            for k, d in enumerate(random_draws(s2cfg, cats, args.draws, rng)):
                runs.append(("random", f"d{k:03d}", score_end, d, RANDOM_VARS))

        configs = []
        for set_name, run, end, fixed, out_vars in runs:
            tmpl = copy.deepcopy(template)
            if end is not None:
                tmpl["time"]["end_time"] = end.strftime("%Y-%m-%d %H:%M:%S")
            rel = f"outputs/golden/{set_name}/{run}"
            d = gold / set_name / run
            d.mkdir(parents=True)
            rpath = d / "realization.json"
            write_realization(tmpl, cats, np.empty((len(cats), 0)), ParamSpace({}), rpath,
                              output_variables=out_vars, fixed=fixed)
            real = json.loads(rpath.read_text())
            real["output_root"] = rel
            real["output_format"] = "f64"
            stringify_params(real)
            rpath.write_text(json.dumps(real, indent=1))
            (d / "params.json").write_text(json.dumps(effective_params(real), indent=1))
            configs.append(f"{rel}/realization.json")

        t = run_driver(work, gold, configs, args.procs, gold / "bmi-driver.log")
        timings.append((gage, len(cats), len(runs), t))
        print(f"gage-{gage}: {len(cats)} catchments, {len(runs)} runs, {t:.1f} s", flush=True)

        # check, strip, checksum
        noah_ref = {}
        for set_name, run, end, fixed, out_vars in runs:
            d = gold / set_name / run
            for cat in cats:
                meta, a = read_f64(d, cat)
                if meta["columns"] != out_vars:
                    raise RuntimeError(f"{d}/{cat}: columns {meta['columns']} != requested {out_vars}")
                if set_name == "baseline":
                    noah_ref[cat] = {v: a[meta["columns"].index(v)] for v in ("QINSUR", "EVAPOTRANS")}
                for j, v in enumerate(meta["columns"]):
                    col_rows.append((f"gage-{gage}", set_name, run, cat, v, meta["n_steps"], sha(a[j].astype("<f8").tobytes())))
                if set_name == "random":
                    for v in ("QINSUR", "EVAPOTRANS"):
                        x, ref = a[meta["columns"].index(v)], noah_ref[cat][v][:meta["n_steps"]]
                        if x.tobytes() != ref.tobytes():
                            raise RuntimeError(f"{d}/{cat}: Noah {v} differs from baseline (Noah not isolated?)")
                    keep = [meta["columns"].index(v) for v in RANDOM_KEEP]
                    write_f64(d, cat, {**meta, "columns": RANDOM_KEEP}, a[keep])
                fb = (d / f"{cat}.f64").read_bytes()
                files_rows.append((f"gage-{gage}", set_name, run, cat, meta["n_steps"], len(fb), sha(fb)))

    fm = pd.DataFrame(files_rows, columns=["basin", "set", "run", "cat_id", "n_steps", "bytes", "sha256"])
    cm = pd.DataFrame(col_rows, columns=["basin", "set", "run", "cat_id", "column", "n_steps", "sha256"])
    for name, df in (("manifest_files.csv", fm), ("manifest_columns.csv", cm)):
        p = out / name
        df.to_csv(p, mode="a", header=not p.exists(), index=False)
    # one checksum per (basin, set, run): sha256 over "cat sha256\n" lines in catchment order
    fm = pd.read_csv(out / "manifest_files.csv")
    rows = []
    for (b, s, r), g in fm.groupby(["basin", "set", "run"], sort=True):
        g = g.sort_values("cat_id")
        lines = "".join(f"{c} {h}\n" for c, h in zip(g["cat_id"], g["sha256"]))
        rows.append((b, s, r, len(g), int(g["n_steps"].iloc[0]), int(g["bytes"].sum()), sha(lines.encode())))
    pd.DataFrame(rows, columns=["basin", "set", "run", "n_cats", "n_steps", "bytes", "sha256"]).to_csv(
        Path(__file__).with_name("golden_manifest.csv"), index=False)
    for gage, n, nr, t in timings:
        print(f"timing gage-{gage}: {n} cats x {nr} runs in {t:.1f} s ({t / (n * nr):.3f} s per catchment-run)")


if __name__ == "__main__":
    main()
