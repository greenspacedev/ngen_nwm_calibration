# Optimizer comparison

45 basins, 1685 QA-passing catchments; reference `dds_10000`.

Basin diff: median over basins of each basin's median paired held-out difference vs ref, with a basin-block bootstrap 90% CI. Pegged: share of calibrated values within 1% of a range bound.

| variant | calib KGE | held-out KGE | catchment diff (median) | basin diff [90% CI] | basins better | beats ref >0.01 | worse by >0.01 | ET ratio held-out | pegged |
|---|---|---|---|---|---|---|---|---|---|
| nsga2_p100_10000 | 0.806 | 0.565 | +0.0022 | +0.0017 [+0.0003, +0.0032] | 67% | 42% | 32% | 0.92 | 13% |
| dds_10000 | 0.806 | 0.531 | +0.0000 | +0.0000 [+0.0000, +0.0000] | 0% | 0% | 0% | 0.92 | 17% |

## Held-out median KGE by basin group

| variant | ? | arid (rain-fed) | arid (snowmelt) | arid-like | mixed snow/rain | rain | snow |
|---|---|---|---|---|---|---|---|
| nsga2_p100_10000 | -2496.955 | 0.043 | -0.069 | -0.080 | 0.591 | 0.710 | 0.687 |
| dds_10000 | -2497.347 | 0.031 | -0.062 | -0.147 | 0.600 | 0.717 | 0.683 |

Basins per group: rain 16, snow 9, arid (rain-fed) 9, mixed snow/rain 5, arid (snowmelt) 4, ? 1, arid-like 1
