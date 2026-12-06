# D0.9 regression: scorecard `baseflow` vs X2.10/analyze.py (X2.9 arms, held-out WY2020-21)

## Per catchment

- rows: scorecard 2574, analyze 2574, both 2574, scorecard only 0, analyze only 0
- flash: NaN in the same catchments: True (0 NaN); max |scorecard - analyze| = 0
- big: NaN in the same catchments: True (1005 NaN); max |scorecard - analyze| = 0
- class labels that differ: 10329500 mixed snow/rain -> arid-like (scorecard GROUP_OVERRIDE)

## Medians (QA-passing catchments)

| arm | metric | scorecard card | analyze | match to 3 dp |
|---|---|---|---|---|
| S | flash | 0.6595 | 0.6595 | True |
| S | big | 0.7475 | 0.7475 | True |
| Sb | flash | 0.6474 | 0.6474 | True |
| Sb | big | 0.7384 | 0.7384 | True |
| X | flash | 0.1712 | 0.1712 | True |
| X | big | 0.7401 | 0.7401 | True |

## Paired arm - S, all basins (per catchment -> basin median -> median over basins)

| arm | metric | scorecard [90% CI] | analyze point | match to 3 dp |
|---|---|---|---|---|
| Sb | flash | -0.0014 [-0.006, +0.011] | -0.0014 | True |
| Sb | big | -0.0031 [-0.005, +0.003] | -0.0031 | True |
| X | flash | -0.3778 [-0.960, -0.220] | -0.3778 | True |
| X | big | -0.0089 [-0.042, -0.001] | -0.0089 | True |

## D0.9 guard (scorecard)

- Sb all: -0.001 -> PASS
- Sb arid (rain-fed): -0.002 -> PASS
- Sb arid (snowmelt): +1.102 -> PASS
- Sb arid-like: +0.020 -> PASS
- Sb mixed snow/rain: -0.082 -> PASS
- Sb rain: -0.003 -> PASS
- Sb snow: +0.009 -> PASS
- X all: -0.378 -> FAIL
- X arid (rain-fed): -0.431 -> FAIL
- X arid (snowmelt): -30.197 -> FAIL
- X arid-like: -0.325 -> FAIL
- X mixed snow/rain: -2.187 -> FAIL
- X rain: -0.154 -> FAIL
- X snow: -0.287 -> FAIL

ALL MEDIANS AND PAIRED POINT ESTIMATES MATCH TO 3 DP: True
guard for X: FAIL

