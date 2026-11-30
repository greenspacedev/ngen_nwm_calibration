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
    "above_table" (Noah only) raises each catchment's lower bound to that MPTABLE parameter for
    its vegetation type plus "margin" (default 0.5): HVT = { range = [0.5, 20], above_table = "HVB" }.
    HVT below HVB is a canopy with negative depth; found 2026-11-24 to give snow that never melts.
    Call set_catchment_bounds() once the catchments are known; lo/hi then become (n_cat, n_dim).
    """

    def __init__(self, spec: dict):
        self.models, self.names, self.lo, self.hi, self.log, self.repeat = [], [], [], [], [], []
        self.above = {}  # param index -> (table name, margin)
        for model, params in spec.items():
            for name, rng in params.items():
                self.models.append(model)
                self.names.append(name)
                if isinstance(rng, dict):
                    lo, hi = float(rng["range"][0]), float(rng["range"][1])
                    is_log = bool(rng.get("log", False))
                    rep = int(rng.get("repeat", 1))
                    if "above_table" in rng:
                        if is_log:
                            raise ValueError(f"{name}: above_table is only supported for linear ranges")
                        self.above[len(self.names) - 1] = (rng["above_table"], float(rng.get("margin", 0.5)))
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

    def set_catchment_bounds(self, basin: Path, cats, image: str):
        """Per-catchment lower bounds for "above_table" parameters (see class docstring)."""
        if not self.above:
            return
        self.lo = np.tile(self.lo, (len(cats), 1))
        self.hi = np.tile(self.hi, (len(cats), 1))
        veg = np.array([_noah_vegtyp(basin, c) for c in cats])
        for j, (table, margin) in self.above.items():
            floor = np.array(_noah_table_values(image, table))[veg - 1] + margin
            if (floor >= self.hi[:, j]).any():
                raise ValueError(f"{self.names[j]}: {table} + margin reaches the upper bound for some catchments")
            self.lo[:, j] = np.maximum(self.lo[:, j], floor)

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


FLOW_METRICS = ("kge", "logkge", "monthly_kge", "fdc_kge")


def flow_score(sim: np.ndarray, obs: np.ndarray, idx: pd.DatetimeIndex, metric: str = "kge") -> np.ndarray:
    """Flow skill per catchment column on KGE's scale. Alternatives to hourly KGE for basins where
    flow is mostly near zero (arid; strategy doc open question 8) [P]:
      logkge      KGE of log(Q + eps), eps = 1% of the catchment's mean target (Pushpalatha et
                  al. 2012): weights low flows and recessions instead of the few storm peaks.
      monthly_kge KGE of monthly mean flow: keeps volume and seasonal timing, forgives the
                  hour-scale timing of rare storms.
      fdc_kge     KGE of the sorted series (flow duration curve): volume and the distribution of
                  flows including the zero-flow fraction, with no timing at all."""
    if metric == "kge":
        return kge_matrix(sim, obs)
    if metric == "logkge":
        eps = 0.01 * obs.mean(0)
        return kge_matrix(np.log(sim + eps), np.log(obs + eps))
    if metric == "monthly_kge":
        month = idx.to_period("M")
        s = pd.DataFrame(sim, index=month).groupby(level=0).mean().to_numpy()
        o = pd.DataFrame(obs, index=month).groupby(level=0).mean().to_numpy()
        return kge_matrix(s, o)
    if metric == "fdc_kge":
        return kge_matrix(np.sort(sim, axis=0), np.sort(obs, axis=0))
    raise ValueError(f"flow_metric must be one of {FLOW_METRICS}, not {metric!r}")


def usgs_volume_factor(usgs_csv: Path, obs: np.ndarray, idx: pd.DatetimeIndex) -> float:
    """USGS outlet volume / NWM basin-total target volume over the hours in idx where USGS has data.
    Multiplying every catchment's target by it keeps NWM's spatial pattern and timing but takes the
    basin's water volume from the gauge (for basins where NWM itself is poor vs USGS) [P]. Routing
    lag (hours) doesn't matter for a volume over years; channel losses between catchment and outlet
    are folded into the factor."""
    u = pd.read_csv(usgs_csv, index_col=0, parse_dates=True).iloc[:, 0].reindex(idx)
    ok = u.notna().to_numpy()
    if ok.mean() < 0.5:
        sys.exit(f"{usgs_csv}: USGS covers only {ok.mean():.0%} of the scoring window")
    return float(u.to_numpy()[ok].sum() / obs[ok].sum(1).sum())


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
    # Xinanjiang partitioning (surface_water_partitioning_scheme=Xinanjiang); .ini key = BMI name
    "a_Xinanjiang_inflection_point_parameter": "a_Xinanjiang_inflection_point_parameter",
    "b_Xinanjiang_shape_parameter": "b_Xinanjiang_shape_parameter",
    "x_Xinanjiang_shape_parameter": "x_Xinanjiang_shape_parameter",
}


def _read_ini(path: Path) -> dict:
    out = {}
    for line in path.read_text().splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            k, v = line.split("=", 1)
            out[k.strip()] = v.split("[")[0].strip()
    return out


# Native engine (no Docker), e.g. on macOS: CAL_NATIVE_ENGINE=<root> with <root>/bin/bmi-driver,
# <root>/lib/lib{cfebmi,surfacebmi}.<so|dylib> and <root>/datasets/static/ (MPTABLE.TBL etc.,
# copied from the image). The image's /dmod paths in realizations and Noah namelists are rewritten
# to <root>. Only engine = "bmi-driver" is supported. Unset: everything runs in Docker as before.
NATIVE_ENGINE = Path(os.environ["CAL_NATIVE_ENGINE"]) if os.environ.get("CAL_NATIVE_ENGINE") else None


def _native_lib(name: str) -> str:
    """/dmod/shared_libs/libX.so[.1.0.0] -> <root>/lib/libX.dylib (or .so off macOS)."""
    stem = Path(name).name.split(".so")[0]
    ext = ".dylib" if sys.platform == "darwin" else ".so"
    return str(NATIVE_ENGINE / "lib" / (stem + ext))


def localize_work(work: Path):
    """Point the work folder's Noah namelists at the native engine's parameter tables."""
    static = str(NATIVE_ENGINE / "datasets" / "static") + "/"
    for f in (work / "config" / "cat_config" / "NOAH-OWP-M").glob("*.input"):
        txt = f.read_text()
        if "/dmod/datasets/static/" in txt:
            f.write_text(txt.replace("/dmod/datasets/static/", static))


def _noah_table_values(image: str, name: str) -> list:
    """One row of the MODIS block of the image's MPTABLE.TBL, e.g. HVT, indexed by vegtyp - 1."""
    if NATIVE_ENGINE:
        txt = (NATIVE_ENGINE / "datasets" / "static" / "MPTABLE.TBL").read_text()
    else:
        txt = subprocess.run(["docker", "run", "--rm", "--entrypoint", "cat", image,
                              "/dmod/datasets/static/MPTABLE.TBL"], capture_output=True, text=True, check=True).stdout
    modis = txt[txt.index("&modis_veg_parameters"):]
    for line in modis.splitlines():
        if line.strip().startswith(name) and "=" in line:
            # strip trailing "! comment"; global parameters (e.g. RSURF_SNOW) have one value
            return [float(v) for v in line.split("=", 1)[1].split("!")[0].replace(",", " ").split()]
    raise KeyError(f"{name} not in MPTABLE MODIS block")


