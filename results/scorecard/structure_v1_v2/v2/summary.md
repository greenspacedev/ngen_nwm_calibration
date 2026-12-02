# Scorecard: v2

24 basins; per arm the median over QA-passing catchments (QA-excluded: M2 143, v2 143). Hourly, vs the NWM target, held-out WY2020–21 unless marked calib. Kernel scores (CFE on the bundle's Noah outputs). Mean-flow benchmark KGE -0.41.

## Main

| arm | catchments | KGE calib | **KGE held-out** | basin-median KGE | r | α | β | NSE | top-10% NSE | log NSE | vol err high | vol err low | ET ratio | pegged |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| M2 | 875 | 0.76 | **0.45** | 0.49 | 0.66 | 1.14 | 0.94 | 0.11 | -0.04 | -1.56 | -0.14 | +0.46 | 0.95 | 10% |
| v2 | 875 | 0.76 | **0.45** | 0.48 | 0.66 | 1.13 | 0.94 | 0.14 | -0.02 | -1.64 | -0.13 | +0.37 | 0.95 | 10% |

## Paired vs M2

Per-catchment difference in held-out KGE → median per basin → median across basins; basin-block bootstrap 90% CI. Seed noise floor ≈ ±0.02 at basin median (F0.5).

| arm | basin diff [90% CI] | basins better | catchment diff (median) | catchments +0.05 / −0.05 |
|---|---|---|---|---|
| v2 | +0.000 [+0.000, +0.002] | 54% | +0.000 | 19% / 16% |

## Held-out KGE by class

| class | basins | M2 | v2 |
|---|---|---|---|
| arid (rain-fed) | 5 | 0.06 | 0.04 |
| arid (snowmelt) | 2 | -0.34 | -0.35 |
| arid-like | 1 | -0.29 | -0.29 |
| mixed snow/rain | 3 | 0.65 | 0.67 |
| rain | 8 | 0.59 | 0.60 |
| snow | 5 | 0.60 | 0.60 |

Not yet in v0: SWE KGE, skill-loss gaps (X2.8), routed outlet KGE, core-hours, USGS.
Columns: r, α (sd ratio), β (mean ratio) are the KGE parts; top-10% NSE uses the time steps where the target is in its top 10%, against that subset's mean; log NSE uses ln(Q + 1% of mean target); vol err high / low is the volume error in the target's top 10% / bottom 30%; pegged is the median share of calibrated values within 1% of a range bound.
