# Optimizer comparison

45 basins, 1685 QA-passing catchments; reference `dds_1503`.

Basin diff: median over basins of each basin's median paired held-out difference vs ref, with a basin-block bootstrap 90% CI. Pegged: share of calibrated values within 1% of a range bound.

| variant | calib KGE | held-out KGE | catchment diff (median) | basin diff [90% CI] | basins better | beats ref >0.01 | worse by >0.01 | ET ratio held-out | pegged |
|---|---|---|---|---|---|---|---|---|---|
| dds_1503 | 0.766 | 0.504 | +0.0000 | +0.0000 [+0.0000, +0.0000] | 0% | 0% | 0% | 0.94 | 14% |
| dds_1503_s2 | 0.762 | 0.508 | -0.0002 | +0.0005 [-0.0023, +0.0020] | 53% | 39% | 41% | 0.94 | 14% |
| nsga2_p50_1503 | 0.774 | 0.512 | +0.0031 | +0.0023 [-0.0017, +0.0099] | 60% | 45% | 38% | 0.93 | 7% |
| nsga2_p50_1503_s2 | 0.768 | 0.517 | +0.0047 | +0.0035 [+0.0010, +0.0132] | 64% | 46% | 37% | 0.93 | 7% |
| nsga2_p20_1503 | 0.762 | 0.505 | -0.0001 | +0.0017 [-0.0010, +0.0096] | 60% | 41% | 42% | 0.93 | 11% |
| nsga2mo_p50_1503 | 0.766 | 0.493 | +0.0030 | +0.0104 [-0.0005, +0.0132] | 62% | 45% | 41% | 0.92 | 6% |
| padds_1503 | 0.771 | 0.510 | +0.0002 | -0.0007 [-0.0033, +0.0021] | 44% | 41% | 42% | 0.93 | 8% |
| all13_500x3 | 0.775 | 0.508 | +0.0010 | +0.0024 [-0.0009, +0.0067] | 60% | 41% | 39% | 0.93 | 10% |
| dds_10000 | 0.806 | 0.531 | +0.0137 | +0.0180 [+0.0102, +0.0303] | 91% | 53% | 29% | 0.92 | 17% |
| nsga2_p100_10000 | 0.806 | 0.565 | +0.0199 | +0.0220 [+0.0142, +0.0339] | 84% | 56% | 26% | 0.92 | 13% |
| nsga2mo_p100_10000 | 0.810 | 0.571 | +0.0237 | +0.0209 [+0.0097, +0.0355] | 80% | 57% | 27% | 0.92 | 11% |

## Held-out median KGE by basin group

| variant | ? | arid (rain-fed) | arid (snowmelt) | arid-like | mixed snow/rain | rain | snow |
|---|---|---|---|---|---|---|---|
| dds_1503 | -2502.702 | -0.019 | -0.179 | -0.487 | 0.558 | 0.697 | 0.649 |
| dds_1503_s2 | -2504.170 | -0.013 | -0.198 | -0.430 | 0.546 | 0.691 | 0.649 |
| nsga2_p50_1503 | -2499.199 | -0.008 | -0.200 | -0.193 | 0.538 | 0.710 | 0.654 |
| nsga2_p50_1503_s2 | -2497.846 | -0.001 | -0.182 | -0.300 | 0.539 | 0.712 | 0.653 |
| nsga2_p20_1503 | -2497.183 | -0.026 | -0.258 | -0.290 | 0.545 | 0.702 | 0.649 |
| nsga2mo_p50_1503 | -2506.556 | 0.048 | -0.117 | -0.294 | 0.505 | 0.697 | 0.654 |
| padds_1503 | -2516.073 | 0.033 | -0.096 | -0.369 | 0.566 | 0.683 | 0.650 |
| all13_500x3 | -2504.594 | -0.024 | -0.203 | -0.289 | 0.562 | 0.698 | 0.664 |
| dds_10000 | -2497.347 | 0.031 | -0.062 | -0.147 | 0.600 | 0.717 | 0.683 |
| nsga2_p100_10000 | -2496.955 | 0.043 | -0.069 | -0.080 | 0.591 | 0.710 | 0.687 |
| nsga2mo_p100_10000 | -2496.998 | 0.099 | -0.032 | -0.075 | 0.596 | 0.715 | 0.689 |

Basins per group: rain 16, arid (rain-fed) 9, snow 9, mixed snow/rain 5, arid (snowmelt) 4, arid-like 1, ? 1

## Front of `nsga2mo_p50_1503` (calibration period)

- points per front: median 50
- best flow KGE on the front: median 0.778; at that point ET ratio median 0.93
- best flow KGE with ET within ±10%: median 0.744 (1505/1685 catchments have such a point)
- flow KGE given up for ET (best on front − best within ±10%): median 0.004, 90th pct 0.317
- the scalar kge_et pick: flow KGE median 0.766, ET ratio median 0.93

## Front of `padds_1503` (calibration period)

- points per front: median 63
- best flow KGE on the front: median 0.782; at that point ET ratio median 0.93
- best flow KGE with ET within ±10%: median 0.747 (1507/1685 catchments have such a point)
- flow KGE given up for ET (best on front − best within ±10%): median 0.005, 90th pct 0.316
- the scalar kge_et pick: flow KGE median 0.771, ET ratio median 0.93

## Front of `nsga2mo_p100_10000` (calibration period)

- points per front: median 100
- best flow KGE on the front: median 0.819; at that point ET ratio median 0.92
- best flow KGE with ET within ±10%: median 0.783 (1545/1685 catchments have such a point)
- flow KGE given up for ET (best on front − best within ±10%): median 0.003, 90th pct 0.289
- the scalar kge_et pick: flow KGE median 0.810, ET ratio median 0.92