def _noah_vegtyp(basin: Path, cat: str) -> int:
    nl = (basin / "config" / "cat_config" / "NOAH-OWP-M" / f"{cat}.input").read_text()
    return int(next(l for l in nl.splitlines() if l.strip().startswith("vegtyp")).split("=")[1].split("!")[0])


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
        elif name.startswith("input_scale:"):
            # bmi-driver fork >= 7dd77ad: multiplier on a coupled input (e.g. CFE PET); 1.0 = off
            out[:, j] = 1.0
        elif model == "CFE" and name in _CFE_INI_KEYS:
            for i, c in enumerate(cats):
                out[i, j] = float(_read_ini(basin / "config" / "cat_config" / "CFE" / f"{c}.ini")[_CFE_INI_KEYS[name]])
        elif model == "NoahOWP" and name in _NOAH_CODE_DEFAULTS:
            out[:, j] = _NOAH_CODE_DEFAULTS[name]
        elif model == "NoahOWP":
            tables.setdefault(name, _noah_table_values(image, name))
            tab = tables[name]
            for i, c in enumerate(cats):
                out[i, j] = tab[0] if len(tab) == 1 else tab[_noah_vegtyp(basin, c) - 1]
        else:
            raise KeyError(f"no starting value for {model}.{name}")
    return out


