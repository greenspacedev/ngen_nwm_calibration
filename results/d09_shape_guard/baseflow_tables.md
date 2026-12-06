# Base-flow / event split: x29scored

24 basins with a bundle; medians over QA-passing catchments. Mask: Eckhardt 2005 BFImax 0.8, threshold 0.9 (base flow / total), recession constant = 0.9 quantile of 24 h recession rates per catchment. nMAE·win = mean |sim − NWM| over the subset's hours / mean NWM over the whole window (comparable across subsets, headline); nMAE·sub = the same over the subset's own mean NWM. contrib = Σ_subset |e| / Σ_window NWM (contrib bf + contrib ev = window nMAE per catchment). Longest = the basin's longest contiguous base-flow-dominant period in the window (basin-sum target), nMAE over the subset mean. Shape (D0.9): flash = std of hour-to-hour changes of sim / NWM over consecutive event hours (1 = as flashy as NWM, < 1 smoother); big = Σ sim / Σ NWM over the top-quartile storms by NWM volume (storm = >= 12 consecutive event hours; NaN with < 8 storms). D0.9 guard: an arm fails if its basin-median flash change vs S is below -0.10.

## Held-out WY2020–21

| arm | catchments | hours flagged | nMAE | flash | big | contrib bf | contrib ev | nMAE·win bf | nMAE·win ev | nMAE·sub bf | nMAE·sub ev | KGE bf | KGE ev | bias bf | bias ev | nMAE longest | longest, basin sum |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| S | 858 | 58% | 0.53 | 0.660 | 0.747 | 0.15 | 0.37 | 0.27 | 0.93 | 0.54 | 0.54 | -0.38 | 0.47 | +0.02 | -0.12 | 0.49 | 0.29 |
| Sb | 858 | 58% | 0.53 | 0.647 | 0.738 | 0.15 | 0.36 | 0.27 | 0.92 | 0.54 | 0.54 | -0.31 | 0.48 | +0.02 | -0.12 | 0.47 | 0.42 |
| X | 858 | 58% | 0.52 | 0.171 | 0.740 | 0.12 | 0.37 | 0.21 | 0.93 | 0.46 | 0.53 | 0.22 | 0.41 | +0.01 | -0.16 | 0.44 | 0.35 |

Longest base-flow period: median 2266 h per basin.

Paired, arm − S (per catchment → basin median → median over basins, basin-block bootstrap 90% CI; nMAE / contrib: negative = arm better; KGE: positive = arm better):

| arm | nmae_all | contrib_bf | contrib_ev | nmae_bf_win | nmae_ev_win | nmae_bf_sub | nmae_ev_sub | kge_bf | kge_ev | nmae_long_sub | flash | big |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Sb | -0.001 [-0.007, +0.001] | -0.001 [-0.004, +0.001] | -0.000 [-0.002, +0.000] | -0.003 [-0.008, +0.002] | -0.001 [-0.008, +0.002] | -0.004 [-0.023, +0.005] | -0.000 [-0.004, +0.000] | +0.008 [-0.028, +0.035] | +0.000 [-0.006, +0.004] | +0.000 [-0.013, +0.006] | -0.001 [-0.006, +0.011] | -0.003 [-0.005, +0.003] |
| X | -0.020 [-0.037, -0.007] | -0.012 [-0.026, -0.006] | -0.004 [-0.014, -0.001] | -0.023 [-0.052, -0.011] | -0.015 [-0.040, -0.003] | -0.044 [-0.073, -0.026] | -0.009 [-0.031, -0.002] | +0.282 [+0.056, +0.538] | -0.019 [-0.045, +0.008] | -0.038 [-0.062, +0.000] | -0.378 [-0.960, -0.220] | -0.009 [-0.042, -0.001] |

X − S, catchment means (additive): ΔnMAE -0.036 = Δcontrib bf -0.033 + Δcontrib ev -0.003 (base-flow hours carry 93% of the change).

By class (medians; per arm: hours flagged · nMAE·win bf / ev · KGE bf / ev · nMAE longest · flash / big):

