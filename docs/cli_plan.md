# ngencal: design and plan

The command-line tool for the calibration pipeline. It is a thin layer over the repo's scripts and
the Rust kernel: each step calls code that also works on its own. Agreed with Will on 2026-11-29.

## Goals

- Clone and run: `uv run ngencal ...` from the cloned repo, the way NGIAB tools run. uv fetches
  Python and the dependencies. The compiled pieces (the model engine and the Rust kernel) are a
  one-time `ngencal setup`.
- Linux (the VM, Docker engine) and macOS (native engine).
- A clean terminal: one line per step, a final summary line, and details only with `-v`.
  Everything goes to `runs/<name>/run.log`.
- Future-proof: the same steps scale from one basin to a VPU to CONUS. Data lives in a workspace,
  not in the repo. The method is one file that each run keeps a copy of.

## Commands

    ngencal basin <gage>     one basin, end to end                        (v0)
    ngencal classify <gage>  prep + targets + qa, then print the class    (v0)
    ngencal status [run]     steps done, times, summaries                 (v0)
    ngencal doctor           check the machine                            (v0)
    ngencal setup            build the Rust kernel; link a native engine  (v0; engine build: v1)
    ngencal vpu <id>         a VPU                                        (v0 2026-12-01: no snow/screen/USGS)
    ngencal conus            CONUS                                        (planned)

## Steps of `basin`

| Step | What | Where |
|---|---|---|
| prep | ngiab-prep (AORC, method period), via uvx | `basins/gage-<id>_<WYs>/` (shared) |
| targets | NWM CHRTOUT + crosswalk, LDASOUT (ET, SWE), USGS daily | `data/nwm/...`, `data/usgs/` (shared) |
| qa | runoff and budget checks, class, warnings and suggestions | `target_check.csv`, `runs/<name>/classify.json` |
| baseline | uncalibrated model pass; Noah outputs saved as f64; SWE vs NWM | `runs/<name>/baseline_swe.csv` |
| snow | stage 1, Noah snow vs NWM SWE, only gated catchments (calibrate.py) | `runs/<name>/stage1/` |
| bundle | Noah pass with stage-1 values, then the Rust input bundle | `runs/<name>/bundle/` |
| screen | Morris on the CFE params with the Rust kernel; keep the influential ones | `runs/<name>/screen/` |
| calibrate | Rust DDS, N seeds; per catchment the best seed is kept | `runs/<name>/calibrate/`, `best_params.csv` |
| evaluate | real model (bmi-driver) uncalibrated vs calibrated, held-out years; basin total vs NWM; USGS daily and monthly | `eval.json`, `eval_per_catchment.csv` |
| report | summary files | `summary.md`, `summary.json` |

Steps record their status in `runs/<name>/state.json`, so rerunning the same `--name` resumes.
`--force STEP` redoes a step and `--restart` starts the run over. A run whose method or targets
changed refuses to resume: use a new `--name`.

## Decisions

- **Screening is a step, not a command.** Keep parameters whose median mu* (bounded KGE) is at
  least `keep_frac` (0.05) times the top one's, and at least `keep_min` (5) of them. Both can be
  changed on the command line. `--params a,b,c` skips screening. For VPUs: screen a few example
  basins per class and calibrate the rest of the class on that class's kept parameters.
- **Seeds:** `--seeds N` runs N calibrations. Per catchment, the seed with the best calibration
  score is kept, and the spread is reported.
- **USGS** is always part of evaluate: the summed catchment inflow (unrouted) against the gauge,
  daily and monthly, with NWM's summed targets scored the same way for reference.
- **Routing** is off by default. `--route` (planned, Docker/VM) adds t-route and hourly outlet
  scores.
- **Targets:** `nwm` per catchment by default. `budget` (budget-scaled, option b) is available;
  `clusters` (option a, true grouped calibration) is planned. qa suggests one when many
  catchments fail the budget check.
- **Arid:** classify detects it, warns, and the run continues as normal.
- **Overrides on the command line:** iterations, seeds, params, keep-frac/min, screen and snow
  on/off, snow iterations. Everything else goes in a `--method` file merged over
  `ngencal/method_default.toml`.

## Classification (draft thresholds in the method's `[classify]`)

The class comes from NWM's own numbers for the basin (area-weighted) and for each catchment:
- arid: runoff / P < 0.10 or ET / P > 0.85. Snowmelt-arid if peak SWE >= 50 mm, else rain-fed.
- snow: peak SWE >= 150 mm.
- mixed snow/rain: peak SWE >= 50 mm.
- rain: everything else.

Not detected yet: flat/agricultural, which needs hydrofabric slope and land-cover attributes.

## Engine

- **native:** `~/.ngencal/engine` (or `$NGENCAL_ENGINE`). It needs `bin/bmi-driver` (greenspacedev
  fork, branch `f64-output`), `lib/libcfebmi.*` and `lib/libsurfacebmi.*`, and
  `datasets/static/`. `engine/build_native.sh` builds it from source at the Docker engine's commits
  (ngen extern CMake files at CIROH-UA/ngen@aebd1ee, CFE a349a95, Noah-OWP-Modular f80bd28,
  bmi-driver 86d6b46) with a conda-forge toolchain. Tested from a clean start on macOS (M4 Max) and
  Linux (x86_64, Linux Mint 22.3): bit-identical outputs to the Docker engine (Linux, gage 04296000)
  and to the hand-built Mac engine (gage 01052500).
  `ngencal setup --engine-from <folder>` links an engine built elsewhere.
- **docker:** the image `ngiab-bmidriver-fork:f64-86d6b46` (optional; built locally from
  `engine/bmi-driver-fork.Dockerfile` and `engine/bmi-driver-f64.Dockerfile`, not on a registry).
- **Rust kernel:** `rust/target/release/cfe-calib`, built by `ngencal setup` (needs cargo), or
  `$NGENCAL_CFE_CALIB`.
- **ngiab-prep:** `uvx --python 3.11 --from ngiab_data_preprocess==4.9.4 cli`, or
  `$NGENCAL_PREP_CMD`.

## Roadmap

- **v0 (2026-11-29):** single basin, Mac native and laptop Docker; everything above except
  routing, clusters and engine building.
- **v1 (VM):** `--route` with t-route; Docker setup on the VM; `setup` builds the native engine;
  timing.
- **v2:** `ngencal vpu` on phase 4's bulk data path. v0 done 2026-12-01 (wraps the VPU 06 scripts:
  forcing pieces + join, fetch_nwm_vpu.py, vpu_blockwise.py; resumable, disk guard). Still to add:
  stage 1 snow, USGS at gauges, shards across machines. Per-class screening is dropped for now
  (`results/screen_seeds_control/summary.md`). Then `conus`.