def write_realization(template: dict, cats, values: np.ndarray, space: ParamSpace, path: Path,
                      routing: bool = False, output_variables=("Q_OUT",), fixed: dict = None,
                      modules=None, output_format: str = "csv"):
    """Global block keeps the template; each catchment gets its own copy with its own model_params.
    Only Q_OUT is written by default to keep output small; any module's BMI outputs can be listed.
    fixed: {cat: {model: {name: value}}} set as constants (e.g. stage-1 Noah values in stage 2).
    routing=False (calibration): t-route removed and nexus output off, because calibration targets
    catchment output and catchments run in separate processes that would collide on nexus files.
    routing=True (evaluation, one process for all catchments): t-route kept and nexus output on,
    since t-route reads the nexus files.
    modules: keep only these model types (e.g. ("NoahOWP",) for stage 1: SWE doesn't depend on
    SLoTH or CFE, which only consume Noah's outputs). None keeps the template's chain.
    output_format "f64": bmi-driver's binary output in outputs/f64 (fork builds f64-*, not 24bd5b8)."""
    real = copy.deepcopy(template)
    if not routing:
        real.pop("routing", None)
    real.pop("output_root", None)
    real["output"] = {"root": "./outputs/ngen/", "catchment": {"enable": True}, "nexus": {"enable": routing}}
    glob_form = real["global"]["formulations"][0]
    glob_form["params"]["output_variables"] = list(output_variables)
    if modules is not None:
        glob_form["params"]["modules"] = [m for m in glob_form["params"]["modules"]
                                          if m["params"]["model_type_name"] in modules]
        glob_form["params"]["main_output_variable"] = output_variables[0]
    if output_format == "f64":
        real["output_format"], real["output_root"] = "f64", F64_DIR
    forcing = real["global"]["forcing"]
    # ngen bug (CIROH-UA/ngen aebd1ee, still on ngiab head 2026-11-03): with enable_cache=false the
    # NetCDF provider reads row = the catchment's *internal* index once a process holds a subset of
    # the file's catchments, i.e. most catchments get another catchment's forcing. The cached path
    # reads the right rows (verified bit-identical to a single-row forcing file).
    forcing["enable_cache"] = True
    if NATIVE_ENGINE:
        for mod in glob_form["params"]["modules"]:
            lib = mod["params"].get("library_file", "")
            if lib.startswith("/dmod/shared_libs/"):
                mod["params"]["library_file"] = _native_lib(lib)
    real["catchments"] = {}
    for i, cat in enumerate(cats):
        form = copy.deepcopy(glob_form)
        for mod in form["params"]["modules"]:
            p = mod["params"]
            if "init_config" in p:
                p["init_config"] = p["init_config"].replace("{{id}}", cat)
            mt = p["model_type_name"]
            for n, v in (fixed or {}).get(cat, {}).get(mt, {}).items():
                p.setdefault("model_params", {})[n] = v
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
    if NATIVE_ENGINE:
        with open(log_file, "w") as lf:
            rc = subprocess.run([str(NATIVE_ENGINE / "bin" / "bmi-driver"), ".", "-j", str(procs), "--progress", "none"],
                                cwd=work, stdout=lf, stderr=subprocess.STDOUT).returncode
        if rc != 0:
            raise RuntimeError(f"bmi-driver (native) failed (exit {rc}); see {log_file}")
        return time.time() - t0
    cmd = ["docker", "run", "--rm", "--user", f"{os.getuid()}:{os.getgid()}",
           "-v", f"{work}:/ngen/ngen/data", "--entrypoint", "bash", image, "-c",
           f"cd /ngen/ngen/data && bmi-driver /ngen/ngen/data -j {procs} --progress none"]
    for attempt in range(2):
        with open(log_file, "w") as lf:
            rc = subprocess.run(cmd, stdout=lf, stderr=subprocess.STDOUT).returncode
        # 125 = docker itself failed (seen 2026-11-24: "grpc: the client connection is closing"),
        # not the model; retry once
        if rc != 125:
            break
        time.sleep(5)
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


