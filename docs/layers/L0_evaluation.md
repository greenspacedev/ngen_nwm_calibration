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
| Q0.8 | Lab review, Friday 2026-12-05 | running | Will presents from the paper; Thursday: a detailed reading copy of the paper; six questions in the hub | D0.4 |
| Q0.9 | Error metric vs KGE (professor, 12-04 review): measure plain distance from NWM | done | nMAE is the headline, KGE second (D0.7); scorecard, evaluate and report lead with nMAE (branch `mae-objective`); the objective itself is Q3.10 | X0.6, F0.8, F0.9, F0.10, D0.7 |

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

## Experiments

| ID | Experiment | Status | Date | Result |
|---|---|---|---|---|
| X0.1 | Run 6: basin-scale acceptance at Susie Ck (routed, scored at the gauge) | done | 2026-11-28 | F0.1 |
| X0.2 | Hourly USGS comparison, 44 basins | done | 2026-11-30 | F0.4 |
| X0.3 | NSE by flow regime (advisor) | done | 2026-12-01 | F0.3 |
| X0.5 | Scorecard v0 on the sweep: uncalibrated vs M1 vs M2, B-dev + B-confirm | done | 2026-12-02 | F0.7 |
| X0.6 | Metric options on existing hourly basin series: KGE, NSE, RMSE, MAE, normalized, E1, sqrt, regime split, lag | done | 2026-12-04 | F0.8, F0.9, F0.10 |
| X0.4 | Re-baseline: M2 on B-dev, B-confirm, VPU 06, VPU 09 with T2 → the reference scorecard | planned | | gate G1, needs T2 |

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
