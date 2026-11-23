# Calibration preview: Provo River (gage-10154200), 15 parameters, 2026-11-23

Per-catchment calibration of the 15 parameters the Morris screening found matter
(13 CFE + Noah SCAMAX, HVT) against NWM Retrospective v3.0 inflow per catchment.

- 53 catchments, DDS, 200 iterations, all catchments in lockstep (one ngen run per iteration,
  ~17.5 s each, ~60 min total on the laptop).
- Objective: KGE vs NWM `qSfcLatRunoff + qBucket` summed per catchment, hourly.
- **Split sample:** calibrated on WY2018-2019 (one dry year, one big snow year); WY2020-2021
  held out for validation. WY2017 is warmup.
- Baseline = the uncalibrated model (AWI's realization + each catchment's own defaults).
- Evaluation (`scripts/evaluate.py`): both parameter sets run through ngen + t-route, all
  catchments in one process, then scored. t-route output shifted -1 h (its known label offset).

Files: `summary.txt` (full output), `per_catchment.csv`, `best_params.csv`, `config.toml`, `run.log`.

## Results

| | Calibration WY2018-19 | | Validation WY2020-21 | |
|---|---:|---:|---:|---:|
| | baseline | calibrated | baseline | calibrated |
| Catchment inflow vs NWM, median KGE | 0.38 | **0.92** | 0.13 | **0.82** |
| Catchment inflow vs NWM, median bias | -53% | -1% | -63% | +7% |
| Catchments with KGE > 0.7 (of 52*) | 0 | 52 | 0 | 45 |
| Basin runoff, mm/yr (NWM 380 / 294) | 180 | 376 | 109 | 313 |
| Outlet streamflow vs NWM, KGE | 0.36 | **0.96** | 0.15 | **0.94** |
| Outlet streamflow vs USGS, KGE | 0.23 | 0.73 | 0.09 | **0.86** |
| NWM vs USGS, KGE (reference) | 0.76 | | 0.85 | |

\* excluding cat-2863832, whose NWM target is physically impossible (see below).
All 53 catchments improved in both periods.

Mean outlet flow by month, validation period (m3/s):

| | Jan | Feb | Mar | Apr | May | Jun | Jul | Aug | Sep | Oct | Nov | Dec |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| baseline | 0.26 | 0.16 | 0.10 | 0.10 | 3.69 | 5.88 | 2.47 | 1.44 | 0.75 | 1.11 | 0.67 | 0.42 |
| calibrated | 0.44 | 0.33 | 0.28 | 1.64 | 17.94 | 13.09 | 4.81 | 4.22 | 3.13 | 1.40 | 0.91 | 0.62 |
| NWM | 0.72 | 0.62 | 0.53 | 1.84 | 14.78 | 15.05 | 4.85 | 2.53 | 2.73 | 1.25 | 1.01 | 0.84 |
| USGS | 1.13 | 1.12 | 1.34 | 3.62 | 20.65 | 9.21 | 2.00 | 1.90 | 1.09 | 1.63 | 1.42 | 1.16 |

## Takeaways

- **Calibrating each catchment to NWM works, and holds up on unseen years.** Median catchment KGE
  drops from 0.92 to 0.82 out of sample, a modest loss; bias stays within 7%.
- **Matching NWM catchment by catchment reproduces NWM's river flow** even though routing was
  never in the loop: outlet KGE vs NWM 0.94 in validation (goal 3: model consistency).
- **Against the real gage, calibrated NextGen does as well as NWM** in validation (0.86 vs 0.85).
  Expected, since NWM is the target; it means nothing was lost going through NextGen.
- **Remaining pattern:** winter baseflow is still ~40% below NWM (Jan-Mar), and late summer
  (Aug-Sep) runs high. That points at the groundwater bucket (Cgw, expon, max_gw_storage) and
  is the next thing to look at in the parameters.
- **One catchment can't be calibrated:** cat-2863832 is a 0.01 km2 sliver mapped to a whole NWM
  reach; its target implies ~2,600-3,000 mm/yr of runoff (7.7x the basin median, ~4x the
  precipitation). `fetch_nwm.py` now flags these automatically (`target_check.csv`).

## Caveats

- One basin, one split. The parameter list is provisional (pending input on which to calibrate).
- 200 DDS iterations; the median was still creeping up slowly (0.908 at 150, 0.918 at 175,
  0.921 at 200).