def load_target(nwm_dir: Path, cats, idx: pd.DatetimeIndex, components=("qSfcLatRunoff", "qBucket")) -> np.ndarray:
    """NWM target per catchment (m3/s): the sum of `components` over the catchment's NWM reaches.
    Default is the calibration target (surface + bucket); one component alone gives that part."""
    xw = pd.read_csv(nwm_dir / "crosswalk.csv")
    ds = xr.open_dataset(next(nwm_dir.glob("nwm_chrtout_*.nc")))
    inflow = sum(ds[c] for c in components).to_pandas()
    inflow = inflow.loc[:, ~inflow.columns.duplicated()]  # files fetched before ids were de-duplicated
    # crosswalk weights split an NWM reach shared by several flowpaths (see fetch_nwm.py);
    # older crosswalks without the column count every reach once
    w = xw.assign(weight=xw["weight"] if "weight" in xw else 1.0)
    w = w[w["nwm_feature_id"].isin(inflow.columns)]
    mat = w.pivot_table(index="nwm_feature_id", columns="cat_id", values="weight", aggfunc="sum", fill_value=0.0)
    per_cat = pd.DataFrame(inflow[mat.index].to_numpy() @ mat.to_numpy(), index=inflow.index, columns=mat.columns)
    # Optional budget-scaled targets (experimental, branch budget-scaled-targets): a folder made by
    # scale_targets.py holds target_scale.csv, one volume factor per catchment. Plain NWM folders
    # don't have it, so their targets are unchanged.
    scale = nwm_dir / "target_scale.csv"
    if scale.exists():
        k = pd.read_csv(scale, index_col="cat_id")["factor"]
        per_cat = per_cat * k.reindex(per_cat.columns).fillna(1.0).to_numpy()
    return per_cat.reindex(index=idx, columns=cats).to_numpy()


def read_var(work: Path, cats, var: str, idx: pd.DatetimeIndex, engine: str = "ngen",
             output_format: str = "csv") -> np.ndarray:
    """Raw catchment output of one BMI variable, (time, n_cat), reindexed to idx."""
    if output_format == "f64":
        return np.column_stack([read_f64(work / F64_DIR, cat, var).reindex(idx).to_numpy() for cat in cats])
    out_dir = work / "outputs" / ("bmi-driver" if engine == "bmi-driver" else "ngen")
    cols = []
    for cat in cats:
        d = pd.read_csv(out_dir / f"{cat}.csv", usecols=["Time", var], parse_dates=["Time"])
        cols.append(d.set_index("Time")[var].reindex(idx).to_numpy())
    return np.column_stack(cols)


F64_DIR = "outputs/f64"


