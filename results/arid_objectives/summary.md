# Arid objectives at Susie Ck NV (run 2)

Cold-start stage-2 calibration, 500 iterations, three seeds per variant; variants differ only in the
flow score inside the objective (and e: targets rescaled to the USGS outlet volume). Every run is
scored on every metric against the UNSCALED NWM target. Catchment medians, mean over seeds.
Held-out = WY2020-21 (a drought: a third of the calibration years' flow).

Finished runs: 15 of 15.

## Catchments vs NWM, validation

| Variant | hourly KGE | log KGE | monthly KGE | FDC KGE | volume ratio | ET ratio |
|---|---|---|---|---|---|---|
| a: hourly KGE (reference) | -0.626 | 0.016 | -0.133 | -0.436 | 0.875 | 0.780 |
| b: log-flow KGE | -0.727 | 0.127 | -0.247 | -0.584 | 1.116 | 0.759 |
| c: monthly KGE | -5.128 | -0.061 | -0.008 | -5.092 | 0.885 | 0.774 |
| d: flow-duration KGE | -0.545 | 0.046 | -0.166 | -0.367 | 0.750 | 0.764 |
| e: hourly KGE, USGS volume | -1.473 | 0.010 | -0.336 | -1.365 | 1.219 | 0.771 |

## Catchments vs NWM, calibration

| Variant | hourly KGE | log KGE | monthly KGE | FDC KGE | volume ratio | ET ratio |
|---|---|---|---|---|---|---|
| a: hourly KGE (reference) | 0.235 | -0.042 | 0.267 | 0.674 | 0.827 | 0.880 |
| b: log-flow KGE | -0.400 | 0.597 | -0.192 | -0.315 | 0.879 | 0.858 |
| c: monthly KGE | 0.035 | -0.025 | 0.431 | 0.337 | 0.949 | 0.872 |
| d: flow-duration KGE | 0.230 | -0.029 | 0.339 | 0.738 | 0.889 | 0.889 |
| e: hourly KGE, USGS volume | -0.033 | -0.042 | 0.192 | 0.260 | 1.194 | 0.875 |

## Basin total (unrouted), monthly, validation

| Variant | KGE vs NWM | KGE vs USGS | volume vs NWM | volume vs USGS |
|---|---|---|---|---|
| a: hourly KGE (reference) | 0.355 | 0.388 | 0.92 | 1.11 |
| b: log-flow KGE | 0.521 | 0.042 | 1.39 | 1.68 |
| c: monthly KGE | 0.325 | 0.162 | 1.07 | 1.29 |
| d: flow-duration KGE | 0.359 | 0.373 | 0.92 | 1.12 |
| e: hourly KGE, USGS volume | 0.253 | -0.200 | 1.32 | 1.59 |
| NWM itself (reference) | | 0.216 | | 1.21 |

## Basin total (unrouted), monthly, calibration

| Variant | KGE vs NWM | KGE vs USGS | volume vs NWM | volume vs USGS |
|---|---|---|---|---|
| a: hourly KGE (reference) | 0.488 | -0.003 | 0.79 | 0.43 |
| b: log-flow KGE | 0.423 | 0.555 | 1.34 | 0.73 |
| c: monthly KGE | 0.675 | 0.149 | 0.99 | 0.54 |
| d: flow-duration KGE | 0.524 | 0.023 | 0.82 | 0.45 |
| e: hourly KGE, USGS volume | 0.636 | 0.173 | 1.12 | 0.62 |
| NWM itself (reference) | | 0.322 | | 0.55 |

## Reading [E: this file, by_run.csv, basin_by_run.csv]

- **No objective rescues per-catchment skill in the drought years.** Held-out catchment hourly KGE
  vs NWM is negative for every variant (best: d, flow-duration, -0.55 [-0.59 to -0.51]; reference
  a: -0.63 [-0.72 to -0.58]). The difference between a and d is about the seed spread.
- **Each variant wins mainly on its own metric in the calibration years and doesn't carry it into the
  drought.** Monthly KGE (c) reaches 0.43 monthly in calibration but ~0.0 held-out, and its hourly
  KGE collapses (-5.1): matching monthly means leaves the hourly shape unconstrained.
  Log-flow KGE (b) is the only variant with positive held-out log KGE (0.13), at the cost of
  hourly skill and +39% volume vs NWM.
- **USGS volume scaling (e) hurts.** The factor (1.47) comes from the wet calibration years. In the
  drought it overshoots: 1.59x USGS volume, basin monthly KGE vs USGS -0.20.
- **At basin scale, plain KGE (a) and FDC (d) already beat NWM against the gauge in the drought:**
  monthly KGE vs USGS 0.39 / 0.37 vs NWM's own 0.22, and volume 1.11x USGS vs NWM's 1.21x. In the wet
  calibration years everything calibrated to NWM inherits NWM's volume deficit (0.43-0.55x USGS).
- Reading for open question 8 [H]: the failure is in the per-catchment targets (tiny, drought-
  dominated flows) more than in the objective. Swapping the objective buys little. Candidates:
  (1) keep hourly KGE (or FDC) but judge arid catchments on basin/monthly scale with a lower
  acceptance bar; (2) regionalize arid catchments from accepted ones; (3) a longer record so the
  calibration window covers both wet and dry years (only 2 scored years here, both wetter than the
  held-out pair). Not tested: combined objectives (e.g. KGE + log KGE).
