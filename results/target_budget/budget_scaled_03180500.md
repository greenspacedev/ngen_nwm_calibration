# EXPERIMENT (branch budget-scaled-targets): budget-scaled targets on Greenbrier, 2026-11-25

Stage 2d (total-ET objective, PET multiplier, warm start from calib15, 500 iterations, seed 1)
rerun with `nwm_dir = data/nwm/gage-03180500_budget` (scripts/scale_targets.py; factors
0.16–6.3, median 1.65; basin volume unchanged). Runs: runs/stage2d_budget_03180500,
runs/et_diag_budget_03180500 (scored vs scaled), runs/et_diag_budget_vs_nwm_03180500 (vs NWM).
Medians over the 40 catchments not runoff-flagged; ET/Q area-weighted, held-out WY2020–21.

| Run | Scored against | Flow KGE calib | Flow KGE held-out | Total ET / NWM | Q / target | held-out KGE < 0.5 |
|---|---|---|---|---|---|---|
| stage 2d | scaled | 0.445 | 0.476 | 1.20 | 0.93 | 21/40 |
| **stage 2d, scaled targets** | **scaled** | **0.760** | **0.710** | **1.06** | 1.01 | 8/40 |
| stage 2d | NWM | 0.633 | 0.572 | 1.20 | 1.05 | 18/40 |
| stage 2d, scaled targets | NWM | 0.255 | 0.171 | 1.06 | 1.15 | 23/40 |

Basin-total catchment inflow (sum over all 58, before routing) vs NWM:

| Run | KGE calib | KGE held-out | Volume ratio held-out |
|---|---|---|---|
| stage 2d | 0.782 | 0.815 | 0.91 |
| stage 2d, scaled targets | 0.846 | 0.794 | 1.01 |

Reading: with budget-consistent targets the model matches flow and ET together (0.71 held-out,
ET within 6%), so CFE + Noah are not the limit at Greenbrier. Per-catchment parity with NWM falls
(0.57 → 0.17) because the scaled targets are a different per-catchment split of the same water;
basin-scale parity is unchanged (0.79 vs 0.82, volume closer). Decision for the advisor: is the
parity target per catchment (keep NWM's split, accept the ET mismatch) or at the basin/outlet
(budget-consistent catchments, NWM-matching totals)?
