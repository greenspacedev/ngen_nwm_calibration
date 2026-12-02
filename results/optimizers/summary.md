# Optimizer bake-off: DDS vs NSGA-II vs PA-DDS (2026-12-02)

Tags: T1 (current NWM targets) · M2 search space (all 13 CFE parameters, stage2_all, kge_et, ET tolerance 0.1) · 45 sweep basins (B-dev + B-confirm + 1 extra) · P default (calibrate WY2018–19, held-out WY2020–21). Code: branch `optimizers-rebased` (cfe-calib `[run].optimizer`; the Mac build was f97670d, which has the same optimizer code). Driver: `queue.sh` (here), `scripts/variant_sweep.py --prune`; comparison: `scripts/optimizer_compare.py`. Full tables: `compare_all.md`, `compare_10k_nsga2_vs_dds.md`.

Why: a USU postdoc shared one basin (06910800, ~10,000 evaluations, calibration years) where NSGA-II reached KGE 0.939, DDS 0.814 (stuck from ~1,200 evaluations) and SCE-UA 0.791.

Metric: held-out flow KGE vs the NWM target per QA-passing catchment (1,685). Paired difference per catchment, median per basin, median across basins, basin-block bootstrap 90% CI (methodology protocol). Every optimizer spends exactly iterations + 1 evaluations and keeps the best scalar kge_et, so only the search differs.

## Results

| Variant (evaluations) | Basin diff vs one DDS run at 1,503 [90% CI] | Calib KGE | Values within 1% of a bound |
|---|---|---|---|
| DDS, seed 2 (1,503) | +0.000 [−0.002, +0.002] | 0.762 | 14% |
| DDS best of 3 × 500 (brief, 1,503) | +0.002 [−0.001, +0.007] | 0.775 | 10% |
| NSGA-II pop 50, seeds 1 / 2 (1,503) | +0.002 [−0.002, +0.010] / +0.004 [+0.001, +0.013] | 0.774 / 0.768 | 7% |
| NSGA-II pop 20 (1,503) | +0.002 [−0.001, +0.010] | 0.762 | 11% |
| NSGA-II two objectives, pop 50 (1,503) | +0.010 [−0.001, +0.013] | 0.766 | 6% |
| PA-DDS (1,503) | −0.001 [−0.003, +0.002] | 0.771 | 8% |
| **DDS (10,000)** | **+0.018 [+0.010, +0.030]** | 0.806 | 17% |
| **NSGA-II pop 100 (10,000)** | **+0.022 [+0.014, +0.034]** | 0.806 | 13% |
| NSGA-II two objectives, pop 100 (10,000) | +0.021 [+0.010, +0.036] | 0.810 | 11% |

Head to head at 10,000: NSGA-II minus DDS = +0.002 [+0.000, +0.003] held-out, better in 67% of basins; calibration KGE identical (0.806).

Per catchment at 10,000, the two searches often land in different places: NSGA-II beats DDS by more than 0.05 calibration KGE on 11% of catchments, and DDS beats NSGA-II by that much on 9%. Held-out, the spread is wider (25% / 19% by more than 0.05). So the "DDS gets stuck" case in the shared plot happens here too, but just as often to NSGA-II, and it averages out.

Flow vs ET (two-objective fronts): keeping ET within ±10% of NWM costs a median 0.003–0.005 flow KGE, but at least 0.29 in about 10% of catchments. The scalar kge_et pick sits near the flow end of the front (ET ratio 0.92–0.93).

## Findings

1. **Budget matters more than the optimizer.** Going from 1,503 to 10,000 evaluations gains about +0.02 held-out with either method. Switching the optimizer gains +0.002 to +0.004.
2. **NSGA-II is slightly and consistently better** at both budgets (CI just above 0 at 10,000), with a population of at least 50. A population of 20 is no better than DDS.
3. **DDS leaves about twice as many values at range bounds** (14% vs 7% at 1,503). Part of the "pegged parameters" result in the brief comes from the search, not only from the ranges.
4. The shared single-basin result (+0.12) is not representative of our setup. Differences between methods on single catchments are large in both directions.

## Implications

- Production: if compute allows, more evaluations is the bigger lever. NSGA-II (pop 50–100) is a free, small improvement at the same cost and makes pegging easier to interpret.
- Before changing ranges because of pegged parameters, recheck pegging with NSGA-II.
- Not tested: SCE-UA, hybrid restarts, or combining DDS and NSGA-II per catchment (pick the better calibration score). That last one could capture some of the ±0.05 per-catchment spread for 2× cost.
