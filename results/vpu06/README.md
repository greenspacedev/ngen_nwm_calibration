# VPU 06 (Tennessee River): full-region calibration to NWM, 2026-11-30

Every NextGen catchment in VPU 06 (14,167 catchments, 105,954 km²) calibrated to NWM Retrospective v3.0
catchment inflow with the same method as the 44-basin sweep: all 13 CFE parameters, best of 3 DDS
searches × 500 iterations per catchment, flow KGE with ET held within 10% of NWM ET. Run on a 16-core
M4 Max (64 GB) with a native bmi-driver build; calibration and evaluation took 73 minutes.

| Setting | Value |
|---|---|
| Hydrofabric | NextGen v2.2 (CONUS), subset with ngiab-prep 4.9.4 (`--vpu 06`) |
| Forcing | AORC, WY2017–21, prepped in 20 quarter-year pieces and joined (`scripts/concat_forcings.py`) |
| Target | NWM Retrospective v3.0 `qSfcLatRunoff + qBucket` per catchment (`scripts/fetch_nwm_vpu.py`) |
| Years | WY2017 warm-up; WY2018–19 calibration; WY2020–21 held out |
| Search | `cfe-calib` (Rust CFE kernel), seeds 1–3, best seed per catchment by calibration objective |
| Driver | `rust/validation/vpu_blockwise.py` on `vpu_run.py init ... --block 2000` (8 blocks) |
| Config | `config.toml` (parameter ranges and objective) |

## Results (held-out WY2020–21, KGE vs NWM inflow)

Medians over the 12,719 catchments that pass target QA (`flag` false in `catchments.csv`):

| | Calibration WY2018–19 | Held-out WY2020–21 |
|---|---|---|
| Template CFE (hydrofabric defaults) | 0.25 (IQR −0.31 to 0.49) | 0.19 (−0.47 to 0.47) |
| Calibrated | 0.83 (0.76 to 0.88) | **0.78** (0.66 to 0.85) |

89% of QA-passing catchments reach held-out KGE 0.5; 1.3% fall below the mean-flow benchmark (−0.41).
Held-out median by block (all catchments, including flagged): 0.70–0.81.

## Caveats

- **Scores come from the Rust CFE kernel** (`cfe-calib score`), not from standard CFE run in ngen. On
  French Broad R (03439000) this pipeline reproduced the basin sweep's template-CFE scores exactly
  (0.312 / 0.385).
- **1,448 catchments (10%) fail target QA** and are left out of the medians. 1,430 of them also fail the
  water-budget check (`flag_budget`). They are mostly large mainstem and reservoir reaches where NWM
  routes almost no local inflow. The cause (likely NWM's lake-reach handling of lateral inflow) is not
  verified.
- **Classes**: the classifier labels 695 of these flagged catchments "arid (rain-fed)" from their low
  NWM runoff ratio. That label is an artifact of the same QA problem; VPU 06 has no arid catchments.
- The median is over catchments, not over basins as in the sweep's tables.

## Files

| File | Contents |
|---|---|
| `config.toml` | run config (copied from `runs/vpu06.toml`) |
| `catchments.csv` | per catchment: block, area, NWM P / runoff / ET, peak SWE, class, QA flags |
| `best_params.csv` | calibrated CFE parameters per catchment (best of 3 seeds) |
| `best_seed.csv` | which seed won per catchment |
| `eval_per_catchment.csv` | KGE vs NWM per catchment: template / calibrated × calibration / held-out |
| `scripts/prep_quarters.sh` | forcing prep as run (quarter-years, resumable, hang watchdog) |
| `scripts/full.sh` | end-to-end run as executed |

The two shell scripts are the exact scripts that ran. They are kept as a record and are tied to that
machine (home-folder paths, micromamba environments, a home-folder disk cap); adapt the paths to rerun.
The forcing (~25 GB) and per-block bundles are not kept.
