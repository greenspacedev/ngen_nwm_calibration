---
layer: 3
name: Method
question: Which calibration recipe gets closest to the ceiling at CONUS cost?
done_when: A frozen method version (M3) that passes B-confirm.
---

# Layer 3: Method

Current design (M2): stage 1 calibrates Noah snow params against NWM SWE where peak SWE ≥ 50 mm and the
baseline fit is poor (200 DDS its, Noah only). Noah then runs once and its outputs are saved. Stage 2
calibrates all 13 CFE params on the Rust kernel against NWM flow + ET (`kge_et`, ±10% ET band), best of
3 seeds × 500 DDS iterations. Calibrate WY2018–19, hold out WY2020–21.

## Threads

| ID | Thread | Status | Next step | Links |
|---|---|---|---|---|
| Q3.1 | Optimizer: DDS vs NSGA-II vs PA-DDS | done | DDS kept (D3.4); budget work continues under Q3.5 / D3.3 | X3.14, F3.14, F3.15, D3.4 |
| Q3.2 | Pipeline-structure variants 0–2 | done | v0–v2 scored (F3.18, F3.19): keep stage 1 and its gate | X3.15, F3.18, F3.19 |
| Q3.3 | Structure variants 3–4 (Noah vs flow with CFE coupled; joint search) | done | v4 dropped (worse, 5× the cost); v3's small gain is within seed noise and has no budget control: re-test only if G2 shows a snow-class search gap (F3.24) | X3.15, F3.24 |
| Q3.4 | Parameter set: all 13 CFE params, no Morris screening | decide | adopt as default (D3.2) | F3.4, F3.5, F3.6, D3.2 |
| Q3.5 | Search budget (500 × 3 vs 2000 × 3 vs 10,000) | decide | now the main method lever (D3.4): decide after VM timing with the kernel (D3.3) | F3.2, F3.6, F3.14, D3.3, D3.4 |
| Q3.6 | Pegged parameters / range widths | open | the objective switch doesn't change pegging (F3.22): it's ranges or search. Raised again 12-04 (Gus, James). Next: widen on B-dev under M4 where physically defensible (F3.25): max_gw_storage high, b high to ~19, Cgw low. Not defensible: satdk high (already 4× sand Ksat), maxsmc high (0.70 > any porosity; consider ~0.6), alpha_fc high. refkdt high has no physical anchor, so widening it is a skill question. X2.8 says search is only 7% of the gap (F2.12), so expect small gains | F3.8, F3.10, F3.22, F3.25, F2.12 |
| Q3.7 | Objective: low-flow term | open | sqrt/log blends within noise (F3.7); revisit only if the ceiling run shows a low-flow transfer gap | F3.7, F0.3 |
| Q3.8 | Calibration window | done | 2 recent years stay; no older forcing for this | F3.3 |
| Q3.9 | Stage 1 snow gate | done | keep stage 1 (F3.18) and the current fit gate (F3.19); confirms D3.1 | X3.15, F3.18, F3.19, D3.1 |
| Q3.10 | Objective flow term: nMAE instead of KGE (M3), plus a ±10% volume band (M4) | done | decided D3.6 (2026-12-05): adopt M4 for now, from X0.4 (F0.13: held-out nMAE 0.72 → 0.54, log NSE −1.29 → +0.23, KGE −0.01) | X3.16, X0.4, F3.20, F0.13, D0.7, D3.6 |
| Q3.11 | Search that escapes local minima (Gus 12-04: genetic algorithms, simulated annealing; Ayman Nassar: DDS flat-lines while other algorithms keep improving) | answered (D3.9) | X3.18 (F3.29): under M4 at 1,503 evaluations no optimizer (NSGA-II, simulated annealing, DDS restarts) beats DDS on held-out nMAE beyond seed noise. NSGA-II and SA do reach a higher calibration objective per seed (+0.03) and keep climbing (Ayman's observation reproduces), but best-of-3 seeds closes it and the extra fit doesn't transfer. Keep DDS. James's screenshots still welcome | F3.15, F3.23, X3.18, D3.4 |
| Q3.12 | "Ping-pong" calibration (Gus 12-04): calibrate base flow, then floods, then back; lock the base-flow parameters, then release all | done | answered by X3.17 (F3.27): no gain over M4 at the same budget in humid B-dev basins; not adopted. Open side questions: Klf collapses after a GW-only phase (group it with soil?); rerun the 8 form-m-off basins with real components only if this comes back | X3.17, Q0.10, F2.10, F3.21, F3.27 |
| Q3.13 | Physical checks on calibrated parameters (Gus: "Not yet") | done | decided D3.8 (2026-12-05): maxsmc is a storage knob, out of the texture rule (F3.26). Next: add the per-catchment flags (any_impossible, any_implausible, pegged, texture_nearest, soil_storage_mm) to provenance (D0.6); upper bound 0.70 → ~0.6 left open. A diagnostic, not a prior: priors cost skill (F3.7) | F3.7, F3.13, F3.25, F3.26, X3.19, D0.6, D3.8 |

## Findings

| ID | Finding | Label | Tags | Evidence | Status |
|---|---|---|---|---|---|
| F3.1 | Two-stage calibration brings CFE ET within 0–22% of NWM (flow-only 3–48% off) and removes perpetual snow, at −0.02 to −0.12 held-out flow KGE. A warm start plus the ±10% ET band (stage 2b) recovers much of that. | E | T1 · six basins | `results/two_stage/summary.md` | current |
| F3.2 | Iterations (cold start, 1 seed): 100 → 500 gives +0.03 median; 500 → 2000 gives +0.015, about the seed-to-seed spread. | E | T1 · six basins · run 1 | `results/iteration_study/summary.md` | current |
| F3.3 | Calibration window: 7 calibration years is worse (Susie −0.59 → −1.49). A third year, or dry-only / wet-only years, gives no consistent gain (−0.005 to +0.014 bKGE). | E | T1 · run 4; B-dev | `results/long_record/`; `docs/calibration_improvement_research.md` §A–B | current |
| F3.4 | Morris ranking is stable: satdk #1 in all six basins, top 3 satdk/maxsmc/refkdt in 4 of 6. | E | T1 · six basins | `results/screen_gage-10154200_r8/`, `results/basins/summary.md` | current |
| F3.5 | Screening costs skill. Where Morris kept all 13, the gain is from seeds (+0.03). Where it dropped params, recalibrating them gives 0.545 → 0.655. Re-screening at the optimum loses the gain (test 2). | E | T1 · sweep-44 | `results/screen_seeds_control/summary.md` | current |
| F3.6 | Search effort is the main gain: all 13 at 2000 × best of 3 gives +0.064 dev / +0.047 confirm basin-median bKGE (46–56% of catchments better vs 9–10% worse). Per call, 500 × 3 ≈ 2000 × 1. | E | T1 · B-dev, B-confirm | `docs/calibration_improvement_research.md` | current |
| F3.7 | Cheap objective, prior, range and window changes are within seed noise: sqrt blend +0.002 dev / −0.004 confirm, priors −0.013/−0.021, daily scoring −0.07, np-KGE −0.12. | E | T1 · B-dev | `docs/calibration_improvement_research.md` §C | current |
| F3.8 | Params within 1% of a bound cluster by basin (21 of 24 parameter-bounds), not along the river network. Arid basins peg water holding (maxsmc high + wltsmc low); humid basins peg Kn low and refkdt high. | E | T1 · M2 · sweep-44 | `scripts/brief/pegged.py` (PR #7) | current |
| F3.9 | Optimizer at 1,503 evaluations: NSGA-II pop 50 vs one DDS run, basin-median paired diff +0.002 [90% CI −0.002, +0.010] (seed 1) and +0.004 [+0.001, +0.013] (seed 2). NSGA-II pop 20 and PA-DDS: no gain. DDS seed-to-seed 0.000. | E | T1 · sweep-45 (1,685 cats) | branch `optimizers-rebased`, `scripts/optimizer_compare.py`; Mac `~/cal/optim/compare_1503.md` | current |
| F3.10 | DDS leaves 14% of calibrated values within 1% of a bound, vs 7% for NSGA-II (pop 50) and 8% for PA-DDS. Part of the "pegged parameters" result (F3.8) is likely a DDS artifact. | E | T1 · sweep-45 | same as F3.9 | current |
| F3.11 | Flow-vs-ET Pareto fronts: holding ET within ±10% costs a median 0.005 flow KGE, but ≥ 0.3 in about 10% of catchments. | E | T1 · sweep-45 | branch `optimizers-rebased` | current |
| F3.12 | All 13 params at 500 × 3 (M2) vs the sweep default (M1): non-arid held-out 0.61 → 0.65 (≥ 0.5: 21 → 23 of 30); snowmelt-arid −0.66 → −0.20; rain-fed arid unchanged or worse. | E | T1 · M1 vs M2 · sweep-44 | `brief_build/all13_500x3/` (outside the repo); `scripts/variant_sweep.py` | current |
| F3.13 | The data pin satdk in 38% of catchments, b 24%, maxsmc 22%, Cgw 21%; Kn and Klf barely matter. Non-identifiable params must still leave their defaults. | E | T1 · M2 · sweep-44 | `scripts/brief/fig_param_tests.py` (test 1) | current |
| F3.14 | Budget beats optimizer: 1,503 → 10,000 evaluations gives held-out basin diff +0.018 [+0.010, +0.030] with DDS and +0.022 [+0.014, +0.034] with NSGA-II pop 100. | E | T1 · sweep-45 | `results/optimizers/summary.md` (PR #11) | current |
| F3.15 | At 10,000 evaluations NSGA-II − DDS is +0.002 [+0.000, +0.003] (better in 67% of basins), calibration KGE identical (0.806). Per catchment they diverge both ways: NSGA-II ahead by > 0.05 calibration KGE on 11%, DDS on 9%. | E | T1 · sweep-45 | same as F3.14 | current |
| F3.16 | At 10,000 evaluations pegging is DDS 17% vs NSGA-II 13% (1,503: 14% vs 7%). Holding ET within ±10% still costs a median 0.003 flow KGE, ≥ 0.29 in ~10% of catchments. | E | T1 · sweep-45 | same as F3.14 | current |
| F3.17 | Structure variant 1 (no Noah calibration; 12 dev basins where stage 1 ran, 459 catchments): held-out basin diff vs current +0.000 (seeds 1–3) / −0.020 [−0.045, +0.001] (seeds 4–6), within current-design seed noise [−0.002, +0.016]. Pooled held-out falls 0.429 → 0.388 / 0.435; mixed snow/rain loses most (0.651 → 0.586 / 0.517). Stage 1 helps modestly, mainly in mixed basins. | E | T1 · B-dev (stage-1 basins) | Mac `~/cal/structure/compare_v1.md` | superseded by F3.18 |
| F3.18 | Stage 1 earns its place. Without Noah calibration (12 B-dev basins where stage 1 runs, 459 catchments) held-out KGE falls 0.43 → 0.39; basin diff +0.000 [−0.044, +0.000], 8% of basins better; catchments +0.05 / −0.05: 18% / 36% (seeds 4–6: −0.020 [−0.045, +0.001]). The loss is in high flows (top-10% NSE −0.41 → −0.62) and low-flow volume (error −2% → +19%), mostly mixed snow/rain (0.65 → 0.59) and snowmelt-arid. | E | T1 · M2 · B-dev (stage-1 basins) | `results/scorecard/structure_v1_v2/v1/` (PR #14) | current |
| F3.19 | Running stage 1 everywhere (peak SWE ≥ 10 mm, no fit gate; 24 B-dev basins, 875 catchments) adds nothing: held-out 0.45 = 0.45, basin diff +0.000 [+0.000, +0.002] (seeds 4–6: +0.002 [−0.000, +0.012]). Keep the current gate. | E | T1 · M2 · B-dev | `results/scorecard/structure_v1_v2/v2/` (PR #14) | current |
| F3.20 | nMAE objective (M3) vs KGE (M2), B-dev, kernel only: held-out nMAE 0.76 → 0.53, better in 24/24 basins (+0.14 [+0.09, +0.26]); KGE unchanged (0.45 → 0.45, −0.03 [−0.11, +0.10]); NSE 0.11 → 0.37, log NSE −1.56 → 0.25. Cost: damped variability (α 1.14 → 0.79), volume −13% (β 0.87), high flows −32%: absolute error pulls the fit toward the median flow. | E | T1 · M2 vs M3 · B-dev (875 cats) | `brief_build/x_mae_local/summary.md` (outside the repo) | current |
| F3.21 | nMAE + ±10% volume band (M4, vol_weight 1) keeps M3's gain and fixes most of its bias: held-out nMAE 0.54 (M2 0.76, M3 0.53), KGE 0.51 (M2 0.45), α 0.89, β 0.90, log NSE 0.19. Weight 3 costs nMAE (0.57) for no KGE gain. Humid recession rate CFE/NWM: M2 1.57 → M3 0.93 → M4 0.89 (16 basins with events); recession-day nMAE 0.35 → 0.24. Left: snowmelt humps still low (Mammoth, Pecos), summer storm spikes NWM lacks (Little Withlacoochee, both arms). | E | T1 · M2/M3/M4 · B-dev, kernel only | `brief_build/x_mae_local/`; figures `~/Desktop/hourly_nwm_vs_nextgen/m4_*` | current |
| F3.22 | Switching the objective doesn't change pegging. Within 1% of a bound (B-dev, best seed): M2 11.0%, M3 11.5%, M4 11.8%. Most pegged: refkdt (17 → 23%), Kn (22%), max_gw_storage (12 → 19% under nMAE). | E | T1 · M2/M3/M4 · B-dev, kernel only | check 2026-12-04 on `brief_build/x_mae_local/arms/*/best_params.csv` | current |
| F3.23 | DDS gets most of its gain early but hasn't stopped at 500 iterations. Median catchment × seed: 93–97% of the total gain by iteration 100, 99% by 250, last improvement near iteration 475. 39% (M2) / 45% (M3) / 47% (M4) still gain > 0.01 in objective after iteration 250. Under nMAE there's a bit more to gain from a larger budget. | E | T1 · M2/M3/M4 · B-dev (3,033 catchment-seeds) | same, `seed*/history.csv` | current |
| F3.24 | Coupling Noah's snow parameters to flow doesn't pay. 12 stage-1 B-dev basins, held-out basin-median KGE vs NWM: v0 (stage 1, then CFE) 0.573; v3 (plus a coupled Noah-vs-flow round, then CFE again) 0.579 / 0.593 (seeds 1 / 2; per basin +0.011 median, 4 better and 2 worse by > 0.02), within the ±0.02 seed noise (F0.5) and with ~50% more budget; v4 (joint Noah 4 + CFE 13, 1,503 iterations) 0.510 / 0.518 (−0.005 median per basin, 5 of 12 worse by > 0.02) at ~5× v3's time. The two arid basins move most (10172700 v4 seed 1 −0.41 → 0.23, seed 2 −0.38: search luck, not structure) | E | T1 · M2 · B-dev (stage-1 basins) · 2 seeds | benchmac `~/cal/structure/x315_queue.out`; `scripts/experiments/X3.15/structure_runner.py` (PR #17) | current |
| F3.25 | Physical checks on X1.7 sets (`scripts/param_checks.py`): 0 of 6132 sets impossible, but the ranges guarantee that. 70% of arm-c sets fit no Clapp-Hornberger texture class (a priori 1.7%), mostly because calibrated maxsmc falls below any soil's porosity (38% < 0.274; maxsmc drives 77% of texture flags). Calibration turns clay-like a priori soils sandy (satdk +2.1 decades, b 7.8 → 5.8) and moves water off the Schaake surface path (satdk, slope, refkdt up). The NGIAB default Cgw 0.005 empties the GW store within an hour in 53% of a priori sets; calibration cuts Cgw 2.5 decades (half-drain ~500 h). Form m: implausible share in flagged catchments 85% → 60%, unflagged unchanged. Kn ≈ 0 with Klf > 0.05 in 11% of sets (>100 h lateral residence), not flagged | E | T1 · M4 · X1.7 basins × 3 seeds | `results/q313_param_checks/summary.md` (student run q313-param-checks, spot-checked: maxsmc / b medians, selftest) | current |
| F3.26 | Q3.13 rerun with maxsmc out of the texture rule (D3.8), same X1.7 sets: arm-c sets fitting no texture class 64.5% → 28.4%, any implausible 71.2% → 44.3%; in flagged catchments arm c 43.1% vs form m 23.6% (first pass 84.7% / 59.7%). The texture flags left are all combinations (sand-like satdk with loam-to-clay b). Soil store maxsmc × 2 m: median 644 mm calibrated vs 859 mm a priori. Old rule kept as `--texture-maxsmc` and reproduces F3.25 exactly | E | T1 · M4 · X1.7 basins × 3 seeds | `results/q313_param_checks/summary.md` | current |
| F3.27 | Ping-pong (X3.17) vs M4 rerun (M4r), 11 humid B-dev basins, 362 QA-passing catchments, 501 evaluations per catchment and seed, held-out WY2020–21, basin-median paired diff [90% CI]: nMAE PP −0.002 [−0.005, +0.013], no-mask control −0.003, seed noise −0.001 [−0.003, +0.011] → within noise. Longest base-flow period PP −0.015, but the control gets −0.022: the gain is from the phased schedule, not the base-flow mask. Event KGE −0.015 [−0.050, −0.006]; storm volume bias stays −0.13 (F0.14 not recovered). Phase 1 doesn't slow GW recessions; Klf collapses 0.16 → ~0.02 after any GW-only phase. Caveat: 8 of 11 basins ran with form m off in all arms (components not on the laptop); like-for-like | E | T2 · M4 · B-dev humid, kernel only | `results/x317_pingpong/summary.md`; PP and M4r rescored with the kernel (2 basins, exact) and the headline diff recomputed from score files (−0.0022, −0.0027) | current |
| F3.28 | Stiffer volume band (X3.20), 11 humid B-dev basins, held-out, paired basin-median diff vs M4r: tolerance 0.05 changes nothing (nMAE +0.000, event volume +0.001; calibration volume −9.6% → −7.3%); weight 3 recovers 1–2% of storm volume (event +0.013, big storms 0.727 → 0.742) at nMAE +0.010 [+0.000, +0.029] and log NSE −0.016 [−0.031, −0.005]. Under nMAE, storm volume trades directly against error; the humid big-storm shortfall (~0.73 of NWM) can't be bought back with the band. Not adopted | E | T2 · M4 · B-dev humid, kernel only | `results/x320_vband/summary.md` | current |
| F3.29 | Optimizer bake-off under M4 (X3.18), 24 B-dev basins, `calibrate` path (form m off), 1,503 evaluations, best of 3 seeds, held-out paired basin-median nMAE diff vs DDS: NSGA-II +0.004 [−0.003, +0.013], SA −0.002 [−0.006, +0.002], DDS restarts −0.001 [−0.001, +0.000]; seed noise +0.001. Calibration objective per seed at 1,503: DDS 0.435, NSGA-II 0.466, SA 0.468, DDSR 0.448 (best of 3: 0.489–0.499). NSGA-II/SA peg less (15% vs 22%). Better calibration search doesn't transfer to held-out years | E | T2 · M4 · B-dev, kernel only | `results/x318_optimizers/summary.md` | current |

## Experiments

| ID | Experiment | Status | Date | Result |
|---|---|---|---|---|
| X3.1 | Morris screening, Provo (28 params, 8 trajectories) | done | 2026-11-23 | F3.4, F2.1 |
| X3.2 | Six-basin pool, single stage (held-out catchment KGE 0.34 → 0.78 median) | done | 2026-11-23 | `results/basins/summary.md` |
| X3.3 | Two-stage on six basins, then stage 2b (warm start, ET band) | done | 2026-11-24 | F3.1 |
| X3.4 | Run 1: iteration study, 6 basins × 5 budgets × 3 seeds | done | 2026-11-26 | F3.2 |
| X3.5 | Run 2: arid objectives at Susie Ck (5 variants × 3 seeds) | done | 2026-11-26 | F2.9 |
| X3.6 | Run 4: 10-year record | done | 2026-11-27 | F3.3 |
| X3.7 | 44-basin sweep, ngencal defaults (M1) | done | 2026-11-30 | F2.8 |
| X3.8 | All-13 500 × 3 rerun of the sweep (M2) | done | 2026-11-30 | F3.12 |
| X3.9 | Parameter tests 1–2: identifiability, re-screen at the optimum | done | 2026-11-30 | F3.13, F3.5 |
| X3.10 | Improvement research: dev/confirm kernel variants, search matrix, year configs | done | 2026-11-30 | F3.6, F3.7, F3.3 (PR #8) |
| X3.11 | Control run: screened sets with 3 seeds (seeds vs params) | done | 2026-12-01 | F3.5 |
| X3.12 | Pegged parameters by basin and class | done | 2026-12-01 | F3.8 |
| X3.13 | Stage 1 (snow) speed: Noah-only, f64 output | done | 2026-11-30 | F5.7 |
| X3.14 | Optimizer bake-off: DDS vs NSGA-II (pop 20/50/100) vs PA-DDS at 1,503 and 10,000 evaluations, 45 basins | done | 2026-12-02 | F3.9, F3.10, F3.11, F3.14, F3.15, F3.16; `results/optimizers/summary.md` (PR #11) |
| X3.15 | Pipeline-structure variants 0–4 on B-dev (plan below) | done | 2026-12-03 | v0–v2: F3.18, F3.19; v3–v4: F3.24 (benchmac `~/cal/structure/x315_queue.out`, finished 12-03 01:56; the budget control was not run). v3 (Noah 4 snow params vs flow + ET, CFE fixed, 300 its, then CFE 3 × 500) and v4 (joint Noah 4 + CFE 13, 1,503 its) running; v0 rescored on the same code. Budgets: v0 = stage 1 201 + CFE 3 × 501; v3 = v0 + 301 coupled + CFE 3 × 501; v4 = 1,503 joint. Budget control for v3: v0 + a second CFE round (seeds 4–6, best of 6) |
| X3.16 | M2 vs M3 (nMAE flow term) on B-dev, same commit 4e8d8bc (PR #17). Kernel-only on the laptop (sweep bundles) done; full-model VM rerun replaced by X0.4 (T2·M4 vs T2·M2 on B-dev + B-confirm) | superseded | 2026-12-04 | F3.20; VM `/data/runs/x_mae/`; 100-iteration smoke test on 16 catchments: held-out nMAE 0.80 → 0.59, KGE 0.45 → 0.44 |
| X3.17 | Ping-pong: (1) M4 objective on base-flow-dominant hours with groundwater params free (Cgw, expon, max_gw_storage, Klf), rest fixed; (2) event hours with surface params free (satdk, refkdt, b, maxsmc, Kn…), GW locked; (3) all 13 jointly from there. Same total budget as M4. Decision rule: adopt if held-out nMAE improves beyond the seed noise and recession-day nMAE doesn't get worse | done | 2026-12-05 (student run x317-pingpong, verified): not adopted, F3.27. Kernel: `cfe-calib cluster` hour_mask / mask_select / init_from locking (`scripts/experiments/X3.17/`) | B-dev humid basins (11), kernel only, laptop |
| X3.18 | Optimizer bake-off under M4: DDS vs NSGA-II vs simulated annealing vs DDS with restarts, 1,503 evaluations, B-dev. Decision rule: replace DDS only if better than +0.01 held-out nMAE basin diff with a CI above 0 | done | 2026-12-05 done, F3.29: no optimizer beats DDS held-out (NSGA2 +0.004, SA −0.002, DDSR −0.001 nMAE; seed noise +0.001); keep DDS (D3.9). 19 basins laptop (student), 5 benchmac (main session), one machine per basin | kernel only; D3.7, Q3.11, F3.29 |
| X3.20 | Stiffer volume band under M4, from F2.13 (nMAE pulls storm volume to the soft −10% edge): M4r vs tolerance 0.05 (V05) vs weight 3 (V3), 11 humid B-dev basins, 3 seeds, kernel only. Adopt if storm volume improves and held-out nMAE is within seed noise | done | 2026-12-05, F3.28: not adopted | F2.13, D3.6, F3.28 |
| X3.19 | Physical parameter checks on the X1.7 runs (147 run folders, arms c and m): impossible / implausible / pegged flags vs each catchment's .ini a priori values | done | 2026-12-05 | F3.25; `results/q313_param_checks/` |

## Decisions

| ID | Decision | Status | Who | Date |
|---|---|---|---|---|
| D3.1 | Two-stage design (Noah snow vs SWE where gated; CFE vs flow + ET with `kge_et`, ±10% band) | made | Will | 2026-11-24 |
| D3.2 | All 13 CFE params, no Morris screening (screening stays a diagnostic) | pending | Will (working choice [H]) | |
| D3.3 | Search budget (iterations × seeds); 500 is not settled as the default | pending | Will, after VM timing | |
| D3.4 | Optimizer: keep DDS; put the effort into search budget instead (NSGA-II gains +0.002, F3.15; budget +0.02, F3.14) | made | Will | 2026-12-02 |
| D3.5 | Keep hourly KGE + ET band; no priors, no objective blends | pending | Will (research recommends). 12-04: the KGE half is likely superseded by Q3.10 (nMAE + volume band, M4); the "no priors, no blends" half stands | |
| D3.6 | Objective: adopt M4 (nMAE flow term + ±10% volume band, ET band) as the working method; revisit if the base-flow scorecard (X0.7) or B-confirm disagrees | made | Will | 2026-12-05 |
| D3.7 | G2 signed off: G3 aims at model structure and arid transfer first; the optimizer bake-off (X3.18) stays on the list at lower priority | made | Will | 2026-12-05 |
| D3.8 | maxsmc is judged as a storage knob, not porosity: CFE's soil depth is fixed, so maxsmc sets the soil store's size; the evidence is the model's behavior (F3.25: calibration lowers it below any soil's porosity). Texture check uses b, satpsi, satdk; maxsmc × depth reported as soil_storage_mm | made | Will | 2026-12-05 |
| D3.9 | Optimizer (Q3.11, X3.18, Will 2026-12-05): DDS stays. Simulated annealing (`optimizer = "sa"`) is the noted alternative if bound-pegging becomes a plausibility problem (Q3.13): same held-out skill, 15% vs 22% of parameters within 1% of a bound | decided | Will | F3.29, Q3.13 |

## Detail

### Parameters

- Stage 1 (Noah snow, only where gated in): MFSNO, SCAMAX, RSURF_SNOW, HVT with `above_table = "HVB"`.
  SCAMAX has the largest effect on correlation (snowmelt timing).
- Stage 2 (CFE, 13): satdk, maxsmc, b, wltsmc, refkdt (core); Cgw, expon, max_gw_storage (groundwater /
  recession); slope, satpsi, Kn, Klf, alpha_fc (shape). SCAMAX and HVT are not in stage 2, because flow
  calibration used HVT as a PET knob.
- Left at defaults: Noah params inert in PET mode (F2.1); CWP, BEXP, SMCMAX (near-zero effect on flow).
- Candidate: a PET multiplier (`input_scale:` in the bmi-driver fork; in the kernel). Raised flow, not ET,
  at Greenbrier (X2.2); dropped for now (F3.7).

### Objectives and split sample

| Stage / case | Objective | Status |
|---|---|---|
| Stage 1 snow | SWE KGE at NWM 3-hourly times | [E] VT 0.71 → 0.90 |
| Stage 2 | `kge_et` = 1 − sqrt((1 − KGE)² + (w·e)²), e = max(0, \|ET_cfe/ET_nwm − 1\| − 0.1) | [E] working default |
| Screening ranking | bounded KGE = KGE / (2 − KGE) | [E] |
| Low flows / arid | blends, Split KGE, KGE', np-KGE, daily | [E] within noise or worse (F3.7) |

Split sample: WY2017 spin-up, calibrate WY2018–19, held-out WY2020–21. Longer records and other windows
don't help (F3.3).

### Pipeline flowchart (design as of 2026-11-24, from the strategy doc §1)

```mermaid
flowchart TD
    A[Catchment: VPU subset, crosswalk, AORC forcing, NWM targets] --> QA{Target QA}
    QA -->|fails| FB[Fallback: regionalize params from donors]
    QA -->|pass| CL[Classify regime]
    CL --> SN{Real snow AND poor baseline SWE fit?}
    SN -->|yes| S1[Stage 1: Noah snow vs NWM SWE]
    SN -->|no| KEEP[Noah table values]
    S1 --> SAVE[Run Noah once, save QINSUR + PET]
    KEEP --> SAVE
    SAVE --> S2[Stage 2: CFE vs NWM flow + ET, Rust kernel]
    S2 --> ACC{Acceptance checks}
    ACC -->|pass| OK[Accept]
    ACC -->|fail| FB
```

The three-level flowchart page (private artifact https://claude.ai/artifact/MpPhLcqEXzz3vLLp21V26G) is the
current picture; update it when the design changes.

### Pipeline-structure tests (plan, 2026-12-02; carried verbatim from the strategy doc §7)

Status-log row (2026-12-02): **Pipeline-structure tests planned** (Will + advisor) [P: §7]: vary how each stage is calibrated (no Noah calibration, stage 1 without the fit-quality gate, a second Noah/CFE round, joint Noah + CFE, routed evaluation) on the 24 dev basins. Optimizer bake-off running first (branch `optimizers`: DDS vs NSGA-II / PA-DDS at 1,503 and 10,000 evaluations, 45 sweep basins); early 1,503-evaluation result: NSGA-II held-out median +0.003 over one DDS run, within noise so far.


Question: is calibrating Noah once (snow only, vs SWE) and then CFE (vs flow + ET) the best order and split, or does another route through the stages do better? Each variant changes one stage and keeps the rest of the current design.

| # | Variant | Tests | Real Noah runs |
|---|---|---|---|
| 0 | Current: stage 1 Noah vs NWM SWE where peak SWE ≥ 50 mm, saved Noah outputs, CFE kernel 3 × 500 DDS vs flow + ET | reference | one pass |
| 1 | No Noah calibration anywhere (default Noah, then CFE as in 0) | does stage 1 earn its place? | one pass |
| 2 | Stage 1 on every catchment with NWM snow (peak SWE ≥ 10 mm), no fit-quality gate | is the gated stage 1 too narrow? | stage 1 on more catchments |
| 3 | Variant 0, then Noah vs flow with CFE fixed, then CFE again | does a second round help? | one Noah + CFE calibration |
| 4 | Noah + CFE in one search vs flow + ET | does splitting the stages cost skill? | every evaluation |
| 5 | Optimizer per stage (DDS, NSGA-II, PA-DDS) | search method | none (kernel) |

Predictions, written before the runs [H]:
- Outside snow and mixed basins the variants differ little: in NGIAB's PET mode most Noah parameters are inert (screening, §3), so Noah mostly sets snowmelt timing.
- Variant 4 gives about the same held-out flow but worse ET or SWE: the flow-only joint runs of 2026-11-23/24 bought flow through Noah ET and grew glaciers (§3 Stage 1; `results/two_stage/summary.md`).
- An ET target for Noah alone is ill-posed: in PET mode Noah removes only canopy evaporation and sublimation, and CFE produces the rest of the ET, so ET enters through variants 3 and 4.
- Routing can't change the per-catchment score (the target is unrouted catchment inflow), so it is an evaluation metric, not a calibration variant, for now.

Protocol:
- The 24 dev basins of the sweep split; only the winner is confirmed on the 20 confirm basins.
- 2 seeds per variant; differences smaller than the seed-to-seed spread count as no difference.
- One scorecard per variant: held-out (WY2020–21) flow KGE vs NWM per QA-passing catchment, ET ratio, SWE KGE vs NWM (snow catchments), routed outlet KGE vs NWM streamflow (once `evaluate --route` exists), and compute per 1,000 catchments (it has to scale to CONUS).
- Variants 1 and 2 only change basins where stage 1 ran or would run (12 of the 24 dev basins ran it in the sweep); elsewhere they equal variant 0.
- Order: 5 (running), then 1 and 2 (mostly configuration), then 3 and 4 (need a runner for Noah calibrated against flow with CFE coupled). Routed evaluation is added to all variants once built.
- Later, separate question: calibrating against routed flow at outlets (fewer targets; the gauge-style design the NWM target was meant to avoid).