def read_f64(folder: Path, cat: str, var: str) -> pd.Series:
    """One variable from bmi-driver's f64 output (<cat>.f64 + <cat>.json); exact, no CSV rounding."""
    meta = json.loads((folder / f"{cat}.json").read_text())
    a = np.fromfile(folder / f"{cat}.f64", dtype="<f8").reshape(len(meta["columns"]), meta["n_steps"])
    idx = pd.to_datetime(meta["start_epoch"] + 3600 * np.arange(meta["n_steps"]), unit="s")
    return pd.Series(a[meta["columns"].index(var)], index=idx)


def load_land(nwm_dir: Path, cats) -> xr.Dataset:
    """NWM LDASOUT catchment means from fetch_nwm_land.py."""
    return xr.open_dataset(next(nwm_dir.glob("nwm_ldasout_*.nc"))).sel(cat_id=list(cats))


def load_precip(basin: Path, cats, idx: pd.DatetimeIndex) -> np.ndarray:
    """AORC precipitation (mm) per catchment over the hourly steps ending at idx[1:], i.e. the
    forcing rows stamped idx[0] .. idx[-2] (a forcing row at t drives the step t -> t+1h)."""
    with xr.open_dataset(basin / "forcings" / "forcings.nc") as f:
        ids = [str(i) for i in f["ids"].values]
        t = pd.to_datetime(f["Time"].isel({f["Time"].dims[0]: 0}).values, unit="s")
        rows = (t >= idx[0]) & (t < idx[-1])
        if rows.sum() != len(idx) - 1:
            sys.exit(f"forcing covers {rows.sum()} of the {len(idx) - 1} scoring steps")
        p = f["APCP_surface"].values[:, rows].sum(axis=1)  # kg/m^2 per step = mm
    pos = {c: i for i, c in enumerate(ids)}
    return np.array([p[pos[c]] for c in cats], dtype=float)


def kge_et(kge: np.ndarray, et_ratio: np.ndarray, weight: float, tolerance: float = 0.0) -> np.ndarray:
    """Flow KGE combined with an ET volume term, on KGE's scale: 1 - sqrt((1-KGE)^2 + (w*e)^2),
    e = max(0, |r - 1| - tolerance), r = simulated / NWM ET over the scoring window. ET within
    the tolerance band costs nothing, so the score there equals flow KGE."""
    with np.errstate(invalid="ignore"):
        e = np.maximum(0.0, np.abs(et_ratio - 1) - tolerance)
        f = 1 - np.sqrt((1 - kge) ** 2 + (weight * e) ** 2)
    return np.where(np.isfinite(f), f, -np.inf)


CFE_SLOW = ("NASH_LATERAL_RUNOFF", "DEEP_GW_TO_CHANNEL_FLUX")  # CFE subsurface outflow (m per step)
CFE_FAST = "GIUH_RUNOFF"                                       # CFE direct runoff after GIUH


def component_score(flow_kge: np.ndarray, slow_sim: np.ndarray, slow_obs: np.ndarray, fast_share_sim: np.ndarray,
                    fast_share_obs: np.ndarray, w_slow: float, w_share: float) -> tuple:
    """Run 7 component objective [P], on KGE's scale:
        1 - sqrt((1 - KGE_total)^2 + w_slow (1 - KGE_slow)^2 + w_share e_share^2)
    KGE_slow: CFE subsurface outflow (Nash lateral + deep GW) vs NWM qBucket, which carries most of
    NWM's flow in snowmelt-arid basins. e_share: |CFE direct-runoff share - NWM qSfcLatRunoff share|
    of window volume (a share, not a KGE: NWM's surface part is near zero in many catchments).
    Returns (score, KGE_slow, e_share)."""
    k_slow = kge_matrix(slow_sim, slow_obs)
    e_share = np.abs(fast_share_sim - fast_share_obs)
    with np.errstate(invalid="ignore"):
        f = 1 - np.sqrt((1 - flow_kge) ** 2 + w_slow * (1 - k_slow) ** 2 + w_share * e_share ** 2)
    return np.where(np.isfinite(f), f, -np.inf), k_slow, e_share


