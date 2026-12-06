# X3.22: calibration-window length on long bundles (Q3.14)

Design:
- benchmac, 24 B-dev basins, T2, surface form m, M4 objective, 500 iterations, best of 3 seeds per catchment.
- Method M4L: forcing and model from WY2011 (spin-up WY2011), one long bundle per basin (`t2m4L-<gage>`,
  `~/cal/x322/build.sh`, code a39d99f).
- Arms in the same bundles; only the calibration window changes:
  - A2: WY2018–19 (production length and years). Seeds 4–6 (A2b) give the seed noise.
  - L4: WY2016–19.
  - L8: WY2012–19 (the build's own `ngencal` calibration).
- Held-out WY2020–21 for all arms; WY2021 alone with `analyze.py --from 2020-10-01`.
- A2 / L4 via `scripts/experiments/X3.22/run.py` (X3.21 mechanics: bundle header rewritten to the window);
  `queue_mac.sh`. Scored with the scorecard (`--series`); analysis with `scripts/experiments/X2.10/analyze.py`
  and base-flow masks rebuilt for the long bundles (`baseflow_flags.py make`).
- Decision rule (card): adopt a longer window if held-out nMAE improves beyond the seed noise, KGE drops ≤ 0.02
  and the D0.9 guard passes.

## Held-out WY2020–21, paired basin-median diff vs A2 [90% CI] (`tables.md`)

| arm | subset | basins | nMAE | KGE | flash | big-storm vol |
|---|---|---|---|---|---|---|
| seed noise (A2b) | all | 24 | +0.001 [−0.003, +0.005] | +0.000 | +0.003 | +0.000 |
| L4 (4 yr) | all | 24 | +0.002 [−0.003, +0.014] | +0.008 | +0.017 | **+0.038** [+0.014, +0.052] |
| L4 | non-arid | 15 | **+0.009** [+0.002, +0.019] | +0.013 | +0.007 | +0.039 |
| L4 | arid | 9 | −0.009 [−0.064, +0.004] | −0.028 | +0.047 | +0.001 |
| L8 (8 yr) | all | 24 | +0.007 [−0.016, +0.022] | −0.005 | −0.020 | **+0.037** [+0.017, +0.100] |
| L8 | non-arid | 15 | +0.014 [−0.003, +0.034] | −0.003 | −0.005 | +0.038 |
| L8 | arid | 9 | −0.038 [−0.053, +0.009] | −0.016 | −0.067 | −0.033 |

Medians: nMAE A2 0.550, A2b 0.559, L4 0.581, L8 0.576; KGE 0.48 / 0.49 / 0.50 / 0.48.

## WY2021 alone (`tables_wy21.md`; X3.21's test year)

| arm | subset | nMAE | KGE |
|---|---|---|---|
| A2b | all | −0.001 [−0.003, +0.003] | +0.001 |
| L4 | all | **+0.017** [+0.001, +0.035] | −0.002 |
| L4 | arid | +0.054 [−0.005, +0.135] | −0.023 |
| L8 | all | +0.003 [−0.015, +0.023] | −0.010 |
| L8 | arid | −0.010 [−0.049, +0.161] | **−0.053** [−0.156, −0.029] |

## Reading

- **Rule: not adopted.** Neither longer window beats A2 on held-out nMAE. Overall L4 +0.002 and L8 +0.007 are
  within noise. Non-arid basins get slightly worse (L4 +0.009, CI above 0). The D0.9 guard passes for both
  (flash change +0.017 / −0.020).
- **Arid:** L8 −0.038 on WY2020–21, but the CI crosses 0, and on WY2021 alone it is −0.010 with KGE −0.053.
  Going further back in time is no reliable fix for arid transfer.
- **One consistent gain:** big-storm volume rises about +0.04 with either longer window (CI above 0). More years
  hold more big storms to fit. It doesn't show up in nMAE.
- **Back to X3.21 (F3.30):** its 3-year arm C (WY2018–20) beat A on WY2021. Here, adding older years
  (WY2016–17, WY2012–17) does not. So C's gain most likely came from adding **WY2020, the year next to the test
  year**, not from length. F3.30's "range, not recency" reading doesn't hold up. Recency (or WY2020 itself)
  is the better explanation. That is a hypothesis; this run doesn't test it.
- **Production consequence:** keep the 2-year window WY2018–19; long bundles are not needed for production.
  A production window ending in the most recent years is the open option (needs a held-out design that
  isn't the last two years).

## Caveats

- Two basins change class on the long bundles (classification over WY2011–21 instead of WY2017–21):
  02312200 rain → arid (rain-fed), 10329500 mixed → arid (snowmelt). Arid here is 9 basins (X3.21: 7).
  Within X3.22 every arm uses the same classes, so the paired diffs are unaffected; class-level numbers are
  not directly comparable with X3.21.
- Spin-up is WY2011 for every arm (L8 calibrates from WY2012, right after it). A2 here is not byte-identical to
  the t2m4 runs (different bundle start), but its median nMAE (0.550) is close to F0.13's 0.54.
- Arid subsets have 3–6 basins; their CIs are wide.
