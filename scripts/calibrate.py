"""Per-catchment calibration of an NGIAB basin against NWM Retrospective v3.0.

Each NextGen catchment gets its own parameter set and its own DDS search. Without routing the
catchments don't interact, so one ngen run evaluates one candidate for every catchment at once:
N iterations cost N ngen runs no matter how many catchments there are.

Target per catchment: sum over its NWM reaches of qSfcLatRunoff + qBucket (m3/s).
Simulated: CFE Q_OUT (m/h over the divide) * area -> m3/s.

Usage (from the nwm-calibration directory):
    uv run --no-project --with "pandas,numpy,xarray,netcdf4" python scripts/calibrate.py \
        config/poc_gage-10154200.toml [--name RUN_NAME] [--iterations N] [--resume]

Everything a run writes goes to runs/<name>/:
    ngiab/              working NGIAB folder (realization.json rewritten every iteration)
    history.csv         one row per (iteration, catchment): candidate score, best score, params
    state.npz           DDS state after the last finished iteration (used by --resume)
    best_params.csv     best parameters per catchment
    best_realization.json   realization with every catchment's best parameters, ready to run
    run.log             per-iteration timing and score summary
"""

import argparse
import copy
import json
import math
import os
import shutil
import sqlite3
import subprocess
import sys
import time
import tomllib
from pathlib import Path

import numpy as np
import pandas as pd
import xarray as xr

ROOT = Path(__file__).resolve().parent.parent  # the nwm-calibration directory


# ---------------------------------------------------------------- parameters
class ParamSpace:
    """Maps between real parameter values and the unit cube DDS searches in.

    Each parameter spec is either a list, [min, max] or [min, max, "log"], or a table:
        { range = [min, max], log = true, repeat = 4 }
    "log" searches in log10 space. "repeat" sends the value as a list of that length: needed for
    Noah's per-soil-layer arrays (BEXP, SMCMAX, DKSAT), because the Fortran BMI bridge copies
    nbytes/itemsize values and a scalar would make it read past the end of ngen's buffer.
    """

    def __init__(self, spec: dict):
        self.models, self.names, self.lo, self.hi, self.log, self.repeat = [], [], [], [], [], []
        for model, params in spec.items():
            for name, rng in params.items():
                self.models.append(model)
                self.names.append(name)
                if isinstance(rng, dict):
                    lo, hi = float(rng["range"][0]), float(rng["range"][1])
                    is_log = bool(rng.get("log", False))
                    rep = int(rng.get("repeat", 1))
                else:
                    lo, hi = float(rng[0]), float(rng[1])
                    is_log = len(rng) > 2 and rng[2] == "log"
                    rep = 1
                if is_log:
                    lo, hi = math.log10(lo), math.log10(hi)
                self.lo.append(lo)
                self.hi.append(hi)
                self.log.append(is_log)
                self.repeat.append(rep)
        self.lo, self.hi, self.log = np.array(self.lo), np.array(self.hi), np.array(self.log)

    def bmi_value(self, j: int, value: float):
        v = float(value)
        return v if self.repeat[j] == 1 else [v] * self.repeat[j]

    def to_unit(self, values: np.ndarray) -> np.ndarray:
        v = np.where(self.log, np.log10(np.maximum(values, 1e-300)), values)
        return np.clip((v - self.lo) / (self.hi - self.lo), 0.0, 1.0)

    def from_unit(self, u: np.ndarray) -> np.ndarray:
        v = self.lo + u * (self.hi - self.lo)
        return np.where(self.log, 10.0 ** v, v)

    def columns(self):
        return [f"{m}.{n}" for m, n in zip(self.models, self.names)]


# ---------------------------------------------------------------- DDS
def dds_candidates(best_u, it, n_iter, r, rng):
    """One DDS step (Tolson & Shoemaker 2007) for every catchment at once.
    best_u: (n_cat, n_dim) current best in the unit cube; it: 1-based iteration."""
    n_cat, n_dim = best_u.shape
    p = 1.0 - math.log(it) / math.log(n_iter) if n_iter > 1 else 1.0
    pick = rng.random((n_cat, n_dim)) < p
    none = ~pick.any(axis=1)
    pick[none, rng.integers(0, n_dim, none.sum())] = True
    cand = best_u + pick * r * rng.standard_normal((n_cat, n_dim))
    # reflect at the bounds; if a reflection overshoots the other bound, clamp to the violated one
    low = cand < 0
    cand[low] = -cand[low]
    cand[low & (cand > 1)] = 0.0
    high = cand > 1
    cand[high] = 2.0 - cand[high]
    cand[high & (cand < 0)] = 1.0
    return cand


