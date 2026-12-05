# Scorecard: score

44 basins; per arm the median over QA-passing catchments (QA-excluded: M2 254, t2k2m4 254, t2m2 254, t2m4 254, uncalibrated-T2 254; giant divides > 1000 km2 reported apart, D1.5: M2 0 (KGE –), t2k2m4 0 (KGE –), t2m2 0 (KGE –), t2m4 0 (KGE –), uncalibrated-T2 0 (KGE –)). Hourly, vs the NWM target, held-out WY2020–21 unless marked calib. Kernel scores (CFE on the bundle's Noah outputs). nMAE = mean |sim − NWM| / mean NWM, lower is better (headline, D0.7). Mean-flow benchmark KGE -0.41.

Run tags: M2 [T1 · M2 · B-confirm], [T1 · M2 · B-dev]; t2k2m4 [T2+k2 · M4 · B-confirm], [T2+k2 · M4 · B-dev]; t2m2 [T2 · M2 · B-confirm], [T2 · M2 · B-dev]; t2m4 [T2 · M4 · B-confirm], [T2 · M4 · B-dev]; uncalibrated-T2 [T2 · M4 · B-confirm], [T2 · M4 · B-dev]

## Main

| arm | catchments | **nMAE held-out** | nMAE calib | basin-median nMAE | KGE held-out | KGE calib | basin-median KGE | nRMSE | r | α | β | NSE | top-10% NSE | log NSE | vol err high | vol err low | ET ratio | pegged |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| M2 | 1651 | **–** | – | – | 0.52 | 0.78 | 0.55 | – | 0.71 | 1.06 | 0.97 | 0.26 | 0.14 | -1.08 | -0.11 | +0.48 | 0.94 | 9% |
| t2k2m4 | 1651 | **0.54** | 0.44 | 0.53 | 0.48 | 0.63 | 0.54 | 1.55 | 0.71 | 0.84 | 0.90 | 0.41 | 0.03 | 0.24 | -0.26 | +0.50 | 0.94 | 10% |
| t2m2 | 1651 | **0.72** | 0.59 | 0.67 | 0.50 | 0.76 | 0.53 | 1.63 | 0.69 | 1.05 | 0.96 | 0.23 | 0.07 | -1.29 | -0.13 | +0.49 | 0.94 | 10% |
| t2m4 | 1651 | **0.54** | 0.44 | 0.50 | 0.49 | 0.65 | 0.53 | 1.54 | 0.71 | 0.87 | 0.91 | 0.41 | 0.04 | 0.23 | -0.23 | +0.51 | 0.96 | 9% |
| uncalibrated-T2 | 1651 | **1.37** | 1.28 | 1.24 | -1.42 | -0.38 | -1.55 | 4.96 | 0.38 | 3.05 | 1.11 | -7.16 | -5.54 | -11.78 | -0.16 | +1.60 | 0.94 | – |

## Held-out nMAE / KGE by class

| class | basins | M2 | t2k2m4 | t2m2 | t2m4 | uncalibrated-T2 |
|---|---|---|---|---|---|---|
| arid (rain-fed) | 9 | – / 0.02 | 1.00 / -0.00 | 1.21 / -0.01 | 1.00 / 0.02 | 4.85 / -5.04 |
| arid (snowmelt) | 4 | – / -0.20 | 0.90 / -0.14 | 0.98 / -0.22 | 0.90 / -0.15 | 3.64 / -24.33 |
| arid-like | 1 | – / -0.29 | 0.53 / -0.19 | 0.95 / -0.34 | 0.50 / -0.20 | 3.01 / -11.41 |
| mixed snow/rain | 5 | – / 0.56 | 0.43 / 0.53 | 0.54 / 0.50 | 0.40 / 0.55 | 1.23 / -0.77 |
| rain | 16 | – / 0.70 | 0.48 / 0.57 | 0.64 / 0.68 | 0.48 / 0.58 | 1.08 / -0.03 |
| snow | 9 | – / 0.66 | 0.40 / 0.68 | 0.53 / 0.65 | 0.41 / 0.66 | 1.14 / -0.39 |

Not yet in v0: SWE KGE, skill-loss gaps (X2.8), routed outlet KGE, core-hours, USGS.
Columns: r, α (sd ratio), β (mean ratio) are the KGE parts; top-10% NSE uses the time steps where the target is in its top 10%, against that subset's mean; log NSE uses ln(Q + 1% of mean target); vol err high / low is the volume error in the target's top 10% / bottom 30%; pegged is the median share of calibrated values within 1% of a range bound. nRMSE (RMSE / mean NWM) is kept as a flashiness / peak-error flag: it tracks how flashy a basin is more than how close the fit is (F0.9).
