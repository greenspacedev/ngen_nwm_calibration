# ngen_nwm_calibration

Per-catchment calibration of NextGen (Noah-OWP-Modular + CFE) to reproduce NWM Retrospective v3.0.
The target for each NextGen catchment is the sum of `qSfcLatRunoff + qBucket` over the NWM reaches
inside it (`q_lateral` alone doesn't close NWM's water balance).

The main way to use this repo is **`ngencal`**, a command-line tool that runs the whole pipeline for
a basin: data prep, NWM targets, target checks, a Noah snow stage, parameter screening, calibration
and evaluation against NWM and USGS. The underlying scripts in `scripts/` and the Rust calibration
kernel in `rust/` can also be used on their own.

## Quick start

Works on macOS and Linux. Needs [uv](https://docs.astral.sh/uv/), git, curl and a C compiler
(macOS: `xcode-select --install`; Linux: e.g. `apt install build-essential`). No Docker needed.

```
git clone https://github.com/greenspacedev/ngen_nwm_calibration
cd ngen_nwm_calibration
engine/build_native.sh        # one time (1-10 min): builds the model engine into ~/.ngencal/engine
uv run ngencal setup          # one time: builds the Rust kernel
uv run ngencal doctor         # what's ready and what's missing
uv run ngencal classify 10154200
uv run ngencal basin 10154200
```

`engine/build_native.sh` builds bmi-driver, Noah-OWP-Modular and CFE from pinned source commits with
its own toolchain in `~/.ngencal/engine-build` (Fortran, Rust and libraries from conda-forge; nothing
installed system-wide). Its outputs are bit-identical to the Docker engine's. `uv run` installs the
Python dependencies on first use. See [Engine](docs/cli_plan.md#engine) for the Docker alternative.
Rerunning the same command resumes an interrupted run. Data and runs go to `./workspace/`
(`--workspace` or `$NGENCAL_WORKSPACE` to change it).

## What a basin run does

| Step | |
|---|---|
| prep | NGIAB basin folder from `ngiab-prep` (AORC forcing, WY2017-2021 by default) |
| targets | NWM CHRTOUT (flow) and LDASOUT (snow, ET) per catchment; USGS daily flow |
| qa | target checks and basin class (snow, mixed, rain, arid); warnings for hard cases |
| baseline | uncalibrated model run |
| snow | Noah snow parameters vs NWM snow, only where Noah's snow fits poorly |
| bundle | saved Noah outputs for the Rust kernel |
| screen | Morris screening: which CFE parameters matter for this basin |
| calibrate | DDS per catchment on the Rust kernel, flow + ET objective |
| evaluate | real model on held-out years vs NWM, and the basin outlet vs USGS |
| report | `summary.md` / `summary.json` in the run folder |

The default method (time windows, iterations, parameter ranges, thresholds) is
`ngencal/method_default.toml`; `--method` takes a file of changes, and the common settings have
command-line options (`uv run ngencal basin --help`).

### A whole VPU

    uv run ngencal vpu 09 --seeds 3 --max-gb 175 --piece-months 1

Every catchment of the VPU, in four resumable steps: prep (ngiab-prep in forcing pieces, joined),
targets (NWM for the whole VPU), calibrate (blocks of 2,000 catchments on the Rust kernel, best of
`--seeds`), report (`summary.md`: medians over catchments that pass target QA, by class). `--max-gb`
stops the run (resumably) when the home folder passes that size. Not yet in VPU mode: stage 1 snow,
screening (every parameter in the method is calibrated) and the USGS comparison. CONUS is planned.

## Repository layout

| Path | Contents |
|---|---|
| `ngencal/` | the CLI: commands, steps, default method |
| `scripts/` | pipeline scripts the CLI calls (`fetch_nwm.py`, `fetch_nwm_land.py`, `check_budget.py`, `calibrate.py`, `screen_morris.py`, ...), plus one-off experiment scripts |
| `rust/` | Rust CFE calibration kernel (`cfe-calib`): bit-for-bit with C CFE, ~100x faster than the Python loop |
| `config/` | configs of past experiments (runs 1-7) |
| `results/` | summaries of past experiments worth keeping in git |
| `docs/` | `cli_plan.md` (ngencal design), `cfe_rust_plan.md`, bug write-ups. The research methodology (layers, decisions, roadmap) is kept privately; experiment results and their scripts are in `results/` and `scripts/experiments/` |
| `engine/`, `profiling/` | Dockerfiles for the bmi-driver engine and the speed experiments |
| `workspace/` | ngencal's default data and runs folder (not in git) |

`basins/`, `data/`, `runs/` and `external/` hold data from the experiments before ngencal and are
not in git (large or regenerable).

## Known issues

- **ngen NetCDF forcing bug: always use `"enable_cache": true`.** With `enable_cache: false` (the
  NGIAB preprocessor default), `NetCDFPerFeatureDataProvider::get_value` reads NetCDF row = the
  catchment's *internal* index once a process holds a subset of the file's catchments, so most
  catchments get another catchment's forcing (MPI ranks, single-catchment runs). Present in
  CIROH-UA/ngen `aebd1ee` (image) and still on `ngiab` head `a8044482`. `calibrate.py` forces the
  cache on. See `docs/ngen-netcdf-forcing-bug.txt`.
- NGIAB runs Noah in "PET mode" (`stomatal_resistance_option = 4`, `evap_srfc_resistance_option = 5`):
  six Noah parameters (MP, VCMX25, RSURF_EXP, DKSAT, REFKDT, SLOPE) have no effect on output.
- Noah's BEXP, SMCMAX, DKSAT are per-soil-layer arrays: pass them with `repeat = 4`. A scalar makes
  the Fortran BMI bridge read past ngen's buffer.
- Noah's deep-soil boundary temperature is hard-coded to 263 K with `soil_temp_boundary_option = 2`.
- CFE `set_value("max_gw_storage")` changes the maximum but not the initial groundwater storage.
- The `awiciroh/ngiab` image segfaults unless the data is mounted at `/ngen/ngen/data`.

## Using the scripts directly

Each script's docstring has its usage. For example, calibration and Morris screening from a config:

```
uv run --no-project --with "pandas,numpy,xarray,netcdf4" python scripts/calibrate.py \
    config/poc_gage-10154200.toml --name <run_name> [--iterations N] [--resume] [--out-root DIR]
uv run --no-project --with "pandas,numpy,xarray,netcdf4" python scripts/screen_morris.py \
    config/screen_gage-10154200.toml --name <run_name> [--resume] [--analyze-only]
```

Upstream source at the commits in the NGIAB image, for reading:

```
git clone https://github.com/CIROH-UA/ngen external/ngen && git -C external/ngen checkout aebd1ee
git clone https://github.com/NOAA-OWP/noah-owp-modular external/noah-owp-modular && git -C external/noah-owp-modular checkout f80bd28
git clone https://github.com/NOAA-OWP/cfe external/cfe && git -C external/cfe checkout a349a95
```