def kge_matrix(sim: np.ndarray, obs: np.ndarray) -> np.ndarray:
    """KGE per column; sim and obs are (time, n_cat). NaN rows must already be removed."""
    ms, mo = sim.mean(0), obs.mean(0)
    ss, so = sim.std(0), obs.std(0)
    cov = ((sim - ms) * (obs - mo)).mean(0)
    with np.errstate(divide="ignore", invalid="ignore"):
        r = cov / (ss * so)
        k = 1 - np.sqrt((r - 1) ** 2 + (ss / so - 1) ** 2 + (ms / mo - 1) ** 2)
    return np.where(np.isfinite(k), k, -np.inf)


# ---------------------------------------------------------------- ngen setup
def load_template(basin: Path):
    real = json.loads((basin / "config" / "realization.json").read_text())
    gpkg = next((basin / "config").glob("*_subset.gpkg"))
    con = sqlite3.connect(gpkg)
    area = pd.read_sql("SELECT divide_id, areasqkm FROM divides", con).set_index("divide_id")["areasqkm"]
    con.close()
    return real, area.sort_index()


# CFE .ini key for each BMI parameter name (bmi_cfe.c reads these at initialization)
_CFE_INI_KEYS = {
    "b": "soil_params.b", "satdk": "soil_params.satdk", "satpsi": "soil_params.satpsi",
    "maxsmc": "soil_params.smcmax", "wltsmc": "soil_params.wltsmc", "slope": "soil_params.slop",
    "alpha_fc": "alpha_fc", "refkdt": "refkdt", "max_gw_storage": "max_gw_storage", "Cgw": "Cgw",
    "expon": "expon", "Klf": "K_lf", "Kn": "K_nash_subsurface",
}


def _read_ini(path: Path) -> dict:
    out = {}
    for line in path.read_text().splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            k, v = line.split("=", 1)
            out[k.strip()] = v.split("[")[0].strip()
    return out


def _noah_table_values(image: str, name: str) -> list:
    """One row of the MODIS block of the image's MPTABLE.TBL, e.g. HVT, indexed by vegtyp - 1."""
    txt = subprocess.run(["docker", "run", "--rm", "--entrypoint", "cat", image,
                          "/dmod/datasets/static/MPTABLE.TBL"], capture_output=True, text=True, check=True).stdout
    modis = txt[txt.index("&modis_veg_parameters"):]
    for line in modis.splitlines():
        if line.strip().startswith(name) and "=" in line:
            return [float(v) for v in line.split("=", 1)[1].replace(",", " ").split()]
    raise KeyError(f"{name} not in MPTABLE MODIS block")


# Noah parameters with no table entry: the value hard-coded in ParametersType.f90 (f80bd28)
_NOAH_CODE_DEFAULTS = {"SCAMAX": 1.0}


def initial_values(real: dict, space: ParamSpace, basin: Path, cats, image: str) -> np.ndarray:
    """Starting values, one row per catchment, matching what the uncalibrated model uses:
    the template realization's model_params where set (these override every catchment), else the
    catchment's own CFE .ini value, else Noah's table value for its vegetation type."""
    modules = {m["params"]["model_type_name"]: m["params"] for m in real["global"]["formulations"][0]["params"]["modules"]}
    out = np.empty((len(cats), len(space.names)))
    tables = {}
    for j, (model, name) in enumerate(zip(space.models, space.names)):
        mp = modules[model].get("model_params", {})
        if name in mp:
            out[:, j] = float(mp[name])
        elif model == "CFE" and name in _CFE_INI_KEYS:
            for i, c in enumerate(cats):
                out[i, j] = float(_read_ini(basin / "config" / "cat_config" / "CFE" / f"{c}.ini")[_CFE_INI_KEYS[name]])
        elif model == "NoahOWP" and name in _NOAH_CODE_DEFAULTS:
            out[:, j] = _NOAH_CODE_DEFAULTS[name]
        elif model == "NoahOWP":
            tables.setdefault(name, _noah_table_values(image, name))
            for i, c in enumerate(cats):
                nl = (basin / "config" / "cat_config" / "NOAH-OWP-M" / f"{c}.input").read_text()
                veg = int(next(l for l in nl.splitlines() if l.strip().startswith("vegtyp")).split("=")[1].split("!")[0])
                out[i, j] = tables[name][veg - 1]
        else:
            raise KeyError(f"no starting value for {model}.{name}")
    return out