| class | basins | S | Sb | X |
|---|---|---|---|---|
| arid (rain-fed) | 5 | 56% · 0.39 / 2.35 · -9.47 / 0.28 · 0.91 · 0.484 / 0.435 | 56% · 0.42 / 2.34 · -10.29 / 0.29 · 0.98 · 0.489 / 0.421 | 56% · 0.22 / 1.94 · -1.03 / -0.27 · 1.00 · 0.068 / 0.331 |
| arid (snowmelt) | 2 | 53% · 0.72 / 1.31 · -0.71 / -0.30 · 1.06 · 0.639 / 0.357 | 53% · 0.71 / 1.30 · -0.65 / -0.36 · 0.96 · 0.626 / 0.355 | 53% · 0.67 / 1.25 · -0.35 / -0.54 · 0.91 · 0.000 / 0.123 |
| arid-like | 1 | 62% · 0.33 / 0.74 · -0.05 / -0.31 · 0.37 · 0.325 / 0.505 | 62% · 0.32 / 0.70 · -0.28 / -0.30 · 0.31 · 0.465 / 0.516 | 62% · 0.30 / 0.69 · 0.45 / -0.44 · 0.33 · 0.000 / 0.818 |
| mixed snow/rain | 3 | 55% · 0.17 / 0.56 · 0.37 / 0.59 · 0.18 · 2.635 / 0.781 | 55% · 0.16 / 0.59 · 0.37 / 0.60 · 0.17 · 2.936 / 0.772 | 55% · 0.17 / 0.58 · 0.49 / 0.59 · 0.17 · 0.221 / 0.774 |
| rain | 8 | 56% · 0.25 / 0.83 · -0.52 / 0.51 · 0.57 · 0.654 / 0.723 | 56% · 0.26 / 0.82 · -0.36 / 0.52 · 0.62 · 0.678 / 0.726 | 56% · 0.19 / 0.86 · 0.25 / 0.48 · 0.35 · 0.277 / 0.734 |
| snow | 5 | 62% · 0.20 / 0.69 · 0.43 / 0.56 · 0.36 · 0.796 / 1.009 | 62% · 0.19 / 0.68 · 0.38 / 0.57 · 0.34 · 0.755 / 1.007 | 62% · 0.17 / 0.69 · 0.52 / 0.57 · 0.34 · 0.238 / 0.970 |

Paired X − S by class (basin median of per-catchment differences, 90% CI):

| class | basins | nmae_all | contrib_bf | contrib_ev | nmae_bf_win | nmae_ev_win | kge_bf | kge_ev | nmae_long_sub | flash | big |
|---|---|---|---|---|---|---|---|---|---|---|---|
| arid (rain-fed) | 5 | -0.039 [-0.185, -0.034] | -0.119 [-0.126, +0.009] | -0.033 [-0.095, +0.092] | -0.187 [-0.243, +0.067] | -0.060 [-0.152, +2.397] | +3.298 [-0.265, +12.965] | -0.068 [-1.120, +0.155] | -0.000 [-4.161, +0.083] | -0.431 [-986.440, -0.014] | -0.170 [-0.356, -0.088] |
| arid (snowmelt) | 2 | -0.067 [-0.084, -0.050] | -0.036 [-0.042, -0.029] | -0.026 [-0.048, -0.003] | -0.060 [-0.064, -0.056] | -0.064 [-0.096, -0.032] | +0.478 [+0.211, +0.745] | -0.147 [-0.276, -0.018] | -0.081 [-0.134, -0.028] | -30.197 [-59.953, -0.441] | -0.217 [-0.217, -0.217] |
| arid-like | 1 | -0.033 [-0.033, -0.033] | -0.014 [-0.014, -0.014] | -0.019 [-0.019, -0.019] | -0.022 [-0.022, -0.022] | -0.046 [-0.046, -0.046] | +0.438 [+0.438, +0.438] | -0.111 [-0.111, -0.111] | -0.043 [-0.043, -0.043] | -0.325 [-0.325, -0.325] | +0.027 [+0.027, +0.027] |
| mixed snow/rain | 3 | -0.002 [-0.016, +0.000] | -0.002 [-0.009, +0.002] | -0.004 [-0.010, +0.001] | -0.004 [-0.025, +0.006] | -0.010 [-0.016, +0.003] | +0.054 [+0.030, +0.219] | +0.009 [-0.020, +0.017] | +0.018 [-0.034, +0.085] | -2.187 [-2.770, -0.118] | -0.002 [-0.028, +0.024] |
| rain | 8 | -0.011 [-0.050, -0.006] | -0.012 [-0.027, -0.007] | -0.003 [-0.025, +0.006] | -0.022 [-0.052, -0.015] | -0.008 [-0.058, +0.019] | +0.525 [+0.198, +1.540] | -0.030 [-0.099, +0.030] | -0.080 [-0.254, -0.056] | -0.154 [-1.447, -0.113] | +0.002 [-0.006, +0.045] |
| snow | 5 | -0.007 [-0.025, -0.004] | -0.004 [-0.005, +0.001] | -0.002 [-0.009, -0.001] | -0.007 [-0.010, +0.002] | -0.006 [-0.035, -0.002] | +0.058 [-0.066, +0.479] | -0.014 [-0.026, +0.032] | +0.000 [-0.007, +0.145] | -0.287 [-118.267, -0.273] | -0.025 [-0.068, -0.009] |

