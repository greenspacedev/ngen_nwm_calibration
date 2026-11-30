# Iteration-count study (run 1)

Cold-start stage-2 calibration (13 CFE params, flow KGE + ET band) at each DDS budget, three seeds,
each budget its own run. Medians over catchments, then mean over seeds (range in brackets).
Held-out = WY2020-21. `QA` = catchments whose NWM target passed QA.

Finished runs: 90 of 90.

## Held-out flow KGE, QA catchments

| Basin | 100 | 200 | 500 | 1000 | 2000 |
|---|---|---|---|---|---|
| Chehalis WA | 0.756 [0.74-0.76] n=3 | 0.777 [0.78-0.78] n=3 | 0.795 [0.79-0.80] n=3 | 0.796 [0.78-0.81] n=3 | 0.826 [0.82-0.83] n=3 |
| Greenbrier WV | 0.573 [0.55-0.59] n=3 | 0.581 [0.58-0.59] n=3 | 0.586 [0.56-0.60] n=3 | 0.598 [0.59-0.61] n=3 | 0.600 [0.59-0.62] n=3 |
| Illinois | 0.731 [0.72-0.74] n=3 | 0.755 [0.75-0.76] n=3 | 0.768 [0.77-0.77] n=3 | 0.778 [0.77-0.79] n=3 | 0.784 [0.77-0.80] n=3 |
| Provo UT | 0.821 [0.81-0.84] n=3 | 0.832 [0.83-0.84] n=3 | 0.835 [0.83-0.84] n=3 | 0.841 [0.84-0.85] n=3 | 0.846 [0.84-0.85] n=3 |
| Sipsey AL | 0.816 [0.81-0.83] n=3 | 0.822 [0.81-0.83] n=3 | 0.835 [0.83-0.84] n=3 | 0.832 [0.83-0.84] n=3 | 0.836 [0.83-0.84] n=3 |
| Vermont | 0.451 [0.42-0.49] n=3 | 0.527 [0.50-0.55] n=3 | 0.550 [0.55-0.55] n=3 | 0.554 [0.55-0.56] n=3 | 0.571 [0.56-0.59] n=3 |

## Held-out flow KGE, all catchments

| Basin | 100 | 200 | 500 | 1000 | 2000 |
|---|---|---|---|---|---|
| Chehalis WA | 0.756 [0.74-0.76] n=3 | 0.777 [0.78-0.78] n=3 | 0.795 [0.79-0.80] n=3 | 0.796 [0.78-0.81] n=3 | 0.826 [0.82-0.83] n=3 |
| Greenbrier WV | 0.476 [0.47-0.48] n=3 | 0.478 [0.48-0.48] n=3 | 0.480 [0.47-0.49] n=3 | 0.447 [0.42-0.47] n=3 | 0.460 [0.45-0.47] n=3 |
| Illinois | 0.731 [0.72-0.74] n=3 | 0.755 [0.75-0.76] n=3 | 0.768 [0.77-0.77] n=3 | 0.778 [0.77-0.79] n=3 | 0.784 [0.77-0.80] n=3 |
| Provo UT | 0.819 [0.81-0.84] n=3 | 0.832 [0.83-0.84] n=3 | 0.832 [0.83-0.84] n=3 | 0.839 [0.83-0.85] n=3 | 0.846 [0.84-0.85] n=3 |
| Sipsey AL | 0.814 [0.80-0.83] n=3 | 0.821 [0.81-0.83] n=3 | 0.834 [0.83-0.84] n=3 | 0.830 [0.82-0.84] n=3 | 0.834 [0.83-0.83] n=3 |
| Vermont | 0.436 [0.41-0.47] n=3 | 0.518 [0.50-0.53] n=3 | 0.538 [0.53-0.55] n=3 | 0.545 [0.54-0.55] n=3 | 0.548 [0.54-0.55] n=3 |

## Calibration-window objective (what DDS maximized)

| Basin | 100 | 200 | 500 | 1000 | 2000 |
|---|---|---|---|---|---|
| Chehalis WA | 0.735 [0.72-0.75] n=3 | 0.766 [0.75-0.79] n=3 | 0.787 [0.76-0.81] n=3 | 0.806 [0.78-0.83] n=3 | 0.820 [0.81-0.83] n=3 |
| Greenbrier WV | 0.419 [0.41-0.43] n=3 | 0.424 [0.41-0.44] n=3 | 0.439 [0.43-0.45] n=3 | 0.454 [0.42-0.47] n=3 | 0.465 [0.45-0.47] n=3 |
| Illinois | 0.728 [0.72-0.73] n=3 | 0.743 [0.74-0.75] n=3 | 0.753 [0.75-0.76] n=3 | 0.761 [0.76-0.76] n=3 | 0.770 [0.76-0.78] n=3 |
| Provo UT | 0.859 [0.85-0.87] n=3 | 0.882 [0.88-0.89] n=3 | 0.896 [0.90-0.90] n=3 | 0.895 [0.89-0.90] n=3 | 0.898 [0.90-0.90] n=3 |
| Sipsey AL | 0.821 [0.81-0.83] n=3 | 0.834 [0.82-0.84] n=3 | 0.847 [0.84-0.85] n=3 | 0.850 [0.85-0.85] n=3 | 0.853 [0.85-0.86] n=3 |
| Vermont | 0.395 [0.33-0.44] n=3 | 0.508 [0.47-0.54] n=3 | 0.554 [0.54-0.57] n=3 | 0.560 [0.56-0.56] n=3 | 0.562 [0.55-0.58] n=3 |

## Held-out ET ratio vs NWM