def write_realization(template: dict, cats, values: np.ndarray, space: ParamSpace, path: Path,
                      routing: bool = False, output_variables=("Q_OUT",)):
    """Global block keeps the template; each catchment gets its own copy with its own model_params.
    Only Q_OUT is written by default to keep output small; any module's BMI outputs can be listed.
    routing=False (calibration): t-route removed and nexus output off, because calibration targets
    catchment output and catchments run in separate processes that would collide on nexus files.
    routing=True (evaluation, one process for all catchments): t-route kept and nexus output on,
    since t-route reads the nexus files."""
    real = copy.deepcopy(template)
    if not routing:
        real.pop("routing", None)
    real.pop("output_root", None)
    real["output"] = {"root": "./outputs/ngen/", "catchment": {"enable": True}, "nexus": {"enable": routing}}
    glob_form = real["global"]["formulations"][0]
    glob_form["params"]["output_variables"] = list(output_variables)
    forcing = real["global"]["forcing"]
    # ngen bug (CIROH-UA/ngen aebd1ee, still on ngiab head 2026-11-03): with enable_cache=false the
    # NetCDF provider reads row = the catchment's *internal* index once a process holds a subset of
    # the file's catchments, i.e. most catchments get another catchment's forcing. The cached path
    # reads the right rows (verified bit-identical to a single-row forcing file).
    forcing["enable_cache"] = True
    real["catchments"] = {}
    for i, cat in enumerate(cats):
        form = copy.deepcopy(glob_form)
        for mod in form["params"]["modules"]:
            p = mod["params"]
            if "init_config" in p:
                p["init_config"] = p["init_config"].replace("{{id}}", cat)
            mt = p["model_type_name"]
            for j, (m, n) in enumerate(zip(space.models, space.names)):
                if m == mt:
                    p.setdefault("model_params", {})[n] = space.bmi_value(j, values[i, j])
        real["catchments"][cat] = {"formulations": [form], "forcing": copy.deepcopy(forcing)}
    path.write_text(json.dumps(real, indent=1))


# Runs inside the container: one ngen-serial process per catchment, at most $PROCS at a time.
# Each catchment must be alone in its process: Noah-OWP-Modular instances that share a process
# change each other's results (found 2026-11-23; up to ~70% difference in QINSUR/Q_OUT).
_POOL = r"""
set -u
cd /ngen/ngen/data
mkdir -p outputs/logs
fail=0
run_one() {
  /dmod/bin/ngen-serial "$GPKG" "$1" "$GPKG" all config/realization.json > "outputs/logs/$1.log" 2>&1 \
    || { echo "FAILED $1 (exit $?)"; return 1; }
}
for c in $CATS; do
  while [ "$(jobs -rp | wc -l)" -ge "$PROCS" ]; do wait -n || fail=1; done
  run_one "$c" &
done
while [ "$(jobs -rp | wc -l)" -gt 0 ]; do wait -n || fail=1; done
wait || fail=1
exit $fail
"""


def run_ngen(work: Path, image: str, procs: int, cats, log_file: Path, allow_fail: bool = False):
    """Run every catchment in its own ngen-serial process. The data must be mounted at
    /ngen/ngen/data: with any other mount point this image segfaults during initialization."""
    for f in (work / "outputs" / "ngen").glob("*.csv"):
        f.unlink()
    gpkg = next((work / "config").glob("*_subset.gpkg")).relative_to(work)
    t0 = time.time()
    cmd = [
        "docker", "run", "--rm", "--user", f"{os.getuid()}:{os.getgid()}",
        "-e", f"GPKG={gpkg}", "-e", f"PROCS={procs}", "-e", "CATS=" + " ".join(cats),
        "-v", f"{work}:/ngen/ngen/data", "--entrypoint", "bash", image, "-c", _POOL,
    ]
    with open(log_file, "w") as lf:
        rc = subprocess.run(cmd, stdout=lf, stderr=subprocess.STDOUT).returncode
    failed = [ln.split()[1] for ln in log_file.read_text().splitlines() if ln.startswith("FAILED ")]
    if rc != 0 and not (allow_fail and failed):
        raise RuntimeError(f"ngen failed (exit {rc}); see {log_file} and {work}/outputs/logs/")
    elapsed = time.time() - t0
    return (elapsed, failed) if allow_fail else elapsed


BMI_DRIVER_IMAGE = "ngiab-bmidriver-fork:24bd5b8"  # engine/bmi-driver-fork.Dockerfile