- Sb: D0.9 guard: flashiness ratio change vs S = -0.00 [-0.01, +0.01] → PASS (limit -0.10)
- Sb (arid (rain-fed), 5 basins): D0.9 guard: flashiness ratio change vs S = -0.00 [-444.96, +0.02] → PASS (limit -0.10)
- Sb (arid (snowmelt), 2 basins): D0.9 guard: flashiness ratio change vs S = +1.10 [-0.01, +2.22] → PASS (limit -0.10)
- Sb (arid-like, 1 basin): D0.9 guard: flashiness ratio change vs S = +0.02 [+0.02, +0.02] → PASS (limit -0.10)
- Sb (mixed snow/rain, 3 basins): D0.9 guard: flashiness ratio change vs S = -0.08 [-0.15, -0.00] → PASS (limit -0.10)
- Sb (rain, 8 basins): D0.9 guard: flashiness ratio change vs S = -0.00 [-0.01, +0.02] → PASS (limit -0.10)
- Sb (snow, 5 basins): D0.9 guard: flashiness ratio change vs S = +0.01 [-0.03, +0.61] → PASS (limit -0.10)
- X: D0.9 guard: flashiness ratio change vs S = -0.38 [-0.96, -0.22] → FAIL (limit -0.10)
- X (arid (rain-fed), 5 basins): D0.9 guard: flashiness ratio change vs S = -0.43 [-986.44, -0.01] → FAIL (limit -0.10)
- X (arid (snowmelt), 2 basins): D0.9 guard: flashiness ratio change vs S = -30.20 [-59.95, -0.44] → FAIL (limit -0.10)
- X (arid-like, 1 basin): D0.9 guard: flashiness ratio change vs S = -0.32 [-0.32, -0.32] → FAIL (limit -0.10)
- X (mixed snow/rain, 3 basins): D0.9 guard: flashiness ratio change vs S = -2.19 [-2.77, -0.12] → FAIL (limit -0.10)
- X (rain, 8 basins): D0.9 guard: flashiness ratio change vs S = -0.15 [-1.45, -0.11] → FAIL (limit -0.10)
- X (snow, 5 basins): D0.9 guard: flashiness ratio change vs S = -0.29 [-118.27, -0.27] → FAIL (limit -0.10)

## Calibration window WY2018–19

| arm | catchments | hours flagged | nMAE | flash | big | contrib bf | contrib ev | nMAE·win bf | nMAE·win ev | nMAE·sub bf | nMAE·sub ev | KGE bf | KGE ev | bias bf | bias ev | nMAE longest | longest, basin sum |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| S | 858 | 60% | 0.45 | 0.520 | 0.773 | 0.10 | 0.34 | 0.17 | 0.85 | 0.44 | 0.46 | 0.03 | 0.53 | +0.02 | -0.11 | 0.48 | 0.42 |
| Sb | 858 | 60% | 0.45 | 0.524 | 0.771 | 0.10 | 0.33 | 0.17 | 0.84 | 0.45 | 0.46 | 0.05 | 0.52 | +0.02 | -0.11 | 0.48 | 0.48 |
| X | 858 | 60% | 0.44 | 0.202 | 0.784 | 0.08 | 0.33 | 0.14 | 0.84 | 0.38 | 0.46 | 0.45 | 0.50 | +0.01 | -0.12 | 0.37 | 0.34 |

Longest base-flow period: median 1916 h per basin.

Paired, arm − S (per catchment → basin median → median over basins, basin-block bootstrap 90% CI; nMAE / contrib: negative = arm better; KGE: positive = arm better):

