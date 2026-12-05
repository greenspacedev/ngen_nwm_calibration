# Rust CFE calibration kernel

Plan: `docs/cfe_rust_plan.md`. Reference semantics and golden data: `validation/REFERENCE.md`.

| Crate | What |
|---|---|
| `cfe-core/` | CFE port (Schaake or Xinanjiang + GIUH): `.ini` parser, `Params` (13 BMI names, the 3 Xinanjiang shape parameters, `pet_multiplier`), `Cfe::new` / `reset` / `step`. No I/O, no allocation in `step`. |
| `cfe-cref/` | Test-only: the C CFE from `../external/cfe` (a349a95) compiled with a BMI shim; `tests/edge_cases.rs` runs C and Rust side by side. |
| `cfe-calib/` | The calibration CLI: `calibrate` (DDS from a calibrate.py TOML config, writes calibrate.py's run files), `score` (any window, per catchment), `replay` (re-score a Python history.csv), `bench`. |
| `validation/` | `golden` binary: bit-for-bit comparison against `runs/golden_cfe_v1`; the golden-data generator (`make_golden.py`), bundle maker (`make_bundle.py`), parity analysis (`parity.py`) and image build script. |

Decisions taken without review, and how to revert each: `DECISIONS.md`. Results: `../results/cfe_rust/`.

## Commands

Rust is installed user-locally (`~/.cargo/bin`; add it to `PATH`).

```bash
cd rust
cargo test --release --workspace          # unit + differential edge-case tests (needs ../external/cfe)
cargo run --release -p cfe-validation --bin golden            # all golden data
cargo run --release -p cfe-validation --bin golden -- --filter gage-10154200/stage2 --threads 1
```

Calibrate (from the repo root; the bundle holds Noah's outputs and the NWM targets):

```bash
uv run --no-project --with "pandas,numpy,xarray,netcdf4" python rust/validation/make_bundle.py \
    runs/stage2_10154200/config.toml runs/golden_cfe_v1/gage-10154200/stage2/run runs/bundles/stage2_10154200
rust/target/release/cfe-calib calibrate runs/stage2_10154200/config.toml --bundle runs/bundles/stage2_10154200 \
    --name rust_stage2_10154200 [--seed N] [--iterations N] [--resume] [--fix-gw-init]
rust/target/release/cfe-calib score --bundle runs/bundles/stage2_10154200 --config runs/stage2_10154200/config.toml \
    --params runs/rust_stage2_10154200/best_params.csv --start 2019-10-01 --end "2021-09-30 23:00"
```

The output folder is calibrate.py's layout (history.csv, best_params.csv, best_realization.json,
config.toml, run.log), so `scripts/evaluate.py runs/<name> ...` works on it.

`--cats ids.csv` (calibrate, score) runs only part of a bundle; per-catchment results don't change.

### VPU scale (phase 4)

`validation/vpu_run.py` runs stage 2 in catchment blocks: NWM targets cut from a VPU pull
(`scripts/fetch_nwm_vpu.py`), a Noah-only bmi-driver pass (`validation/noah_pass.py`, stage 1's
`noah_only` path), a bundle per block, per-class screening on gaged sample basins, `cfe-calib
calibrate` per (block, class), then merged outputs. Every step resumes.

```bash
PKGS="xarray,zarr>=3,s3fs,dask,netcdf4,pandas,geopandas,pyogrio,pyproj,scipy,shapely"
uv run --no-project --with "$PKGS" python scripts/select_cats.py runs/vpu06/cats.csv --vpu 06 [--huc 0601 | --upstream gage-03469000]
uv run --no-project --with "$PKGS" python scripts/fetch_nwm_vpu.py region runs/vpu06/region --cats runs/vpu06/cats.csv
uv run --no-project --with "$PKGS" python scripts/fetch_nwm_vpu.py pull-flow runs/vpu06/region   # then pull-land
uv run --no-project --with "$PKGS" python rust/validation/vpu_run.py init <stage-2 config> runs/vpu06/work \
    --region runs/vpu06/region [--cats runs/vpu06/cats.csv] [--block 2000] [--name vpu06_stage2]
uv run --no-project --with "$PKGS" python rust/validation/vpu_run.py all runs/vpu06/work --procs 24 --threads 24 [--clean-noah]
uv run --no-project --with "$PKGS" python rust/validation/vpu_run.py evaluate runs/vpu06/work \
    --valid-start 2019-10-01 --valid-end "2021-09-30 23:00"
```

Outputs in `runs/<name>/`: `catchments.csv` (class labels), `screen/screen_mu_star.csv`,
`best_params.csv`, `eval_per_catchment.csv` (ngencal's columns).

The same inside the golden-data image (glibc 2.34, the libm the golden data came from):

```bash
R=/path/to/ngen_nwm_calibration; W="$R"   # W = the checkout to build (a worktree, or the repo itself)
docker run --rm --user $(id -u):$(id -g) -e HOME=/tmp -e CARGO_HOME="$W/rust/target-image/cargo-home" \
  -e CARGO_TARGET_DIR="$W/rust/target-image" -v "$R:$R" -w "$W/rust" --entrypoint bash \
  ngiab-bmidriver-fork:f64-86d6b46 -c 'cargo test --release --workspace && cargo run --release -p cfe-validation --bin golden'
```

(The repo is mounted at its own path so the `runs/`, `basins/`, `external/` symlinks resolve.)