def run_bmi_driver(work: Path, image: str, procs: int, log_file: Path) -> float:
    """Run all catchments with bmi-driver (greenspacedev fork: per-catchment model_params from the
    realization's catchments block). Same model libraries as ngen; ~8x faster (see
    results/profiling_laptop_2026-11-23). CSV output: NetCDF output crashes with >1 worker upstream."""
    for f in (work / "outputs" / "bmi-driver").glob("*.csv"):
        f.unlink()
    t0 = time.time()
    cmd = ["docker", "run", "--rm", "--user", f"{os.getuid()}:{os.getgid()}",
           "-v", f"{work}:/ngen/ngen/data", "--entrypoint", "bash", image, "-c",
           f"cd /ngen/ngen/data && bmi-driver /ngen/ngen/data -j {procs} --progress none"]
    with open(log_file, "w") as lf:
        rc = subprocess.run(cmd, stdout=lf, stderr=subprocess.STDOUT).returncode
    if rc != 0:
        raise RuntimeError(f"bmi-driver failed (exit {rc}); see {log_file}")
    return time.time() - t0


def run_model(work: Path, rc: dict, cats, log_file: Path, allow_fail: bool = False):
    """Dispatch on [run].engine: "ngen" (default) or "bmi-driver"."""
    if rc.get("engine", "ngen") == "bmi-driver":
        t = run_bmi_driver(work, rc.get("engine_image", BMI_DRIVER_IMAGE), rc["procs"], log_file)
        return (t, []) if allow_fail else t
    return run_ngen(work, rc["image"], rc["procs"], cats, log_file, allow_fail=allow_fail)


def read_sim(work: Path, cats, area: pd.Series, idx: pd.DatetimeIndex, missing_ok: bool = False,
             engine: str = "ngen") -> np.ndarray:
    out_dir = work / "outputs" / ("bmi-driver" if engine == "bmi-driver" else "ngen")
    cols = []
    for cat in cats:
        f = out_dir / f"{cat}.csv"
        if missing_ok and not f.exists():
            cols.append(np.full(len(idx), np.nan))
            continue
        d = pd.read_csv(f, usecols=["Time", "Q_OUT"], parse_dates=["Time"])
        s = d.set_index("Time")["Q_OUT"] * area[cat] * 1e6 / 3600.0
        cols.append(s.reindex(idx).to_numpy())
    return np.column_stack(cols)


def load_target(nwm_dir: Path, cats, idx: pd.DatetimeIndex) -> np.ndarray:
    xw = pd.read_csv(nwm_dir / "crosswalk.csv")
    ds = xr.open_dataset(next(nwm_dir.glob("nwm_chrtout_*.nc")))
    inflow = (ds["qSfcLatRunoff"] + ds["qBucket"]).to_pandas()
    inflow = inflow.loc[:, ~inflow.columns.duplicated()]  # files fetched before ids were de-duplicated
    # crosswalk weights split an NWM reach shared by several flowpaths (see fetch_nwm.py);
    # older crosswalks without the column count every reach once
    w = xw.assign(weight=xw["weight"] if "weight" in xw else 1.0)
    w = w[w["nwm_feature_id"].isin(inflow.columns)]
    mat = w.pivot_table(index="nwm_feature_id", columns="cat_id", values="weight", aggfunc="sum", fill_value=0.0)
    per_cat = pd.DataFrame(inflow[mat.index].to_numpy() @ mat.to_numpy(), index=inflow.index, columns=mat.columns)
    return per_cat.reindex(index=idx, columns=cats).to_numpy()