| arm | nmae_all | contrib_bf | contrib_ev | nmae_bf_win | nmae_ev_win | nmae_bf_sub | nmae_ev_sub | kge_bf | kge_ev | nmae_long_sub | flash | big |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Sb | -0.001 [-0.003, -0.000] | -0.000 [-0.001, +0.001] | -0.001 [-0.001, +0.001] | -0.000 [-0.003, +0.001] | -0.002 [-0.006, +0.001] | -0.001 [-0.008, +0.005] | -0.001 [-0.003, +0.001] | +0.016 [-0.004, +0.044] | +0.001 [-0.005, +0.005] | -0.002 [-0.008, +0.000] | +0.001 [-0.009, +0.009] | -0.003 [-0.005, +0.001] |
| X | -0.009 [-0.023, -0.005] | -0.011 [-0.018, -0.006] | -0.002 [-0.005, +0.001] | -0.017 [-0.030, -0.010] | -0.005 [-0.018, +0.000] | -0.028 [-0.067, -0.020] | -0.003 [-0.013, -0.000] | +0.207 [+0.122, +0.585] | -0.019 [-0.056, +0.009] | -0.039 [-0.100, -0.011] | -0.182 [-0.600, -0.134] | -0.008 [-0.015, +0.007] |

X − S, catchment means (additive): ΔnMAE -0.019 = Δcontrib bf -0.018 + Δcontrib ev -0.001 (base-flow hours carry 92% of the change).

By class (medians; per arm: hours flagged · nMAE·win bf / ev · KGE bf / ev · nMAE longest · flash / big):

| class | basins | S | Sb | X |
|---|---|---|---|---|
| arid (rain-fed) | 5 | 54% · 0.24 / 1.67 · -6.16 / 0.29 · 0.65 · 0.485 / 0.463 | 54% · 0.26 / 1.68 · -6.39 / 0.30 · 0.68 · 0.500 / 0.510 | 54% · 0.12 / 1.56 · -0.99 / -0.20 · 0.77 · 0.117 / 0.583 |
| arid (snowmelt) | 2 | 52% · 0.44 / 1.05 · -0.51 / -0.01 · 1.03 · 0.242 / 0.630 | 52% · 0.47 / 1.04 · -0.25 / -0.02 · 1.01 · 0.210 / 0.629 | 52% · 0.38 / 1.10 · 0.49 / -0.29 · 0.94 · 0.002 / 0.612 |
| arid-like | 1 | 75% · 0.11 / 0.84 · 0.69 / -0.04 · 0.17 · 0.130 / 0.762 | 75% · 0.11 / 0.73 · 0.56 / 0.06 · 0.16 · 0.162 / 0.842 | 75% · 0.09 / 0.89 · 0.87 / -0.37 · 0.15 · 0.001 / 0.765 |
| mixed snow/rain | 3 | 55% · 0.13 / 0.52 · 0.62 / 0.55 · 0.17 · 1.393 / 0.795 | 55% · 0.13 / 0.52 · 0.62 / 0.55 · 0.18 · 1.486 / 0.795 | 55% · 0.13 / 0.52 · 0.73 / 0.57 · 0.17 · 0.227 / 0.732 |
| rain | 8 | 60% · 0.17 / 0.77 · -0.02 / 0.67 · 0.67 · 0.577 / 0.781 | 60% · 0.17 / 0.77 · 0.03 / 0.69 · 0.66 · 0.592 / 0.780 | 60% · 0.15 / 0.78 · 0.30 / 0.59 · 0.37 · 0.358 / 0.808 |
| snow | 5 | 61% · 0.14 / 0.64 · 0.55 / 0.62 · 0.26 · 0.580 / 0.944 | 61% · 0.14 / 0.66 · 0.56 / 0.63 · 0.25 · 0.575 / 0.928 | 61% · 0.13 / 0.63 · 0.63 / 0.63 · 0.25 · 0.241 / 0.932 |

Paired X − S by class (basin median of per-catchment differences, 90% CI):

