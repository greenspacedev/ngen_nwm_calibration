# X3.21: calibration window vs arid transfer (WY2021 held out for every arm)

Design:
- benchmac, 24 B-dev basins, t2m4 bundles, M4, surface form m, 500 iterations, seeds 1–3, best seed per catchment.
- Arms, all contiguous windows with no hour masks:
  - A: WY2018–19 (production). Its seeds 4–6 (Ab) give the seed noise.
  - B: WY2019–20.
  - C: WY2018–20.
- `cfe-calib cluster` reads its window from the bundle header, so B and C get rewritten headers: k0/k1,
  `et_obs_mm` over k0+1..k1 and `p_win_mm` over k0..k1, as make_bundle.py does.
- Check: A reproduces the stored t2m4 seed-1 parameters exactly.

Scored with the scorecard (`--series`). Evaluated on WY2021 only with `scripts/experiments/X2.10/analyze.py --from
2020-10-01`: nMAE and KGE are recomputed from the series. On the full window that recomputation equals the
scorecard.

## Climate (basin medians; P and Q in mm, RR = Q/P)

| | WY2018 | WY2019 | WY2020 | WY2021 |
|---|---|---|---|---|
| arid RR | 0.023 | 0.058 | 0.070 | **0.012** |
| non-arid RR | 0.43 | 0.49 | 0.39 | 0.37 |

WY2021 is the driest arid year by far, and WY2018 is the closest to it. WY2020 has *lower* precipitation but a
*higher* runoff ratio. So B's window is the wettest in runoff terms, not "into the drier era" as the card
assumed. The prediction was written before this check.

## WY2021 held out, paired basin-median diff vs A [90% CI] (`tables.md`)

| arm | subset | basins | nMAE | KGE |
|---|---|---|---|---|
| seed noise (Ab) | all | 24 | −0.004 [−0.011, +0.000] | +0.003 |
| seed noise (Ab) | arid | 7 | −0.026 [−0.032, −0.006] | +0.006 |
| B (WY19–20) | all | 24 | +0.007 [−0.010, +0.009] | +0.003 |
| B | arid | 7 | **+0.086** [+0.000, +0.147] | −0.169 |
| C (WY18–20) | all | 24 | **−0.019** [−0.034, −0.002] | +0.006 [+0.002, +0.013] |
| C | non-arid | 17 | −0.004 [−0.020, +0.001] | +0.009 [+0.003, +0.014] |
| C | arid | 7 | **−0.043** [−0.203, −0.030] | +0.001 |
| C | arid rain-fed | 5 | −0.101 | +0.001 |

Arid WY2021 nMAE is around 1.1–1.2 in every arm: errors exceed the mean flow in this very dry year.

## Reading
- **Window length:** the 3-year window (C) improves WY2021 everywhere, most in arid basins (−0.043, against arid
  seed noise of −0.026). The non-arid gain is small, but KGE's CI is above 0.
- **Window climate:** dropping the dry 2018 for the wet-runoff 2020 (B) hurts arid transfer badly (+0.086 nMAE,
  KGE −0.17).
- **What matters:** the climate range of the calibration years, not their recency. This is consistent with F2.14.
- **Confound:** C is both longer and wider in climate, so this run can't separate the two.
- **Limits:**
  - The arid gain is modest next to the arid seed noise, and arid nMAE stays above 1.
  - The window is not the fix for arid transfer; F2.17 (input/target mismatch on half the arid spikes) bounds it.
- **Production consequence:**
  - A longer calibration window needs a new held-out design. Today it is WY2020–21 with 2 calibration years,
    and the bundles hold only WY2017–21.
  - The next step would be longer bundles (more NWM retrospective + AORC years), choosing the calibration years
    to span dry and wet runoff years.
  - F3.3 (older method, T1, KGE) found 7 years worse for one basin; M4 should be retested.
