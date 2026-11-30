# Notes for Rust phase 4 (VPU support), from the ngencal work

Written 2026-11-29 by the session that built `ngencal` v0 (branch `ngencal`). Read this before
building the VPU data path, so the two pieces share code instead of duplicating it.

## What ngencal already does that phase 4 needs

- **Native Noah pass and bundle, no Docker.** `ngencal/steps/model.py`:
  - `model_pass()` writes a realization through `calibrate.write_realization`, sets
    `output_format = "f64"`, and runs bmi-driver through `calibrate.run_bmi_driver`. That works on
    either engine: Docker, or native when `CAL_NATIVE_ENGINE` is set.
  - `bundle()` feeds that output folder to `rust/validation/make_bundle.py`.
  - This replaces `make_golden.py` for bundles. `make_golden.py` is Docker-only and is still the
    right tool for golden *validation* data.
- **The f64 engine has to be bmi-driver's `f64-output` branch** (greenspacedev/bmi-driver
  86d6b46). It's built natively on the Mac at `~/cal/engine-f64`.
- **Plan for phase 4:** build the "Noah-only bmi-driver pass" for a VPU on `model_pass()`, by
  generalising it to one shard of catchments, rather than writing a second one. If it needs a new
  signature, change it in `ngencal/steps/model.py` and keep `bundle()` working.

## Things to avoid

- `scripts/setup_arid_basin.sh` calls `make_golden.py --basins <new gage>`. That **overwrote
  `rust/validation/golden_manifest.csv`** with a 2-row manifest on 2026-11-28; it was restored on
  2026-11-29. Generating golden data for a subset of basins must not rewrite the shared manifest:
  write a separate manifest, or merge rows into it.
- `make_bundle.py` refuses configs with `select_metrics` (stage-1-style selection). ngencal never
  passes one for stage 2. Keep that true for VPU bundles.

## Interfaces ngencal will call for `ngencal vpu`

- **Bulk targets** (`scripts/fetch_nwm_vpu.py`, WIP on `cfe-rust`): ngencal expects the same
  per-basin outputs that `fetch_nwm.py` and `fetch_nwm_land.py` write. That's `crosswalk.csv`,
  `nwm_chrtout_*.nc`, `nwm_ldasout_*.nc`, `land_check.csv` and `target_check.csv`, all with the
  same columns, per shard or per VPU. The `qa` and `classify` steps then work unchanged.
- **Per-class screening:** ngencal's `screen` step is a Morris design scored with
  `cfe-calib score` (about 0.2 s per call; a whole basin takes ~25 s). For a VPU the plan is to
  screen a few example basins per class and reuse each class's kept parameters for the rest. That
  needs only the class label per basin, which `steps/classify.py` provides.
- **The workspace layout** is `basins/`, `data/nwm/`, `data/usgs/` and `runs/` under one
  `--workspace` folder (`ngencal/paths.py`). The configs ngencal generates use absolute paths, so
  the scripts run unchanged against any workspace.

## Small things found while building v0

- `calibrate.py` now takes `--out-root`, so run folders can live outside the repo's `runs/`.
- `ngiab_data_preprocess` 4.9.4 declares `Requires-Python <=3.12`, so pip rejects 3.12.x. ngencal
  runs it through `uvx --python 3.11`.
- The `dataretrieval` functions `nwis.get_dv` / `get_iv` are removed after 2027-05. ngencal uses
  `waterdata.get_daily`.
