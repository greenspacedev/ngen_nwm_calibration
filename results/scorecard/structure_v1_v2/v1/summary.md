# Scorecard: v1

12 basins; per arm the median over QA-passing catchments (QA-excluded: M2 49, v1 49). Hourly, vs the NWM target, held-out WY2020–21 unless marked calib. Kernel scores (CFE on the bundle's Noah outputs). Mean-flow benchmark KGE -0.41.

## Main

| arm | catchments | KGE calib | **KGE held-out** | basin-median KGE | r | α | β | NSE | top-10% NSE | log NSE | vol err high | vol err low | ET ratio | pegged |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| M2 | 459 | 0.72 | **0.43** | 0.57 | 0.71 | 1.19 | 0.91 | -0.02 | -0.41 | -1.29 | -0.15 | -0.02 | 0.82 | 10% |
| v1 | 459 | 0.66 | **0.39** | 0.55 | 0.67 | 1.22 | 0.96 | -0.07 | -0.62 | -1.05 | -0.15 | +0.19 | 0.83 | 12% |

## Paired vs M2

Per-catchment difference in held-out KGE → median per basin → median across basins; basin-block bootstrap 90% CI. Seed noise floor ≈ ±0.02 at basin median (F0.5).

| arm | basin diff [90% CI] | basins better | catchment diff (median) | catchments +0.05 / −0.05 |
|---|---|---|---|---|
| v1 | +0.000 [-0.044, +0.000] | 8% | +0.000 | 18% / 36% |

## Held-out KGE by class

| class | basins | M2 | v1 |
|---|---|---|---|
| arid (snowmelt) | 2 | -0.34 | -0.47 |
| arid-like | 1 | -0.29 | -0.33 |
| mixed snow/rain | 3 | 0.65 | 0.59 |
| rain | 1 | 0.57 | 0.57 |
| snow | 5 | 0.60 | 0.58 |

Not yet in v0: SWE KGE, skill-loss gaps (X2.8), routed outlet KGE, core-hours, USGS.
Columns: r, α (sd ratio), β (mean ratio) are the KGE parts; top-10% NSE uses the time steps where the target is in its top 10%, against that subset's mean; log NSE uses ln(Q + 1% of mean target); vol err high / low is the volume error in the target's top 10% / bottom 30%; pegged is the median share of calibrated values within 1% of a range bound.
