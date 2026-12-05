# Scorecard: scorecard

2 basins; per arm the median over QA-passing catchments (QA-excluded: uncalibrated 5; giant divides > 1000 km2 reported apart, D1.5: uncalibrated 0 (KGE –)). Hourly, vs the NWM target, held-out WY2020–21 unless marked calib. Kernel scores (CFE on the bundle's Noah outputs). nMAE = mean |sim − NWM| / mean NWM, lower is better (headline, D0.7). Mean-flow benchmark KGE -0.41.

## Main

| arm | catchments | **nMAE held-out** | nMAE calib | basin-median nMAE | KGE held-out | KGE calib | basin-median KGE | nRMSE | nMAE/med | nRMSE/med | r | α | β | NSE | top-10% NSE | log NSE | vol err high | vol err low | ET ratio | pegged |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| uncalibrated | 93 | **4.22** | 3.14 | 3.22 | -10.07 | -2.99 | -11.81 | 49.54 | 9.40 | 116.51 | 0.03 | 10.31 | 3.35 | -103.72 | -12.39 | -10.04 | -0.15 | +15.38 | 0.71 | – |

## Held-out nMAE / KGE by class

| class | basins | uncalibrated |
|---|---|---|

Not yet in v0: SWE KGE, skill-loss gaps (X2.8), routed outlet KGE, core-hours, USGS.
Columns: r, α (sd ratio), β (mean ratio) are the KGE parts; top-10% NSE uses the time steps where the target is in its top 10%, against that subset's mean; log NSE uses ln(Q + 1% of mean target); vol err high / low is the volume error in the target's top 10% / bottom 30%; pegged is the median share of calibrated values within 1% of a range bound. nRMSE (RMSE / mean NWM) is kept as a flashiness / peak-error flag: it tracks how flashy a basin is more than how close the fit is (F0.9). nMAE/med and nRMSE/med divide by the median NWM flow instead of the mean (diagnostic, Q0.9); they are undefined (NaN, left out of the median) where the median target is under 1% of its mean: uncalibrated 0 catchments.