# ---------------------------------------------------------------- main loop
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("config")
    ap.add_argument("--name", help="run folder name under runs/ (default: config stem + timestamp)")
    ap.add_argument("--iterations", type=int, help="override [run].iterations")
    ap.add_argument("--resume", action="store_true", help="continue runs/<name> from state.npz")
    args = ap.parse_args()

    cfg_path = Path(args.config).resolve()
    cfg = tomllib.loads(cfg_path.read_text())
    rc = cfg["run"]
    n_iter = args.iterations if args.iterations is not None else rc["iterations"]
    name = args.name or f"{cfg_path.stem}_{time.strftime('%Y%m%d-%H%M')}"
    run_dir = ROOT / "runs" / name
    work = run_dir / "ngiab"
    basin = ROOT / rc["basin"]

    space = ParamSpace(cfg["params"])
    template, area = load_template(basin)
    cats = list(area.index)
    # Don't simulate past the scoring window: the model runs forward in time, so years after
    # score_end can't change the score. With WY2020-21 held out this cuts each iteration ~36%
    # (profiling experiment E). Evaluation (evaluate.py) uses the template's full period.
    if rc.get("stop_at_score_end", True):
        template["time"]["end_time"] = pd.Timestamp(rc["score_end"]).strftime("%Y-%m-%d %H:%M:%S")

    if args.resume:
        st = np.load(run_dir / "state.npz", allow_pickle=False)
        best_u, best_v, best_f = st["best_u"], st["best_v"], st["best_f"]
        start_it = int(st["iteration"]) + 1
        n_iter = int(st["n_iter"])
        rng = np.random.default_rng()
        rng.bit_generator.state = json.loads(str(st["rng_state"]))
    else:
        if run_dir.exists():
            sys.exit(f"{run_dir} exists; use --resume or a different --name")
        run_dir.mkdir(parents=True)
        shutil.copytree(basin, work, ignore=shutil.ignore_patterns("raw_gridded_data.nc"))
        for sub in ("ngen", "troute", "bmi-driver"):
            d = work / "outputs" / sub
            d.mkdir(parents=True, exist_ok=True)
            for f in d.iterdir():
                f.unlink()
        shutil.copy(cfg_path, run_dir / "config.toml")
        rng = np.random.default_rng(rc["seed"])
        best_u, best_v, best_f, start_it = None, None, None, 0

    idx = pd.date_range(rc["score_start"], rc["score_end"], freq="h")
    obs = load_target(ROOT / rc["nwm_dir"], cats, idx)
    if np.isnan(obs).any():
        sys.exit("NWM target has gaps in the scoring window")

    log = open(run_dir / "run.log", "a")
    hist_path = run_dir / "history.csv"
    say = lambda s: (print(s, flush=True), log.write(s + "\n"), log.flush())
    say(f"== {name} [{rc.get('engine', 'ngen')}]: {len(cats)} catchments, {len(space.names)} params, iterations {start_it}..{n_iter}, "
        f"score {rc['score_start']} to {rc['score_end']}")

    for it in range(start_it, n_iter + 1):
        if it == 0:
            # the uncalibrated model's own values, exactly (no unit-cube round trip)
            cand = initial_values(template, space, basin, cats, rc["image"])
            cand_u = space.to_unit(cand)
        else:
            cand_u = dds_candidates(best_u, it, n_iter, rc["dds_r"], rng)
            cand = space.from_unit(cand_u)

        write_realization(template, cats, cand, space, work / "config" / "realization.json")
        t_run = run_model(work, rc, cats, run_dir / "ngen_last.log")
        t0 = time.time()
        sim = read_sim(work, cats, area, idx, engine=rc.get("engine", "ngen"))
        if np.isnan(sim).any():
            raise RuntimeError(f"iteration {it}: simulated series has gaps (missing timesteps or catchments)")
        f = kge_matrix(sim, obs)
        t_read = time.time() - t0

        if it == 0:
            best_u, best_v, best_f = cand_u.copy(), cand.copy(), f.copy()
            improved = np.ones(len(cats), bool)
        else:
            improved = f > best_f
            best_u[improved] = cand_u[improved]
            best_v[improved] = cand[improved]
            best_f[improved] = f[improved]

        rows = pd.DataFrame(cand, columns=space.columns())
        rows.insert(0, "best_kge", best_f)
        rows.insert(0, "kge", f)
        rows.insert(0, "cat_id", cats)
        rows.insert(0, "iteration", it)
        rows.to_csv(hist_path, mode="a", header=not hist_path.exists(), index=False)
        np.savez(run_dir / "state.npz", best_u=best_u, best_v=best_v, best_f=best_f, iteration=it, n_iter=n_iter,
                 rng_state=json.dumps(rng.bit_generator.state))

        say(f"it {it:4d}  model {t_run:5.1f}s  read+score {t_read:4.1f}s  improved {improved.sum():2d}/{len(cats)}  "
            f"best KGE median {np.median(best_f):.3f} min {best_f.min():.3f} max {best_f.max():.3f}")

    best = best_v
    out = pd.DataFrame(best, columns=space.columns(), index=pd.Index(cats, name="cat_id"))
    out.insert(0, "kge", best_f)
    out.to_csv(run_dir / "best_params.csv")
    write_realization(template, cats, best, space, run_dir / "best_realization.json")
    say(f"done. best params -> {run_dir / 'best_params.csv'}")


if __name__ == "__main__":
    main()
