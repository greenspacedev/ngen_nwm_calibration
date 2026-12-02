# Scorecard: sweep44_m1_m2

44 basins; per arm the median over QA-passing catchments (QA-excluded: M1 237, M2 237, uncalibrated 237). Hourly, vs the NWM target, held-out WY2020–21 unless marked calib. Kernel scores (CFE on the bundle's Noah outputs). Mean-flow benchmark KGE -0.41.

## Main

| arm | catchments | KGE calib | **KGE held-out** | basin-median KGE | r | α | β | NSE | top-10% NSE | log NSE | vol err high | vol err low | ET ratio | pegged |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| M1 | 1668 | 0.70 | **0.38** | 0.46 | 0.64 | 1.12 | 0.94 | 0.08 | 0.00 | -3.21 | -0.14 | +0.41 | 0.95 | 11% |
| M2 | 1668 | 0.78 | **0.52** | 0.55 | 0.70 | 1.06 | 0.97 | 0.26 | 0.13 | -1.17 | -0.11 | +0.49 | 0.94 | 9% |
| uncalibrated | 1668 | -0.40 | **-1.49** | -1.55 | 0.37 | 3.12 | 1.13 | -7.46 | -5.82 | -11.81 | -0.15 | +1.68 | 0.93 | – |

## Paired vs M1

Per-catchment difference in held-out KGE → median per basin → median across basins; basin-block bootstrap 90% CI. Seed noise floor ≈ ±0.02 at basin median (F0.5).

| arm | basin diff [90% CI] | basins better | catchment diff (median) | catchments +0.05 / −0.05 |
|---|---|---|---|---|
| M2 | +0.018 [+0.013, +0.036] | 89% | +0.033 | 45% / 13% |
| uncalibrated | -1.558 [-3.749, -0.600] | 2% | -1.653 | 1% / 96% |

## Held-out KGE by class

| class | basins | M1 | M2 | uncalibrated |
|---|---|---|---|---|
| arid (rain-fed) | 9 | -0.04 | -0.02 | -6.12 |
| arid (snowmelt) | 4 | -0.74 | -0.20 | -24.33 |
| arid-like | 1 | -0.55 | -0.29 | -11.41 |
| mixed snow/rain | 5 | 0.32 | 0.56 | -0.77 |
| rain | 16 | 0.68 | 0.70 | -0.03 |
| snow | 9 | 0.56 | 0.66 | -0.39 |

## Held-out KGE by benchmark set

| set | M1 | M2 | uncalibrated |
|---|---|---|---|
| B-confirm | 0.56 | 0.62 | -0.29 |
| B-dev | 0.28 | 0.45 | -2.06 |

Not yet in v0: SWE KGE, skill-loss gaps (X2.8), routed outlet KGE, core-hours, USGS.
Columns: r, α (sd ratio), β (mean ratio) are the KGE parts; top-10% NSE uses the time steps where the target is in its top 10%, against that subset's mean; log NSE uses ln(Q + 1% of mean target); vol err high / low is the volume error in the target's top 10% / bottom 30%; pegged is the median share of calibrated values within 1% of a range bound.