| class | basins | nmae_all | contrib_bf | contrib_ev | nmae_bf_win | nmae_ev_win | kge_bf | kge_ev | nmae_long_sub | flash | big |
|---|---|---|---|---|---|---|---|---|---|---|---|
| arid (rain-fed) | 5 | -0.073 [-0.170, +0.055] | -0.028 [-0.070, -0.021] | -0.037 [-0.148, +0.117] | -0.104 [-0.138, -0.047] | -0.107 [-0.191, +0.558] | +4.022 [+0.084, +17.259] | -0.023 [-0.706, +0.155] | -0.122 [-18.547, +0.274] | -0.740 [-276.898, -0.140] | +0.010 [-0.276, +0.130] |
| arid (snowmelt) | 2 | -0.026 [-0.030, -0.022] | -0.023 [-0.036, -0.010] | -0.017 [-0.036, +0.003] | -0.042 [-0.071, -0.013] | -0.056 [-0.118, +0.005] | +0.517 [+0.102, +0.933] | -0.059 [-0.279, +0.160] | -0.086 [-0.156, -0.016] | -108.673 [-217.123, -0.223] | -0.038 [-0.038, -0.038] |
| arid-like | 1 | -0.009 [-0.009, -0.009] | -0.013 [-0.013, -0.013] | +0.002 [+0.002, +0.002] | -0.016 [-0.016, -0.016] | +0.006 [+0.006, +0.006] | +0.133 [+0.133, +0.133] | -0.260 [-0.260, -0.260] | -0.020 [-0.020, -0.020] | -0.121 [-0.121, -0.121] | -0.018 [-0.018, -0.018] |
| mixed snow/rain | 3 | -0.005 [-0.015, +0.001] | -0.001 [-0.007, -0.000] | -0.002 [-0.005, +0.001] | -0.002 [-0.018, -0.001] | -0.003 [-0.008, +0.003] | +0.315 [-0.005, +0.413] | -0.015 [-0.030, +0.061] | -0.031 [-0.310, +0.035] | -0.461 [-2.731, -0.164] | -0.007 [-0.021, +0.007] |
| rain | 8 | -0.005 [-0.016, +0.003] | -0.011 [-0.015, -0.004] | -0.002 [-0.008, +0.011] | -0.016 [-0.023, -0.008] | -0.003 [-0.017, +0.040] | +0.237 [+0.145, +1.872] | -0.059 [-0.099, +0.004] | -0.068 [-0.324, -0.032] | -0.119 [-0.481, -0.017] | -0.010 [-0.015, +0.008] |
| snow | 5 | -0.009 [-0.013, +0.004] | -0.005 [-0.008, +0.008] | -0.005 [-0.006, +0.001] | -0.008 [-0.012, +0.013] | -0.012 [-0.015, +0.004] | +0.060 [-0.031, +0.188] | +0.009 [-0.045, +0.063] | -0.000 [-0.006, +0.003] | -0.140 [-1.180, -0.085] | +0.000 [-0.015, +0.058] |

- Sb: D0.9 guard: flashiness ratio change vs S = +0.00 [-0.01, +0.01] → PASS (limit -0.10)
- Sb (arid (rain-fed), 5 basins): D0.9 guard: flashiness ratio change vs S = -0.01 [-157.10, +0.01] → PASS (limit -0.10)
- Sb (arid (snowmelt), 2 basins): D0.9 guard: flashiness ratio change vs S = +0.52 [-0.01, +1.04] → PASS (limit -0.10)
- Sb (arid-like, 1 basin): D0.9 guard: flashiness ratio change vs S = +0.01 [+0.01, +0.01] → PASS (limit -0.10)
- Sb (mixed snow/rain, 3 basins): D0.9 guard: flashiness ratio change vs S = -0.02 [-0.02, +0.01] → PASS (limit -0.10)
- Sb (rain, 8 basins): D0.9 guard: flashiness ratio change vs S = -0.01 [-0.02, +0.02] → PASS (limit -0.10)
- Sb (snow, 5 basins): D0.9 guard: flashiness ratio change vs S = +0.04 [+0.00, +0.20] → PASS (limit -0.10)
- X: D0.9 guard: flashiness ratio change vs S = -0.18 [-0.60, -0.13] → FAIL (limit -0.10)
- X (arid (rain-fed), 5 basins): D0.9 guard: flashiness ratio change vs S = -0.74 [-276.90, -0.14] → FAIL (limit -0.10)
- X (arid (snowmelt), 2 basins): D0.9 guard: flashiness ratio change vs S = -108.67 [-217.12, -0.22] → FAIL (limit -0.10)
- X (arid-like, 1 basin): D0.9 guard: flashiness ratio change vs S = -0.12 [-0.12, -0.12] → FAIL (limit -0.10)
- X (mixed snow/rain, 3 basins): D0.9 guard: flashiness ratio change vs S = -0.46 [-2.73, -0.16] → FAIL (limit -0.10)
- X (rain, 8 basins): D0.9 guard: flashiness ratio change vs S = -0.12 [-0.48, -0.02] → FAIL (limit -0.10)
- X (snow, 5 basins): D0.9 guard: flashiness ratio change vs S = -0.14 [-1.18, -0.08] → FAIL (limit -0.10)
