# Scorecard: scored

11 basins; per arm the median over QA-passing catchments (QA-excluded: M4 27, M4r 27, M4rb 27, M4s1 27, M4s2 27, M4s3 27, PP 27, PPc 27; giant divides > 1000 km2 reported apart, D1.5: M4 0 (KGE –), M4r 0 (KGE –), M4rb 0 (KGE –), M4s1 0 (KGE –), M4s2 0 (KGE –), M4s3 0 (KGE –), PP 0 (KGE –), PPc 0 (KGE –)). Hourly, vs the NWM target, held-out WY2020–21 unless marked calib. Kernel scores (CFE on the bundle's Noah outputs). nMAE = mean |sim − NWM| / mean NWM, lower is better (headline, D0.7). Mean-flow benchmark KGE -0.41.

Run tags: M4 [T2 · M4 · B-dev]

## Main

| arm | catchments | **nMAE held-out** | nMAE calib | basin-median nMAE | KGE held-out | KGE calib | basin-median KGE | nRMSE | nMAE/med | nRMSE/med | r | α | β | NSE | top-10% NSE | log NSE | vol err high | vol err low | ET ratio | pegged |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| M4 | 362 | **0.50** | 0.43 | 0.51 | 0.55 | 0.68 | 0.54 | 1.19 | 0.78 | 2.08 | 0.72 | 0.79 | 0.88 | 0.47 | 0.28 | 0.39 | -0.29 | +0.51 | 1.07 | 9% |
| M4r | 362 | **0.50** | 0.41 | 0.49 | 0.56 | 0.69 | 0.54 | 1.14 | 0.77 | 2.01 | 0.72 | 0.81 | 0.90 | 0.47 | 0.26 | 0.43 | -0.27 | +0.55 | 1.06 | 12% |
| M4rb | 362 | **0.51** | 0.41 | 0.51 | 0.56 | 0.71 | 0.54 | 1.15 | 0.82 | 1.88 | 0.72 | 0.83 | 0.91 | 0.46 | 0.25 | 0.44 | -0.28 | +0.49 | 1.06 | 10% |
| M4s1 | 362 | **0.51** | 0.44 | 0.50 | 0.52 | 0.66 | 0.51 | 1.23 | 0.84 | 2.27 | 0.71 | 0.79 | 0.87 | 0.43 | 0.16 | 0.36 | -0.29 | +0.43 | 1.07 | 9% |
| M4s2 | 362 | **0.52** | 0.45 | 0.51 | 0.52 | 0.66 | 0.52 | 1.20 | 0.86 | 2.23 | 0.71 | 0.81 | 0.86 | 0.45 | 0.13 | 0.28 | -0.29 | +0.44 | 1.07 | 10% |
| M4s3 | 362 | **0.51** | 0.44 | 0.51 | 0.53 | 0.66 | 0.52 | 1.22 | 0.84 | 2.16 | 0.71 | 0.80 | 0.86 | 0.45 | 0.21 | 0.36 | -0.28 | +0.53 | 1.07 | 10% |
| PP | 362 | **0.50** | 0.40 | 0.50 | 0.54 | 0.69 | 0.58 | 1.15 | 0.80 | 1.95 | 0.71 | 0.79 | 0.91 | 0.45 | 0.20 | 0.43 | -0.30 | +0.62 | 1.04 | 11% |
| PPc | 362 | **0.50** | 0.41 | 0.51 | 0.55 | 0.69 | 0.58 | 1.14 | 0.80 | 1.92 | 0.71 | 0.79 | 0.90 | 0.44 | 0.22 | 0.42 | -0.29 | +0.53 | 1.05 | 11% |

## Paired vs M4r

Per-catchment difference in held-out score → median per basin → median across basins; basin-block bootstrap 90% CI. Positive = better than the reference for both metrics (nMAE as ref − arm). KGE seed noise floor ≈ ±0.02 at basin median (F0.5).

| arm | metric | basin diff [90% CI] | basins better | catchment diff (median) | catchments better / worse by 0.05 |
|---|---|---|---|---|---|
| M4 | nMAE | +0.000 [+0.000, +0.000] | 9% | +0.000 | 2% / 8% |
| M4 | KGE | +0.000 [-0.024, +0.000] | 0% | +0.000 | 6% / 15% |
| M4rb | nMAE | +0.001 [-0.011, +0.003] | 64% | +0.001 | 12% / 12% |
| M4rb | KGE | +0.001 [-0.009, +0.007] | 55% | +0.001 | 24% / 23% |
| M4s1 | nMAE | -0.012 [-0.020, -0.004] | 9% | -0.002 | 4% / 26% |
| M4s1 | KGE | -0.000 [-0.079, +0.000] | 0% | -0.004 | 15% / 33% |
| M4s2 | nMAE | -0.019 [-0.028, -0.005] | 9% | -0.010 | 3% / 29% |
| M4s2 | KGE | +0.000 [-0.057, +0.000] | 9% | -0.008 | 15% / 33% |
| M4s3 | nMAE | -0.010 [-0.026, +0.000] | 9% | -0.002 | 3% / 25% |
| M4s3 | KGE | +0.000 [-0.024, +0.000] | 0% | -0.003 | 14% / 32% |
| PP | nMAE | +0.002 [-0.013, +0.005] | 64% | +0.001 | 13% / 8% |
| PP | KGE | -0.015 [-0.027, -0.001] | 27% | -0.010 | 21% / 29% |
| PPc | nMAE | +0.003 [-0.016, +0.011] | 64% | +0.001 | 12% / 13% |
| PPc | KGE | -0.014 [-0.028, -0.008] | 18% | -0.012 | 22% / 31% |

## Held-out nMAE / KGE by class

| class | basins | M4 | M4r | M4rb | M4s1 | M4s2 | M4s3 | PP | PPc |
|---|---|---|---|---|---|---|---|---|---|
| mixed snow/rain | 3 | 0.33 / 0.60 | 0.32 / 0.65 | 0.32 / 0.67 | 0.36 / 0.51 | 0.37 / 0.49 | 0.35 / 0.55 | 0.33 / 0.61 | 0.36 / 0.60 |
| rain | 8 | 0.52 / 0.53 | 0.52 / 0.53 | 0.53 / 0.54 | 0.53 / 0.52 | 0.54 / 0.53 | 0.52 / 0.53 | 0.52 / 0.53 | 0.51 / 0.54 |

Not yet in v0: SWE KGE, skill-loss gaps (X2.8), routed outlet KGE, core-hours, USGS.
Columns: r, α (sd ratio), β (mean ratio) are the KGE parts; top-10% NSE uses the time steps where the target is in its top 10%, against that subset's mean; log NSE uses ln(Q + 1% of mean target); vol err high / low is the volume error in the target's top 10% / bottom 30%; pegged is the median share of calibrated values within 1% of a range bound. nRMSE (RMSE / mean NWM) is kept as a flashiness / peak-error flag: it tracks how flashy a basin is more than how close the fit is (F0.9). nMAE/med and nRMSE/med divide by the median NWM flow instead of the mean (diagnostic, Q0.9); they are undefined (NaN, left out of the median) where the median target is under 1% of its mean: M4 0, M4r 0, M4rb 0, M4s1 0, M4s2 0, M4s3 0, PP 0, PPc 0 catchments.