| Basin | 100 | 200 | 500 | 1000 | 2000 |
|---|---|---|---|---|---|
| Chehalis WA | 1.217 [1.20-1.24] n=3 | 1.207 [1.20-1.21] n=3 | 1.186 [1.18-1.19] n=3 | 1.194 [1.19-1.20] n=3 | 1.194 [1.19-1.20] n=3 |
| Greenbrier WV | 1.330 [1.32-1.34] n=3 | 1.329 [1.33-1.33] n=3 | 1.305 [1.29-1.32] n=3 | 1.299 [1.29-1.32] n=3 | 1.275 [1.26-1.29] n=3 |
| Illinois | 1.091 [1.09-1.09] n=3 | 1.085 [1.08-1.09] n=3 | 1.085 [1.08-1.09] n=3 | 1.080 [1.08-1.08] n=3 | 1.076 [1.07-1.08] n=3 |
| Provo UT | 0.786 [0.78-0.80] n=3 | 0.762 [0.76-0.77] n=3 | 0.756 [0.75-0.76] n=3 | 0.758 [0.76-0.76] n=3 | 0.754 [0.75-0.76] n=3 |
| Sipsey AL | 1.095 [1.08-1.12] n=3 | 1.069 [1.06-1.08] n=3 | 1.066 [1.06-1.07] n=3 | 1.059 [1.05-1.06] n=3 | 1.065 [1.06-1.07] n=3 |
| Vermont | 1.255 [1.18-1.34] n=3 | 1.206 [1.17-1.25] n=3 | 1.208 [1.19-1.25] n=3 | 1.203 [1.19-1.22] n=3 | 1.200 [1.18-1.23] n=3 |

## Model time per run, hours (one core each, 16 in parallel)

| Basin | 100 | 200 | 500 | 1000 | 2000 |
|---|---|---|---|---|---|
| Chehalis WA | 0.079 [0.08-0.08] n=3 | 0.153 [0.15-0.15] n=3 | 0.392 [0.39-0.39] n=3 | 0.784 [0.78-0.78] n=3 | 1.562 [1.56-1.56] n=3 |
| Greenbrier WV | 0.231 [0.23-0.23] n=3 | 0.459 [0.46-0.46] n=3 | 1.145 [1.14-1.15] n=3 | 2.280 [2.27-2.28] n=3 | 4.555 [4.55-4.56] n=3 |
| Illinois | 0.135 [0.13-0.14] n=3 | 0.271 [0.27-0.27] n=3 | 0.674 [0.67-0.67] n=3 | 1.347 [1.35-1.35] n=3 | 2.680 [2.68-2.68] n=3 |
| Provo UT | 0.206 [0.19-0.21] n=3 | 0.422 [0.42-0.42] n=3 | 1.054 [1.05-1.06] n=3 | 2.101 [2.10-2.10] n=3 | 4.188 [4.19-4.19] n=3 |
| Sipsey AL | 0.124 [0.12-0.13] n=3 | 0.250 [0.25-0.25] n=3 | 0.623 [0.62-0.62] n=3 | 1.245 [1.24-1.25] n=3 | 2.472 [2.47-2.47] n=3 |
| Vermont | 0.115 [0.11-0.12] n=3 | 0.237 [0.24-0.24] n=3 | 0.590 [0.59-0.59] n=3 | 1.180 [1.18-1.18] n=3 | 2.343 [2.34-2.34] n=3 |

## Reading [E: this file, by_run.csv]

Held-out flow KGE gain (QA catchments, mean over seeds) between budgets:

| Basin | 100→200 | 200→500 | 500→1000 | 1000→2000 | 500→2000 |
|---|---|---|---|---|---|
| Chehalis WA | +0.022 | +0.018 | +0.001 | +0.030 | +0.031 |
| Greenbrier WV | +0.008 | +0.005 | +0.012 | +0.001 | +0.014 |
| Illinois | +0.024 | +0.014 | +0.010 | +0.006 | +0.016 |
| Provo UT | +0.011 | +0.003 | +0.006 | +0.005 | +0.011 |
| Sipsey AL | +0.006 | +0.013 | -0.003 | +0.004 | +0.001 |
| Vermont | +0.076 | +0.023 | +0.003 | +0.018 | +0.021 |
| **median** | **+0.016** | **+0.013** | **+0.005** | **+0.005** | **+0.015** |

- Most of the gain comes by 500 iterations. 500 → 2000 (4x the cost) adds a median +0.015 held-out
  KGE (range 0.00 to +0.03); 100 → 500 adds +0.03 (Vermont +0.10).
- Seed-to-seed spread (median SD 0.003-0.013) is about the size of the gains past 500, so beyond
  500 the budget buys little that is reliably distinguishable per basin.
- No sign of overfitting: held-out KGE keeps rising (slowly) with the calibration objective up to
  2000 everywhere except Sipsey (flat after 500).
- Chehalis (19 catchments, the smallest) still gains +0.03 from 1000 to 2000: small basins may
  not be the binding cost anyway.
- "All catchments" for Greenbrier falls at 1000-2000: the 18 flagged-target catchments (NWM
  budget doesn't close) get worse as calibration chases those targets harder.
- ET ratios barely move with budget (they're set by the ±10% band and the targets, not search).
- Suggested default [H]: 500 iterations, cold start. Revisit if the Rust CFE kernel makes 1000+ cheap.

Cost (Mac M4 Max, 16 jobs in parallel): ~0.14 s per catchment-iteration of a 3-year simulation
(Greenbrier: 58 catchments x 500 iterations = 1.15 h on one core).
