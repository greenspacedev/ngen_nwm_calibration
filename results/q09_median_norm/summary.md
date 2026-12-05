# Q0.9: median-normalized error columns (nMAE/med, nRMSE/med)

Diagnostic only; no objective changed. Branch `student/q09-median-norm`, 2026-12-05.

## What changed

- `rust/cfe-calib/src/flowmetric.rs`: the scorecard diagnostics (`SCORECARD_COLS`, `scorecard()`) gain
  `nmae_med` = mean|sim − NWM| / median(NWM) and `nrmse_med` = RMSE / median(NWM), after `nmae` / `nrmse`.
  `cfe-calib score` therefore writes two more columns (20 in all). The column count is now one constant,
  `SCORECARD_N = 12`.
- **Floor:** both are NaN (written as an empty field) when median(NWM) ≤ 0 or < `MEDIAN_FLOOR_FRAC` = 1% of
  mean(NWM) over the window. Why it's relative: catchment flows span orders of magnitude in m3/s, so a fixed
  m3/s floor would cut small catchments and spare big ones. Why 1%: the log NSE offset already uses 1% of the
  mean, and the floor caps the median-normalized error at 100× the mean-normalized one. Below it, the target
  is near zero most hours, and "typical flow" isn't a usable scale.
- `scripts/scorecard.py`: both are in `METRICS`, so they show up in `per_catchment.csv`, `scorecard.json` and
  as the `nMAE/med` and `nRMSE/med` columns of the Main table. NaNs are left out of the medians. A new
  `med_undefined` count says how many QA-passing catchments were left out, and the footnote prints it.
  nMAE is still the headline.
- Tests: `nmae_by_hand` is extended, and the new `median_norm_by_hand` covers a skewed series, an
  even-length median, a zero median, a median just under the floor and one just over it, and an all-zero
  target. `perfect_and_scaled` checks the two new columns. `cargo test --release`: 23 passed.

## Two-basin check (uncalibrated, held-out WY2020–21)

Kernel `cfe-calib score` (release build of this branch), each bundle's own template parameters (the
`scorecard.py --uncalibrated` way: a params.csv with only cat_id), all catchments, QA not applied.
Sources: `score_valid_<gage>.csv`, `per_catchment.csv`, `basin_table.csv` (built by `compare.py`).

| basin | catchments | NaN (under floor) | median of mean/median NWM | nMAE | nMAE/med | nRMSE | nRMSE/med | catchments with nMAE/med > nMAE |
|---|---|---|---|---|---|---|---|---|
| Sipsey AL 02450250 (humid) | 31 | 0 | 3.19 | 0.62 | 1.94 | 1.87 | 5.89 | 30 / 31 |
| Susie Ck NV 10321590 (arid) | 67 | 0 | 2.23 | 6.21 | 16.61 | 76.5 | 209.7 | 67 / 67 |

(Medians over catchments. These are uncalibrated scores, so the absolute errors are large, especially for
Susie Ck. What matters here is the ratio between the two normalizations.)

Since nMAE/med = nMAE × mean(NWM) / median(NWM) exactly, the new column is the old one scaled by how skewed
the target is. Per catchment that factor runs from 0.96 to 8.2 (Sipsey) and from 1.01 to 8.0 (Susie Ck).

**The card's prediction, part by part:**
- *Median-normalized is larger:* holds in 97 of 98 catchments. The exception is Sipsey cat-486443, whose
  median is slightly above its mean (mean/median 0.96).
- *Largest in arid catchments:* **does not hold here.** The arid basin's NWM target is less skewed
  (median factor 2.2) than the humid one's (3.2). Susie Ck's target is baseflow-like at hourly scale
  (Richards-Baker flashiness 0.056 vs Sipsey's 0.31).
- *Largest in flashy catchments:* holds as a tendency. Across all 9 standard laptop bundles (373
  catchments, `survey_bundles.csv`), Spearman between flashiness and mean/median is 0.55. The most skewed
  basins are the flashiest: 09512280 (median mean/median 38, flashiness 0.67) and Robinson Ck 05592050 (13,
  0.58).
- *Rankings change:* between these two basins, no: Sipsey is better under both normalizations. Within a
  basin, yes: catchment ranks agree only partly (Spearman of nMAE vs nMAE/med 0.51 in Sipsey, 0.63 in
  Susie Ck; 0.86 pooled). The biggest movers are the most skewed catchments. For example, Susie Ck
  cat-2869252 goes from 42nd to 90th of 98. Its mean/median is 8.0. This follows from the identity above,
  so it is arithmetic, not a separate finding.

## How often the floor triggers

Source: `survey_bundles.csv` (`survey.py`), the NWM target over each bundle's last 17544 hours, for the 9
`stage2_<gage>` bundles (373 catchments).

- **No catchment has a zero median.** The most zero hours any catchment has is 47%, and only 4 have any.
  The bucket part of the target keeps the hourly median above zero almost everywhere.
- **1 catchment is under the 1% floor:** 09512280 cat-2716294. Its median is 1e-5 m3/s and its mean is
  0.0022 m3/s (ratio 0.0046). The target is stored in steps of 1e-5 m3/s (63 distinct values there), so
  that median is one storage step, and NaN is the right answer.
- 25 more catchments have median/mean between 1% and 5% (8 in Robinson Ck, 16 in 09512280 and 1 in Provo).
  There nMAE/med is 20–100× nMAE. They are defined but dominated by the denominator. If the column is
  later used for anything but diagnosis, consider a higher floor (5% would cut 26 of 373).

## Checks

- Independent check (`compare.py`): I read the NWM target straight from each bundle's `series.f64` in numpy.
  The kernel's NaN pattern equals the floor rule applied in Python for all 98 catchments. Where the columns
  are defined, `nmae_med / nmae` equals numpy mean/median to 3.3e-16 relative, and `nrmse_med / nrmse` to
  2.2e-16 (`ranks.json`).
- `scorecard.py score --uncalibrated` + `report` ran end to end on scratch run folders that symlink the two
  bundles. Its `score_valid.csv` files are byte-identical to the direct kernel runs. The report is in
  `scorecard_uncalibrated/summary.md`. Its QA-passing medians (93 catchments) are nMAE/med 9.40 and
  nRMSE/med 116.5. They pool both basins, so they differ from the per-basin table above.
- NaN path in the report: I blanked `nmae_med` / `nrmse_med` for 3 Susie Ck rows in a copy. The report then
  printed "3 catchments" undefined and medians over the rest (9.11 / 108.19).
- `scorecard.py` needs Python ≥ 3.12 (nested f-string quotes, already in the file before this change);
  `uv run --no-project --python 3.12 ...`.
