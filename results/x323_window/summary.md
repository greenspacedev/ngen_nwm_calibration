# X3.23: which calibration window transfers to WY2021? (Q3.14, follows X3.21 and X3.22)

Design:
- benchmac, 24 B-dev basins, T2, surface form m, M4 objective, 500 iterations, best of 3 seeds per catchment.
- Same long bundles as X3.22 (`t2m4L-<gage>`: forcing and model from WY2011, WY2011 spin-up).
- Every window ends 2020-09-30; **WY2021 is held out** (`analyze.py --from 2020-10-01`).
- Reference A2 = WY2018–19 (X3.22, production window); A2b (seeds 4–6) gives the seed noise.
- Arms: B2 WY2019–20, C3 WY2018–20, L5 WY2016–20, L9 WY2012–20.
- Runner `scripts/experiments/X3.22/run.py` (X3.23 windows), queue `scripts/experiments/X3.22/queue_x323_mac.sh`.

## WY2021, paired basin-median diff vs A2 [90% CI] (`tables_wy21.md`)

| arm | window | all (24) nMAE | non-arid (15) | arid (9) | KGE all | flash all |
|---|---|---|---|---|---|---|
| A2b | seed noise | −0.001 [−0.003, +0.003] | −0.000 | −0.004 | +0.001 | +0.005 |
| B2 | WY2019–20 | −0.009 [−0.019, +0.006] | −0.015 [−0.021, +0.006] | −0.004 | +0.009 | +0.024 |
| C3 | WY2018–20 | **−0.013 [−0.026, −0.001]** | −0.004 | −0.029 [−0.060, +0.001] | +0.005 | −0.009 |
| L5 | WY2016–20 | −0.001 [−0.014, +0.012] | −0.000 | −0.025 [−0.078, +0.076] | −0.002 | −0.001 |
| L9 | WY2012–20 | +0.004 [−0.020, +0.014] | +0.003 | +0.013 | +0.001 | −0.027 |

Medians (nMAE / KGE): A2 0.649 / 0.36, B2 0.645 / 0.42, C3 0.620 / 0.39, L5 0.671 / 0.39, L9 0.672 / 0.31.

By class, C3's gain is in snow (−0.016 [−0.049, −0.004], KGE +0.017) and arid; rain and mixed are flat.

## Reading

- **C3 reproduces X3.21's arm C on the new bundles.** The same 3-year window WY2018–20 beats WY2018–19 on WY2021:
  −0.013 here, −0.019 in X3.21. It is the only arm whose CI is below 0. The gain is small (2% of the median nMAE).
- **It isn't "WY2018 + WY2020 in the window".** L5 and L9 hold both years and gain nothing. Adding older years
  takes the gain away, as in X3.22.
- **It isn't "the most recent year" alone either.** B2 (WY2019–20) is −0.009, inside the noise, and lowers arid KGE
  (−0.060).
- What's left: a 3-year window ending just before the test year transfers slightly better than 2 years, and
  longer windows dilute it. One test year can't separate that from a WY2021-specific effect.
- No arm trips the D0.9 shape guard (all-basin flash change −0.027 to +0.024).

## Caveats

- One test year (WY2021). All arms share the WY2011 spin-up and the same bundles.
- Arid is 9 basins (6 rain-fed, 3 snowmelt) on the long-bundle classification; class CIs are wide.
- `log_nse` is NaN in these tables (also in X3.22's); nMAE and KGE are computed separately.
