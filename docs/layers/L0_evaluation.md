---
layer: 0
name: Evaluation and reporting
question: How is every result scored and reported, the same way every time?
done_when: One scorecard script that every run reports through; every number in a brief or paper cites a finding ID.
---

# Layer 0: Evaluation and reporting (cross-cutting)

The scorecard and statistics protocol are in [`methodology.md`](../methodology.md) §5. This layer covers the
tools and reports that use them.

## Threads

| ID | Thread | Status | Next step | Links |
|---|---|---|---|---|
| Q0.1 | Scorecard script (one table for every run) | built | merged (PR #14): `scripts/scorecard.py` + kernel diagnostics; first table F0.7; SWE, gaps, routed, USGS still to add | D0.2, F0.7 |
| Q0.2 | Routed evaluation vs NWM streamflow (`evaluate --route`) | open | t-route on the VM; also decides routing scope (D0.5) | F0.1, D0.5 |
| Q0.3 | Low-flow metrics in the scorecard | done | log NSE and low-flow volume error are in the scorecard (PR #14) | F0.3, F0.7 |
| Q0.4 | NOAA brief v2 (target QC sentences in brackets) | running | Will writes the text; `scripts/brief/brief.typ` | F0.2, F1.8 |
| Q0.5 | USGS as secondary validation only | done | reviewer framing adopted | D0.1 |
| Q0.6 | White paper | open | Will writes; findings cite IDs | |
| Q0.7 | Fixed benchmark sets (B-dev, B-confirm, B-region, B-gap, locked VPU) | decide | B-dev, B-confirm, B-region are in `ngencal/benchmarks/sets.toml` (PR #13); still to choose: the locked VPU and B-gap basins (D0.3) | D0.3 |
| Q0.8 | Lab review ("Statistics for calibration", Gus Williams, Fri 2026-12-04) | done | held 12-04 with James, Gus, Iman Maghami, Aubrey; transcript in Will's bundle `CalibrationAndEvaluation.zip`. It covered metric, optimizer, base flow, snow. The six target/scope questions (D1.3, D1.6, D0.5, D0.6, D2.2, D4.3) were NOT discussed: take them to James | D0.4, Q0.10–Q0.13 |
| Q0.9 | Error metric vs KGE (professor, 12-04 review): measure plain distance from NWM | done | nMAE is the headline, KGE second (D0.7); scorecard, evaluate and report lead with nMAE (PR #17). Gus's median-normalized columns added as diagnostics: `nmae_med`, `nrmse_med` in `cfe-calib score` and the scorecard, NaN where the median target is under 1% of its mean (F0.12) | X0.6, F0.8, F0.9, F0.10, F0.12, D0.7 |
| Q0.10 | Baseflow-period scoring (Gus): score the largest base-flow period, not only the largest peak; split error by base-flow-dominant vs event hours | running | Gus's group offers 0/1 base-flow-dominant flags for all NWM reaches and gauges: Will to request them for the 44 sweep basins; fallback a digital filter (Eckhardt) on the NWM target | X0.7, F2.10, Q3.12 |
| Q0.11 | Timing / shape metrics: spectral angle (timing without magnitude), Fourier peakiness | open | diagnostic only, low priority: best-lag test already finds no time shift (F0.10) | F0.10 |
| Q0.12 | Shared statistics with the routing-only work (Aubrey) and Jared Johnson's TEEHR fit statistics for CFE-NOM | decide | send Jared and Aubrey the D0.7 metric definitions and `scripts/scorecard.py`, so both projects report the same error metrics (Gus: routing-only should also use an error, not a skill score) | D0.7, D0.8 |
| Q0.13 | "KGE 0.9 vs 0.3 with near-zero visible offsets" and "no NWM line after April 2020" (meeting plots) | running | B-dev targets have no gaps (F0.11), so the missing orange line is most likely the blue line drawn over it; still check the B-confirm basins in the figure, and plot base-flow-dominant periods where KGE collapses | F0.11, F0.8 |
| Q0.14 | nMAE can be gamed by smoothing: Xinanjiang (F2.15) and, to a lesser degree, M4 vs M2 (event-hour flashiness 0.68 vs 0.82, F2.13) lower nMAE partly by damping NWM's short storm spikes. Add a hydrograph-shape guard to the scorecard (event-hour flashiness ratio, peak-hour error or nRMSE) and require it not to degrade when adopting a method or structure? | decided D0.9 | X0.8 (F0.16): a flashiness band in the objective raises flashiness but costs +0.02 nMAE with no storm-volume gain, so the smoothing is CFE's best compromise, not gaming. Proposal: report flashiness and big-storm volume in every card as guards, not objective terms | D0.7, F2.13, F2.15 |

## Findings

| ID | Finding | Label | Tags | Evidence | Status |
|---|---|---|---|---|---|
| F0.1 | Routed at Susie Ck, per-catchment calibrations beat NWM at the gauge only in the drought years and lose to NWM and climatology in WY2018–19. Only a lumped one-set-per-basin run beats NWM in its calibration years. | E | T1 · Susie · run 6 | `results/basin_acceptance/summary.md` | current |
| F0.2 | Held-out USGS daily KGE over 44 basins: uncalibrated −0.05, calibrated 0.43, NWM 0.57. Calibration beats NWM in 12 and is within 0.05 in 20; arid and plains basins pull the median down. | E | T1 · default method, 1 seed · sweep-44 | target_qc_findings §6 (k2test-nwm runs) | current |
| F0.3 | NSE vs NWM by flow regime: high flows fit (top-10% NSE 0.68–0.77 held-out daily, humid classes); low flows don't (log NSE 0.19 in rain basins, +15% volume). | E | T1 · M2 · sweep-44 | `scripts/brief/nse_regimes.py` (PR #7) | current |
| F0.4 | Hourly vs USGS, non-arid median: NWM 0.43, calibrated 0.50 (daily 0.67 / 0.68). The hourly gap is mostly routing lag (unrouted sums). | E | T1 · M2 · sweep-44 | `scripts/brief/usgs_hourly.py` | current |
| F0.5 | Seed noise floor: seed alone moves a basin median by up to ±0.02 and ~20% of catchments by > 0.05 bKGE each way. | E | T1 · M1 · B-dev | `docs/calibration_improvement_research.md` | current |
| F0.6 | Quoting numbers from unfinished basin sets misleads: a 23-basin read gave calibrated 0.60 vs NWM 0.63 against USGS; all 44 basins give 0.43 vs 0.57. | E | | recap 2026-12-02 overnight | current |
| F0.7 | Reference scorecard (1,668 QA-passing catchments, 44 basins, held-out hourly KGE vs NWM): uncalibrated −1.49, M1 0.38, M2 0.52; M2 − M1 basin diff +0.018 [+0.013, +0.036], better in 89% of basins. M2: r 0.70, α 1.06, β 0.97, top-10% NSE 0.13, log NSE −1.17, low-flow volume +49%. B-dev is harder than B-confirm (M2 0.45 vs 0.62), so compare arms within a set. | E | T1 · M1/M2 · B-dev+B-confirm | `results/scorecard/sweep44_m1_m2/` (PR #14) | current |
| F0.8 | KGE and absolute error rank basins differently (Spearman 0.77; KGE vs NSE 0.94). Sipsey Fk: KGE 0.92 (#1 of 44) but hourly MAE 45% of mean flow (#21). Diamond R: KGE 0.44 (#31) but MAE 23% (#5); NWM barely varies there (CV 0.33), so α 1.52 sinks KGE and NSE. | E | T1 · M2 · sweep-44, basin sums | `brief_build/metric_options/summary.md` (outside the repo) | current |
| F0.9 | Normalized RMSE mostly tracks flashiness (Spearman with NWM CV 0.71 humid), and in flashy arid basins the top 1% of hours carry 70–96% of squared error. MAE ÷ mean flow (nMAE) is steadier (0.36) and reads directly as "typically off by X% of mean flow". M2 beats M1 under every metric (37–43 of 44 basins). | E | T1 · M1/M2 · sweep-44 | same | current |
| F0.10 | Recessions carry the most error: humid median nMAE 0.42 splits rising 0.13 / recession 0.17 / low 0.08 (arid 0.37 / 0.51 / 0.17). The error is not a time shift: best lag within ±48 h is 0 in most basins and removes almost nothing. | E | T1 · M2 · sweep-44 | same | current |
| F0.11 | Held-out NWM targets on B-dev are complete: 24 basins × 17,544 hours (WY2020–21), no missing and no zero hours. The "no NWM line after April 2020" seen in the meeting figure is not a target gap in B-dev. | E | T1 · B-dev | `brief_build/x_mae_local/series/*.M2.csv`; check 2026-12-04 | current |
| F0.12 | Median-normalized error is nMAE × (mean / median of the target), so it measures the target's skew as much as the fit. Uncalibrated, held-out: Sipsey (humid) nMAE 0.62 → nMAE/med 1.94, Susie Ck (arid) 6.21 → 16.6; larger in 97 of 98 catchments. Skew follows flashiness, not aridity: the arid Susie Ck target is less skewed (mean/median 2.2) than humid Sipsey (3.2); over 9 laptop basins (373 catchments) Spearman(flashiness, skew) 0.55. No catchment has a zero median (the bucket term keeps NWM positive); 1 falls under the 1% floor and 25 sit at 1–5%, where nMAE/med is 20–100× nMAE. Within a basin it reorders catchments (Spearman vs nMAE 0.51 / 0.63). Diagnostic only; nMAE stays the headline (D0.7) | E | T1 · uncalibrated · 2 basins (+ 9-basin skew survey) | `results/q09_median_norm/summary.md` (student run q09-median-norm, verified: tests, mean/median identity to 2e-15) | current |
| F0.13 | T2 re-baseline, 44 basins (1651 QA-passing catchments, 254 QA-excluded), held-out WY2020–21 median vs NWM: T2·M4 nMAE 0.54 / KGE 0.49 / log NSE 0.23; T2·M2 0.72 / 0.50 / −1.29; T2+k2·M4 0.54 / 0.48 / 0.24; uncalibrated T2 1.37 / −1.42. T1·M2 KGE 0.52 (no nMAE column then). M4 cuts nMAE by a quarter and fixes low flows (log NSE −1.3 → +0.2) for −0.01 to −0.03 KGE; the k2 shadow target changes nothing. Arid classes stay near nMAE 0.9–1.0 (held-out KGE ≈ 0) | E | T2 · M2/M4 · B-dev + B-confirm | `results/x04_t2_rebaseline/summary.md` (benchmac `~/cal/t2run/report/`) | current |
| F0.14 | Base-flow vs event scoring, T2, 44 basins (1,651 QA-passing catchments), held-out WY2020–21, Eckhardt mask (56% of hours base-flow dominant). M2 → M4 median: nMAE on base-flow hours 0.41 → 0.25, on event hours 1.10 → 0.96 (whole-window mean as denominator); over each basin's longest base-flow period 0.98 → 0.52 (M4 better in 37 of 44; M2 delivers ~60% of recession volume). M4's gain is ~50% base-flow / 50% event hours (27–68% across mask variants), but −39% vs −13% of each subset's M2 error. Event hours: KGE 0.49 → 0.45, storm volume bias −0.02 → −0.11. Humid (rain + mixed) recession error exceeds snow under M2 (0.99 vs 0.57) and the gap mostly closes under M4 (0.44 vs 0.36, CI spans 0) | E | T2 · M2/M4 · B-dev + B-confirm | `results/x07_baseflow/summary.md`; masked nMAE recomputed independently from series + mask (3 basins × 2 arms, ≤ 1e-16) | current |
| F0.15 | X0.7 with NWM's exact split instead of the Eckhardt filter: an hour is base-flow dominant when NWM qBucket is ≥ 90% of the T2 target (qSfcLatRunoff + qBucket, exact; median difference 0). By that definition, 97% of held-out hours are base-flow dominant (rain 83%, snow 95%, arid 98–100%): NWM's surface runoff comes in short bursts. M4's nMAE gain over M2 is 85% on those hours (Eckhardt: 50%; 80% threshold: 86%). The card's original prediction holds under NWM's own definition. The few NWM surface-runoff hours have a very high per-hour error (nMAE·win 2.1 under M4, 2.2 under M2) that the objective barely moves (paired −0.12) | E | T2 · M2/M4 · B-dev + B-confirm | `results/x07_baseflow/nwm_split/` | current |
| F0.16 | Flashiness band in M4's objective (X0.8), 24 B-dev basins, held-out, paired diff vs M4r: weight 1: nMAE +0.020, KGE −0.012, event-hour nMAE +0.019, flashiness 0.66 → 0.85, big-storm volume +0.000; weight 3: nMAE +0.021, flashiness 0.90, arid rain-fed collapses (nMAE +0.37). CFE can add variability but not on NWM's spikes, so the muted hydrograph is the best compromise under T2 forcing. With F2.15, F2.16, F3.28: four storm-shape levers tried, none recovers NWM's spikes without losing nMAE | E | T2 · M4 · B-dev, kernel only, benchmac | `results/x08_flash/summary.md` | current |

## Experiments

| ID | Experiment | Status | Date | Result |
|---|---|---|---|---|
| X0.1 | Run 6: basin-scale acceptance at Susie Ck (routed, scored at the gauge) | done | 2026-11-28 | F0.1 |
| X0.2 | Hourly USGS comparison, 44 basins | done | 2026-11-30 | F0.4 |
| X0.3 | NSE by flow regime (advisor) | done | 2026-12-01 | F0.3 |
| X0.5 | Scorecard v0 on the sweep: uncalibrated vs M1 vs M2, B-dev + B-confirm | done | 2026-12-02 | F0.7 |
| X0.6 | Metric options on existing hourly basin series: KGE, NSE, RMSE, MAE, normalized, E1, sqrt, regime split, lag | done | 2026-12-04 | F0.8, F0.9, F0.10 |
| X0.7 | Baseflow-period scorecard: nMAE / KGE on base-flow-dominant vs event hours, largest base-flow period per basin, M2 vs M4 | done | 2026-12-05, F0.14 (student run x07-baseflow-scorecard, verified). Mask: Eckhardt filter on the NWM target (BFImax 0.8, ratio ≥ 0.9, recession constant per catchment), file format baseflow-mask-1 (`scripts/baseflow_flags.py`; Gus's flags import into it). Exact NWM split done from the cached CHRTOUT (F0.15) | Q0.10, X3.17, F0.14 |
| X0.4 | Re-baseline on T2 (`ngencal --t2`, PR #17): B-dev + B-confirm on benchmac, arms T2·M4, T2·M2, T2+k2·M4 (X1.9 shadow), scorecard vs T1·M2 (12-02); `scripts/mac/t2_rebaseline.sh`. First basins found a kernel bug: a zero-target member froze its whole cluster's search (fixed in ec42c40; only 09447800 hit it, rerun in the retry pass; no frozen cluster objectives in any arm afterwards). VPU 06 / 09 still wait for the VM | done | 2026-12-05 | F0.13; `results/x04_t2_rebaseline/summary.md` |
| X0.8 | Shape guard in the objective (Q0.14): M4 + a flashiness band (`flash_weight`, `flash_tolerance` 0.2 on std(Δsim)/std(ΔNWM), total-flow term; kernel option, off = bit-identical) at weights 1 (F1) and 3 (F3) vs M4r (X2.10's runs), 24 B-dev basins, real form m, seeds 1–3, kernel only. Adopt the band if held-out flashiness moves toward 1 and big-storm volume rises while nMAE is within +0.01 of M4r | done | 2026-12-05 done, F0.16: flashiness rises (0.66 → 0.85/0.90) but nMAE worsens +0.02 and big storms don't move; not adopted (D0.9). benchmac; band-off kernel byte-identical | Q0.14, F0.16, F2.13, F2.15, F2.16 |

## Decisions

| ID | Decision | Status | Who | Date |
|---|---|---|---|---|
| D0.1 | The target is NWM ("as good as NWM"); USGS is secondary validation only, never the motivation | made | reviewer via advisor; Will | 2026-12-01 |
| D0.2 | Primary metric: held-out hourly KGE vs the NWM target, median over QA-passing catchments, mean-flow benchmark (KGE −0.41) shown, not a 0.5 bar | made | Will | 2026-11-30 |
| D0.3 | Benchmark sets, including a locked VPU and the B-gap basins | pending | Will | |
| D0.4 | Adopt the methodology (layers, versions, cards, docs) | made | Will | 2026-12-02 |
| D0.5 | Routing in scope (channel params, outlet parity) or catchment inflow only (old open question 2) | pending | advisor (Friday Q5) | |
| D0.6 | Deliverable: parameters + provenance + confidence per catchment (Friday Q6) | pending | advisor | |
| D0.7 | Primary metric: held-out hourly nMAE vs the NWM target (mean abs error / mean NWM flow), KGE kept as the second column; nRMSE kept as a flashiness / peak-error flag (F0.9). Replaces D0.2's headline. | made | Will (after the professor's 12-04 review) | 2026-12-04 |
| D0.8 | Share the metric definitions and scorecard with Jared Johnson (TEEHR) and Aubrey (routing-only) | pending | Will + James | |
| D0.9 | Shape guard (Q0.14, Will 2026-12-05): every card reports event-hour flashiness (std of hourly changes, sim / NWM, X0.7 event mask) and big-storm volume ratio next to nMAE; decision rules add 'flashiness ratio must not drop by more than 0.1 vs the reference'. Not an objective term (X0.8, F0.16) | decided | Will | F0.16, F2.15 |