def load_fixed(path: Path, cats, skip_columns) -> dict:
    """{cat: {model: {name: value}}} from a best_params.csv, leaving out columns being calibrated."""
    bp = pd.read_csv(path).set_index("cat_id")
    out = {}
    for cat in cats:
        if cat not in bp.index:
            continue
        for col in bp.columns:
            if "." not in col or col in skip_columns:
                continue
            v = float(bp.at[cat, col])
            if not np.isfinite(v):  # blank: an earlier stage didn't touch this catchment
                continue
            model, name = col.split(".", 1)
            out.setdefault(cat, {}).setdefault(model, {})[name] = v
    return out


# ---------------------------------------------------------------- main loop
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("config")
    ap.add_argument("--name", help="run folder name under runs/ (default: config stem + timestamp)")
    ap.add_argument("--iterations", type=int, help="override [run].iterations")
    ap.add_argument("--resume", action="store_true", help="continue runs/<name> from state.npz")
    ap.add_argument("--out-root", help="folder that holds the run folder (default: the repo's runs/)")
    args = ap.parse_args()

    cfg_path = Path(args.config).resolve()
    cfg = tomllib.loads(cfg_path.read_text())
    rc = cfg["run"]
    n_iter = args.iterations if args.iterations is not None else rc["iterations"]
    name = args.name or f"{cfg_path.stem}_{time.strftime('%Y%m%d-%H%M')}"
    run_dir = (Path(args.out_root).resolve() if args.out_root else ROOT / "runs") / name
    work = run_dir / "ngiab"
    basin = ROOT / rc["basin"]

    space = ParamSpace(cfg["params"])
    template, area = load_template(basin)
    cats = list(area.index)
    # Optional catchment selection from an earlier comparison, e.g. stage 1 (Noah snow) only where
    # the uncalibrated snow is poor. Catchments left out keep the template's values.
    if "select_metrics" in rc:
        m = pd.read_csv(ROOT / rc["select_metrics"])
        if "variant" in m:
            m = m[m["variant"] == rc.get("select_variant", "baseline")]
        chosen = set(m.query(rc["select_query"])["cat_id"])
        cats = [c for c in cats if c in chosen]
        if not cats:
            sys.exit(f"no catchments match select_query: {rc['select_query']}")
    space.set_catchment_bounds(basin, cats, rc["image"])
    fixed = load_fixed(ROOT / rc["fixed_params"], cats, space.columns()) if "fixed_params" in rc else None
    target = rc.get("target", "flow")
    objective = rc.get("objective", "kge")
    # flow skill used inside the objective (kge or kge_et); see flow_score(). Default: hourly KGE.
    flow_metric = rc.get("flow_metric", "kge")
    if flow_metric not in FLOW_METRICS:
        sys.exit(f"flow_metric must be one of {FLOW_METRICS}, not {flow_metric!r}")
    if flow_metric != "kge" and target != "flow":
        sys.exit("flow_metric applies to target = \"flow\" only")
    vol_factor = 1.0
    # et_scope "cfe" scores CFE ACTUAL_ET alone (stages 2-2c); "total" adds what Noah removes before
    # CFE sees the water (canopy evaporation, sublimation): P - QINSUR - dSWE + CFE ET, which is
    # what NWM's ET counts (found in stage 2c: CFE-only ET hid ~61 mm/yr at Greenbrier).
    et_scope = rc.get("et_scope", "cfe")
    if et_scope not in ("cfe", "total"):
        sys.exit(f"et_scope must be 'cfe' or 'total', not {et_scope!r}")
    et_vars = ["ACTUAL_ET"] + (["QINSUR", "SNEQV"] if et_scope == "total" else [])
    out_vars = {"flow": ["Q_OUT"] + (et_vars if objective == "kge_et" else []), "swe": ["SNEQV"]}[target]
    # run 7 component objective (component_score): on when component_weight > 0 or share_weight > 0
    w_slow, w_share = float(rc.get("component_weight", 0.0)), float(rc.get("share_weight", 0.0))
    use_components = target == "flow" and (w_slow > 0 or w_share > 0)
    if use_components:
        if flow_metric != "kge":
            sys.exit("component objective uses hourly KGE (flow_metric = \"kge\")")
        out_vars = out_vars + [CFE_FAST, *CFE_SLOW]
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
        if NATIVE_ENGINE:
            localize_work(work)
        for sub in ("ngen", "troute", "bmi-driver"):
            d = work / "outputs" / sub
            d.mkdir(parents=True, exist_ok=True)
            for f in d.iterdir():
                f.unlink()
        shutil.copy(cfg_path, run_dir / "config.toml")
        rng = np.random.default_rng(rc["seed"])
        best_u, best_v, best_f, start_it = None, None, None, 0

    engine = rc.get("engine", "ngen")
    if NATIVE_ENGINE and engine != "bmi-driver":
        sys.exit("CAL_NATIVE_ENGINE supports engine = \"bmi-driver\" only (ngen needs the Docker image)")
    # Stage-1 speedups (2026-11-30, timed on the Mac at Black River): SWE runs only need Noah
    # (SLoTH and CFE add ~10% per launch and don't feed back), and f64 output skips CSV
    # formatting/parsing (~8%). Both opt-in; ngencal turns them on.
    model_modules = ("NoahOWP",) if (target == "swe" and rc.get("noah_only", False)) else None
    out_fmt = rc.get("output_format", "csv")
    if out_fmt not in ("csv", "f64"):
        sys.exit(f"output_format must be 'csv' or 'f64', not {out_fmt!r}")
    if out_fmt == "f64" and (engine != "bmi-driver" or target != "swe"):
        sys.exit("output_format = \"f64\" supports engine = \"bmi-driver\", target = \"swe\" only")
    if out_fmt == "f64":
        (work / F64_DIR).mkdir(parents=True, exist_ok=True)
    if target == "swe":
        # NWM land output is 3-hourly: score Noah's hourly SWE at NWM's valid times
        land = load_land(ROOT / rc["nwm_dir"], cats).sel(time=slice(rc["score_start"], rc["score_end"]))
        idx = pd.DatetimeIndex(land.time.values)
        obs = land["SNEQV"].transpose("time", "cat_id").values
    else:
        idx = pd.date_range(rc["score_start"], rc["score_end"], freq="h")
        obs = load_target(ROOT / rc["nwm_dir"], cats, idx)
        if "target_scale_usgs" in rc:
            vol_factor = usgs_volume_factor(ROOT / rc["target_scale_usgs"], obs, idx)
            obs = obs * vol_factor
        if use_components:
            if vol_factor != 1.0:
                sys.exit("component objective doesn't support target_scale_usgs")
            obs_slow = load_target(ROOT / rc["nwm_dir"], cats, idx, components=("qBucket",))
            obs_fast_share = np.nansum(obs - obs_slow, 0) / np.nansum(obs, 0)
        if objective == "kge_et":
            land = load_land(ROOT / rc["nwm_dir"], cats)
            et_win = land["ET_3h"].sel(time=slice(idx[0] + pd.Timedelta("1s"), idx[-1]))
            et_obs = et_win.sum("time").values  # mm over the window
            et_weight = float(rc.get("et_weight", 1.0))
            if et_scope == "total":
                p_win = load_precip(basin, cats, idx)  # mm over the same steps as the ET sums
    if np.isnan(obs).any():
        sys.exit("NWM target has gaps in the scoring window")

    log = open(run_dir / "run.log", "a")
    hist_path = run_dir / "history.csv"
    say = lambda s: (print(s, flush=True), log.write(s + "\n"), log.flush())
    say(f"== {name} [{rc.get('engine', 'ngen')}]: {len(cats)} catchments, {len(space.names)} params, iterations {start_it}..{n_iter}, "
        f"score {rc['score_start']} to {rc['score_end']}")
    if flow_metric != "kge" or vol_factor != 1.0:
        say(f"   flow metric {flow_metric}; target volume factor {vol_factor:.4f}")

    for it in range(start_it, n_iter + 1):
        if it == 0:
            # the uncalibrated model's own values, exactly (no unit-cube round trip), or a warm
            # start from an earlier run's best values (init_from), clipped into this run's ranges
            cand = initial_values(template, space, basin, cats, rc["image"])
            if "init_from" in rc:
                prev = pd.read_csv(ROOT / rc["init_from"]).set_index("cat_id").reindex(cats)
                for j, col in enumerate(space.columns()):
                    if col in prev:
                        ok = prev[col].notna().to_numpy()
                        cand[ok, j] = prev[col].to_numpy()[ok]
                cand = space.from_unit(space.to_unit(cand))
            cand_u = space.to_unit(cand)
        else:
            cand_u = dds_candidates(best_u, it, n_iter, rc["dds_r"], rng)
            cand = space.from_unit(cand_u)

        write_realization(template, cats, cand, space, work / "config" / "realization.json",
                          output_variables=out_vars, fixed=fixed, modules=model_modules, output_format=out_fmt)
        t_run = run_model(work, rc, cats, run_dir / "ngen_last.log")
        t0 = time.time()
        extra = {}
        if target == "swe":
            sim = read_var(work, cats, "SNEQV", idx, engine, out_fmt)
        else:
            sim = read_sim(work, cats, area, idx, engine=engine)
        if np.isnan(sim).any():
            raise RuntimeError(f"iteration {it}: simulated series has gaps (missing timesteps or catchments)")
        f = flow_score(sim, obs, idx, flow_metric)
        flow_only = f
        if use_components:
            m3s = (area[cats].to_numpy() * 1e6 / 3600.0)[None, :]  # m per hourly step -> m3/s
            slow = sum(read_var(work, cats, v, idx, engine) for v in CFE_SLOW) * m3s
            fast = read_var(work, cats, CFE_FAST, idx, engine) * m3s
            with np.errstate(invalid="ignore", divide="ignore"):
                fast_share = fast.sum(0) / (fast.sum(0) + slow.sum(0))
            f, k_slow, e_share = component_score(f, slow, obs_slow, np.nan_to_num(fast_share), obs_fast_share,
                                                 w_slow, w_share)
            extra = {"slow_kge": k_slow, "fast_share": fast_share}
        if objective == "kge_et":
            # CFE ACTUAL_ET is metres per (hourly) step; sum the steps ending in the window
            et_sim = read_var(work, cats, "ACTUAL_ET", idx[1:], engine).sum(0) * 1000.0
            extra = {"flow_kge": flow_only, **extra}
            if et_scope == "total":
                # Noah QINSUR is m/s (hourly steps); SNEQV is mm. Same steps as ACTUAL_ET.
                qinsur = read_var(work, cats, "QINSUR", idx[1:], engine).sum(0) * 3600 * 1000.0
                swe = read_var(work, cats, "SNEQV", idx[[0, -1]], engine)
                noah_loss = p_win - qinsur - (swe[1] - swe[0])
                extra["et_noah_mm"] = noah_loss
                et_sim = et_sim + noah_loss
            extra["et_ratio"] = et_sim / et_obs
            f = kge_et(f, extra["et_ratio"], et_weight, float(rc.get("et_tolerance", 0.0)))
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
        for k, v in reversed(extra.items()):
            rows.insert(0, k, v)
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
    # fixed (earlier-stage) values go in too, so best_params.csv is the complete parameter set
    for cat, models in (fixed or {}).items():
        for model, vals in models.items():
            for n, v in vals.items():
                out.loc[cat, f"{model}.{n}"] = v
    out.to_csv(run_dir / "best_params.csv")
    write_realization(template, cats, best, space, run_dir / "best_realization.json",
                      output_variables=out_vars, fixed=fixed)
    say(f"done. best params -> {run_dir / 'best_params.csv'}")


if __name__ == "__main__":
    main()
