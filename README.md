# ngen_nwm_calibration

Per-catchment calibration of NextGen (Noah-OWP-Modular + CFE) to reproduce NWM Retrospective v3.0.
The target for each NextGen catchment is the sum of `qSfcLatRunoff + qBucket` over the NWM reaches
inside it (`q_lateral` alone doesn't close NWM's water balance).

`basins/`, `data/`, `runs/`, and `external/` are not in git (large or regenerable); see
[Rebuilding the data](#rebuilding-the-data).

| Path | Contents |
|---|---|
| `scripts/fetch_nwm.py` | crosswalk (gpkg `network.hf_id` → NWM feature_id) + NWM CHRTOUT download |
| `scripts/fetch_nwm_land.py` | NWM LDASOUT (1 km land grid: SWE, snow depth, ET, melt) averaged onto each NextGen catchment by cell-overlap area; targets for the Noah-first stage |
| `scripts/compare_noah_swe.py` | Noah-OWP SWE/melt and CFE ET vs the NWM land targets, per parameter variant (bmi-driver) |
| `scripts/compare_nwm.py` | ngen vs NWM vs USGS comparison |
| `scripts/calibrate.py` | per-catchment DDS, all catchments in lockstep, resumable |
| `scripts/evaluate.py` | baseline vs calibrated: full run with t-route, scored vs NWM and USGS, calibration and validation periods |
| `scripts/screen_morris.py` | Morris parameter screening, per catchment, same lockstep trick; `--analyze-only` for partial results |
| `config/*.toml` | calibration settings and parameter ranges (placeholders for now) |
| `basins/` | NGIAB folders used as read-only templates |
| `data/nwm/`, `data/usgs/` | downloaded targets and observations |
| `runs/<name>/` | everything a run writes (working NGIAB copy, history, best params, logs) |
| `external/` | upstream source at the commits in the NGIAB image, for reading only |
| `docs/` | write-ups (ngen NetCDF forcing bug) |
| `profiling/` | speed experiments (`profile_components.py`) and Dockerfiles for valgrind and bmi-driver images |
| `results/` | small result summaries worth keeping in git (e.g. parameter screening) |

## Known issues

- **ngen NetCDF forcing bug: always use `"enable_cache": true`.** With `enable_cache: false` (the
  NGIAB preprocessor default), `NetCDFPerFeatureDataProvider::get_value` reads NetCDF row = the
  catchment's *internal* index once a process holds a subset of the file's catchments, so most
  catchments get another catchment's forcing (MPI ranks, single-catchment runs). Present in
  CIROH-UA/ngen `aebd1ee` (image) and still on `ngiab` head `a8044482`. `calibrate.py` forces the
  cache on; verified bit-identical to a serial run of all catchments.
- `calibrate.py` runs one `ngen-serial` per catchment (12 at a time). With the cache fix this is
  no longer needed for correctness. 17 s per iteration; MPI with the cache on hasn't been timed
  yet (it was ~41 s with the cache off).
- The `awiciroh/ngiab` image segfaults unless the data is mounted at `/ngen/ngen/data`.
- Runs made before the fix used wrong forcing: `runs/check_it0`, `runs/check_it0_only`,
  `runs/iso_it0`, `runs/smoke20`. `runs/test_isolation` holds the experiments that found the bug.
- Noah's BEXP, SMCMAX, DKSAT are per-soil-layer arrays: pass them with `repeat = 4` (see
  `config/screen_*.toml`). A scalar makes the Fortran BMI bridge read past ngen's buffer.
- CFE `set_value("max_gw_storage")` changes the maximum but not the initial groundwater storage.

## Run

```
cd ngen_nwm_calibration
uv run --no-project --with "pandas,numpy,xarray,netcdf4" python scripts/calibrate.py \
    config/poc_gage-10154200.toml --name <run_name> [--iterations N] [--resume]
```

Morris screening:

```
uv run --no-project --with "pandas,numpy,xarray,netcdf4" python scripts/screen_morris.py \
    config/screen_gage-10154200.toml --name <run_name> [--resume] [--analyze-only]
```

## Rebuilding the data

Needs Docker (`docker pull awiciroh/ngiab`, v2.1.0 was used) and `uv`.

```
# 1. NGIAB basin, WY2017-2021 with AORC forcing (writes ~/ngiab_preprocess_output/gage-10154200_5yr)
uvx --from ngiab_data_preprocess ngiab-prep -i gage-10154200 -s -f -r --source aorc \
    --start 2016-10-01 --end 2021-10-01 -o gage-10154200_5yr
rsync -a --exclude raw_gridded_data.nc ~/ngiab_preprocess_output/gage-10154200_5yr basins/

# 2. Crosswalk + NWM Retrospective v3.0 target (~2 min)
uv run --no-project --with "xarray,zarr>=3,s3fs,dask,netcdf4,pandas" python scripts/fetch_nwm.py \
    basins/gage-10154200_5yr 2016-10-01 2021-10-01 data/nwm/gage-10154200

# 3. Upstream source, for reading (commits used by the awiciroh/ngiab v2.1.0 image)
git clone https://github.com/CIROH-UA/ngen external/ngen && git -C external/ngen checkout aebd1ee
git clone https://github.com/NOAA-OWP/noah-owp-modular external/noah-owp-modular && git -C external/noah-owp-modular checkout f80bd28
git clone https://github.com/NOAA-OWP/cfe external/cfe && git -C external/cfe checkout a349a95
```

USGS hourly flow for the outlet (`data/usgs/usgs_10154200_hourly_cms.csv`) came from
`dataretrieval.nwis.get_iv(sites="10154200", parameterCd="00060")`, converted to m3/s and
averaged to hourly UTC.
