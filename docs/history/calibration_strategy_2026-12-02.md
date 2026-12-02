> **Archived 2026-12-02.** Frozen copy of `docs/calibration_strategy.md` as it stood across branches (main, advisor-followups, target-qc, vpu-cli, improve-research), with every branch's status-log rows merged by date. Live content now lives in `docs/methodology.md` and `docs/layers/`. Don't edit this file.

# Calibration strategy: working draft

Living document, updated as we prepare for the production calibration. It covers how we decide **what** to calibrate, **where**, and **how**, from the six test basins up to CONUS.

Labels used below:
- **[E]** evidence-backed. The source is in brackets; paths are relative to the repo root.
- **[P]** proposed and untested.
- **[H]** current working hypothesis: adopted for now, with partial evidence.

Goal: one parameter set per NextGen catchment (~800k) so that Noah-OWP-Modular + CFE (routed by t-route) reproduce NWM Retrospective v3.0. The target per catchment is the sum of NWM `qSfcLatRunoff + qBucket` over its NWM reaches.

## Status log

| Date | Change |
|---|---|
| 2026-12-02 | **Pipeline-structure tests planned** (Will + advisor) [P: §7]: vary how each stage is calibrated (no Noah calibration, stage 1 without the fit-quality gate, a second Noah/CFE round, joint Noah + CFE, routed evaluation) on the 24 dev basins. Optimizer bake-off running first (branch `optimizers`: DDS vs NSGA-II / PA-DDS at 1,503 and 10,000 evaluations, 45 sweep basins); early 1,503-evaluation result: NSGA-II held-out median +0.003 over one DDS run, within noise so far. |
| 2026-12-02 | **NWM map-area loss (k²) and parameter artefacts** [E: `docs/target_qc_findings.md` §6, §9]: WRF-Hydro counts each Lambert grid cell as its nominal area, so NWM bucket/channel inflow is k² (CONUS 0.952) of its land runoff; over 45 basins the bucket/grid ratio ÷ k² centres on 1.00 (33 within 2%), and it explains most of the per-basin budget gap of 2026-11-25. Paired calibrations (`--targets k2`, 45 basins): outlet volume vs USGS 0.921 → 0.956, fit unchanged, Greenbrier ET tension unchanged. Held-out USGS daily KGE over the 44 scorable basins: calibrated 0.43 vs NWM 0.57 (beats NWM in 12). Catchments whose surface target is starved (< 0.1× basin median) calibrate with soil params at bounds (26% vs 16%: maxsmc/satdk max, wltsmc min), so their parameters are target artefacts. [P] flag them out of parameter transfer; k² adoption is Will/advisor's call. |
| 2026-12-02 | **Target QC: how NWM targets are re-cast onto NextGen** (advisor, 2026-12-01) [E: `docs/target_qc_findings.md`, branch `target-qc`]: the ID crosswalk holds for area (within 0.5% of NHDPlus for 90% of CONUS catchments), topology (95% drain where NextGen says, counting confluences moved by one flowpath) and the bucket part (qBucket vs the land model's UGDRNOFF over each catchment, median 0.93 at Greenbrier and VPU 09). Real problems: orphan NWM reaches in no catchment (4.7% CONUS, 22% of VPU 09 inflow) with 108 giant cross-border divides (6.4% of area), and surface runoff piling onto larger channels (VPU 09: 2 mm/yr on 1st-order reaches vs 51 on 4th). VPU 09's 0.30 is mostly low-yield hydrology, not the crosswalk. Map tool in `map/` (private artifact). [P] absorb orphans into the containing divide, giant-divide class, cluster or area-redistributed surface part; awaiting Will. |
| 2026-12-01 | **Classification v2 (test version)** [E: §2, `scripts/classify_v2.py`]: climate from PRISM normals + AORC forcing (UNEP aridity zones, Knoben 2018 indices, Koeppen seasonality), snow cuts fitted on CAMELS streamflow timing (0.26 / 0.69), NWM target checked against Budyko (Fu, CAMELS band) before it can set a class, low-yield cut fitted on held-out skill (NWM runoff ratio 0.21, not 0.10), landscape modifiers from the hydrofabric. Explains more of held-out KGE than the current classifier (sweep eta^2 0.458 vs 0.396; VPU 06 0.347 vs 0.134) and fixes the VPU 06 "arid" artifact (638/695 become target-unreliable). 7.6% of CONUS catchments are in climates no test basin covers (mostly true arid), plus untested urban, lake, karst, glacier and pothole types. Not wired into ngencal yet. |
| 2026-12-01 | **Pegged parameters and NSE by flow regime** (advisor) [E: `scripts/brief/pegged.py`, `nse_regimes.py`]: values within 1% of a bound cluster by basin (21/24 parameter-bounds, beyond class), not by river-network neighbours; arid basins peg the water-holding combination (maxsmc high + wltsmc low, phi 0.55); humid basins peg Kn low and refkdt high with seeds agreeing (range candidates); Klf at 0 is the untouched default. NSE vs NWM: high flows fit (top 10%, held-out daily median 0.68-0.77 in humid classes), low flows don't (log NSE 0.19 in rain basins, +15% volume). |
| 2026-12-01 | **`ngencal vpu <id>`** (branch `vpu-cli`): whole-VPU calibration from the CLI. Steps: prep (ngiab-prep in forcing pieces with a hang watchdog, `--piece-months`; joined by `scripts/concat_forcings.py`), targets (`fetch_nwm_vpu.py` region + pulls), calibrate (`vpu_blockwise.py`: blocks of 2,000, kernel, best of `--seeds`), report (`summary.md`, medians over QA-passing catchments by class). Disk guard `--max-gb`. It wraps the VPU 06 scripts, so the method matches VPU 06. Not yet in VPU mode: stage 1 snow, screening, USGS. The report step reproduces the VPU 06 README numbers from its outputs. First full run: VPU 09 (Souris-Red-Rainy, 11,204 catchments) on benchmac. VPU 09's raw AORC cache is ~5.5 GB per week, so it preps in 1-month pieces. |
| 2026-12-01 | **Control run: seeds vs parameters** [E: `results/screen_seeds_control/summary.md`]: the sweep's screened sets with 3 seeds x 500 iterations, on all 44 basins. Non-arid median 0.613 (sweep) → 0.633 (screened, 3 seeds) → 0.655 (all 13, 3 seeds). Where Morris kept all 13 parameters (20 basins), the gain comes from the extra seeds (+0.03); where it dropped some (10), it comes from calibrating the dropped parameters (group median 0.545 → 0.655). Snowmelt-arid improves only with all 13 parameters (−0.61 → −0.20); rain-fed arid gets worse with them (−0.15 → −0.28). [H] Production: all 13 parameters, best of 3 seeds; Morris screening as currently tuned is dropped (§2). |
| 2026-11-30 | **Stage 1 (snow) speed** [E: Mac timings, Black River 04296000, 27 gated catchments]: stage 1 is most of a basin's compute (201 full model launches). Noah dominates: ~27 ms per catchment-year on one M4 core plus ~0.14 s per launch, linear in simulated years; CFE + SLoTH add ~10%, CSV output ~8%. Change (branch `snow-speed`): stage 1 runs Noah only with f64 output (`noah_only`, `output_format` in calibrate.py; ngencal turns both on). Same search path as before (params identical over 30 iterations, KGE within 4e-13), model time 0.39 → 0.31 s/iteration. Next: test fewer iterations (Black River median SWE KGE 0.92 at 50 vs 0.93 at 200) [P], and whether the spin-up year can go (−33%) [H]. |
| 2026-11-30 | **VPU 06 full region** [E: `results/vpu06/README.md`]: all 14,167 catchments (Tennessee), all 13 parameters, 3 seeds x 500, `vpu_blockwise.py` on benchmac (native engine); calibration + evaluation took 73 min on 16 cores. The 12,719 catchments that pass QA went from held-out median KGE 0.19 to 0.78 (IQR 0.66–0.85); 89% have held-out KGE ≥ 0.5. The 1,448 flagged catchments are mostly mainstem/reservoir reaches that get almost no local inflow in NWM (likely lake-reach qlat handling, unverified). The classifier calls 695 of them "arid (rain-fed)" from the low runoff ratio, which is an artifact (fix [P]: don't classify a catchment that fails the budget check as arid). Disk: forcing ~25 GB, bundles ~3.9 GB per 2,000-catchment block. Forcing prep hung twice in ngiab-prep ("Saving to disk"), so prep now runs under a watchdog. |
| 2026-11-30 | **44-basin sweep + method tests (NOAA brief)** [E: `brief_build/` outside the repo; scripts in `scripts/brief/`, `scripts/variant_sweep.py`]: `ngencal basin` defaults on 35 CAMELS basins (~6 per class) + the 9 test basins, 1,668 catchments. All 13 parameters with 3 seeds x 500 (vs screened, 1 seed) gave non-arid 0.61 → 0.65 held-out (≥ 0.5: 21 → 23 of 30); arid snowmelt −0.66 → −0.20; rain-fed arid unchanged or worse. Parameter test 1 (identifiability): the data pin satdk in 38% of catchments, b 24%, maxsmc 22%, Cgw 21%; Kn and Klf don't matter. Test 2: re-screening at the all-13 optimum and recalibrating only the kept parameters loses the gain (0.655 → 0.613), so parameters must leave their defaults even where they aren't identifiable. Arid diagnosis: two failure types, both on the model side. Snowmelt-arid: CFE can't make NWM's bucket-dominated response. Rain-fed arid: CFE's runoff ratio is too flat from year to year, so held-out years fail. A per-water-year volume term (E1, branch `arid-wyvol`) didn't fix it. Excluded from class tables: two subsets that don't match the gauge's drainage area, and one ephemeral gauge. |
| 2026-11-30 | **Calibration improvement research** [E: `docs/calibration_improvement_research.md`, `results/improvement_2026-11-30/`]: dev/confirm split of the sweep, kernel-only variants paired against the sweep setting with a seed noise floor. **Search effort and dropping Morris screening win on both halves**: all 13 CFE parameters at 2000 DDS iterations x best of 3 seeds gives held-out basin median +0.064 (dev) / +0.047 (confirm), 46-56% of catchments better vs 9-10% worse (seed noise ~20% each way); screened at 2000 x 3 +0.039 / +0.042. At equal calls all-13 beats screened everywhere, and seeds beat iterations per call (500 x best of 3 >= 2000 x 1). Gains sit in catchments with calibration KGE 0.6-0.8, ~0 below 0.4. Confirm-half snowmelt-arid Jemez -0.88 -> 0.02 and 10023000 -1.27 -> 0.57; rain-fed arid unchanged. No objective change helps (sqrt blend +0.002 dev / -0.004 confirm; Split KGE, KGE', np-KGE, daily scoring, priors toward hydrofabric all <= 0); dry/wet-year or 3-year windows give no consistent gain. New kernel options, off by default and bit-identical: `flow_metric`, `score_step_hours`, `lowflow_*`, `split_wy`, `prior_weight`. Proposed [P]: stage 2 default all-13, no screening, 500 x best of 3 (or 2000 x 3; ~1,400 core-h CONUS); find the search knee; SAC-SMA pilot for rain-fed arid. |
| 2026-11-28 | **Component objective and calibration windows (run 7, afternoon)** [E: `results/arid_mechanism/summary.md` §4]: new `component_weight` / `share_weight` objective in `calibrate.py` (CFE subsurface vs NWM `qBucket`, direct-runoff share vs `qSfcLatRunoff` share). At Susie Ck it reaches slow-flow KGE ~0.5 in calibration and drives surface flow to 0%, but held-out stays dry (-0.64). Calibration window (Schaake, 3 seeds): 2-yr -0.57, 3-yr -2.1, 5-yr wet+dry -1.7; Xinanjiang 5-yr gives the best calibration fit (0.37) and -0.76 held-out; Martin Ck windows -0.45 / -0.46 / -0.54 (no effect). Neither the objective nor the window fixes snowmelt-arid (question 8). Next [P]: SAC-SMA in place of CFE, wider Xinanjiang b/x ranges, or a fallback rule (advisor). |
| 2026-11-28 | **Arid mechanism + structure pilots (run 7, laptop)** [E: `results/arid_mechanism/summary.md`]: at Susie Ck the held-out failure is timing (r ~0, alpha ~2, volume 0.85): CFE-Schaake makes ~92% direct runoff and one-day storm spikes (10 days = 42% of CFE held-out volume, 3% of NWM's), while NWM's target is 63-80% `qBucket`, a smooth spring-melt pulse that ignores autumn/winter rain. Schaake runoff P²/(P+Ic) has a floor on dry soil; widening/pinning refkdt (to 300) or shallower soil doesn't remove the spikes, and CFE-Schaake can't fit `qBucket` alone (KGE -0.28 cal). Xinanjiang (NWM v3.0's own partitioning per the CFE source; Python only, Rust is Schaake-only) removes the spikes (direct runoff 0%) but CFE's subsurface runs dry in the drought (held-out -0.75 vs warm Schaake control -0.49; +bigger/slower GW -0.73, cluster daily -0.23 vs -0.50). Two new arid basins: Martin Ck NV (10329500, snowmelt) repeats Susie (-0.52, r 0.04, NWM 91% bucket); Cave Ck AZ (09512280, rain-fed ephemeral) fails mildly on volume (-0.11, r 0.51, beta 0.34, NWM 95% surface). [H] arid is two classes; snowmelt-arid needs a structure/objective that reproduces NWM's bucket memory. Next [P]: component objective (CFE subsurface vs `qBucket`, direct vs `qSfcLatRunoff`) and a calibration window with wet and dry years. |
| 2026-11-28 | **Basin-scale acceptance test at Susie Ck (run 6, laptop)** [E: `results/basin_acceptance/summary.md`]: runs 3/5 rerun, routed by t-route and scored at the outlet vs USGS daily values in both windows, with NWM, routed NWM inflow and USGS climatology as benchmarks. The earlier basin-scale win was from the drought: WY2020-21 monthly KGE 0.35-0.43 vs NWM 0.17, but in wetter WY2018-19 NWM scores 0.40 daily / 0.35 monthly while per-catchment calibrations score 0.12 / -0.01 on their own calibration years and lose to climatology (0.20). Drought daily KGE (-2.3) comes from a few ~2 m3/s storm spikes NWM and USGS don't have. Only the lumped one-set-per-basin run beats NWM at the gauge in its calibration years (0.50 / 0.46). [H] Basin-scale acceptance needs basin-scale calibration (against the gauge, swapped windows) to be viable; per-catchment calibrations would not pass. |
| 2026-11-28 | **Regionalization at Susie Ck (run 5, laptop, no calibration)** [E: `results/regionalization/summary.md`]: each catchment gets the run 3 ref parameters of its nearest donor by attributes (climate + soil + terrain); scored by `eval_run3.py`. No variant beats own calibration per catchment (best in-basin -1.27 vs -0.59) or per cluster. In-basin donors outside the own cluster keep basin monthly KGE vs USGS at 0.41-0.42 (own calibration 0.38, NWM 0.22). Cross-basin donors (all from Provo; the six basins have no arid analog, 7x farther in attribute space) give 4.7-5.4x USGS volume; uncalibrated defaults 5.4x. [H] Regionalization works only with arid donors from the same region; needs a second VPU 16 arid basin to test properly (question 8). |
| 2026-11-27 | **10-yr record (run 4, Mac, Rust kernel)** [E: `results/long_record/summary.md`]: Greenbrier, Provo, Susie Ck x {ref, (b), (a), basin} x 3 seeds, 500 its, calibrated WY2013-19 (spin-up WY2012), same held-out WY2020-21 as run 3. Held-out catchment KGE equal or worse everywhere: Greenbrier ref 0.47 -> 0.42, Provo 0.83 -> 0.82, Susie -0.59 -> -1.49 (outside seed range). Cluster daily KGE unchanged except Susie ref (-0.52 -> -0.93). A longer record is not the arid fix (question 8); [H] 2-3 recent calibration years are enough. Whole run (36 calibrations + distributed eval) took 5 min. |
| 2026-11-26 | **Target options + arid tests (run 3, Mac, Rust kernel)** [E: `results/target_options/summary.md`]: 7 basins x {ref, (b) budget-scaled, (a) upstream clusters (~5 cats, lumped prototype), one set per basin, swapped windows} x 3 seeds, 500 its; scored with the distributed C CFE. (b) fixes ET where targets fail QA but drifts from NWM per catchment (Greenbrier 0.47 -> 0.11) and gains nothing at cluster scale. (a) also fixes ET (Greenbrier 1.30 -> 1.03) and gives the best cluster-scale flow in the two budget-failing basins (Greenbrier 0.80 vs 0.78, Vermont 0.78 vs 0.75), costing 0.01-0.04 elsewhere. Question 11 [H]: prefer (a); build true grouped calibration. Susie Ck calibrated on the drought years reaches only -0.23 on them: the arid failure is not just extrapolation (question 8). Rust kernel speed on the Mac: run 1's 90 configs in 155 s vs 6.7 h [E: `runs/cfe_rust_speedtest_mac/summary.md`, not in git]. |
| 2026-11-26 | **Arid objectives, Susie Ck** [E: `results/arid_objectives/summary.md`]: 5 variants x 3 seeds, 500 its (run 2, Mac). No objective gives positive held-out catchment KGE in the WY2020-21 drought (best FDC -0.55, hourly KGE -0.63; seed spread ~0.1). Monthly KGE overfits (0.43 → 0.0) and wrecks hourly skill; log KGE trades volume (+39%); USGS volume scaling overshoots in the drought (1.59x USGS). Basin-scale, plain KGE beats NWM vs the gauge (monthly 0.39 vs 0.22). Open question 8 [H]: the problem is the targets/record, not the objective. Candidates: basin-scale acceptance, regionalization, longer record. |
| 2026-11-26 | **Iteration count** [E: `results/iteration_study/summary.md`]: cold-start stage 2, six basins, budgets 100/200/500/1000/2000 x 3 seeds (run 1, Mac). Held-out QA flow KGE gains: 100→500 median +0.03 (Vermont +0.10); 500→2000 median +0.015 (0.00 to +0.03) for 4x the cost, about the size of seed-to-seed spread. No overfitting. Working default [H]: 500 iterations, cold start; revisit once the Rust CFE kernel lands. |
| 2026-11-26 | Rust CFE kernel phases 0–3 done (branch `cfe-rust`, `results/cfe_rust/README.md`). Bit-for-bit with C CFE on 11,925 golden catchment-runs. Python objectives replayed within 1e-10. Stage 2 with the Rust DDS at parity with calibrate.py on the six basins. Measured 0.67 core-ms per catchment-iteration on the laptop, vs ~130 ms per iteration in bmi-driver. |
| 2026-11-25 | Native (no-Docker) bmi-driver engine on the interim Mac (M4 Max, 16 cores), via `CAL_NATIVE_ENGINE` in `calibrate.py`. Same CFE/Noah source commits as the image. Not bit-identical to Docker (compiler/libm), but stage 2c Greenbrier made the same DDS decisions for 27 iterations with median catchment KGE difference ~5e-5. Per-core speed 1.39× the laptop. Final parameter sets should be re-scored in Docker. |
| 2026-11-25 | Arid test basin Susie Ck NV run [E: `results/basins/10321590.json`]: calibrated catchment KGE 0.26 calib / −0.36 held-out; NWM vs USGS −0.36 held-out. Arid needs a separate strategy (open question 8). Open question 12 added: other basin classes to expect. Option (b) budget-scaled targets tested on Greenbrier (branch `budget-scaled-targets`, `results/target_budget/budget_scaled_03180500.md`): held-out 0.71 with ET 1.06× vs scaled targets, but 0.17 vs NWM per catchment; basin-total inflow parity unchanged (0.79 vs 0.82). |
| 2026-11-25 | **NWM targets don't close the water budget per catchment** [E: `results/target_budget/summary.md`]. Basin-wide P − ET − Q is 2.5–6.5% of P, but per catchment it is far off where NWM surface runoff dominates (Greenbrier: 52/58 catchments more than 10 points off; Vermont 22/30). Cause: NWM routes overland flow on its 250 m terrain grid, so a reach's `qSfcLatRunoff` drains a different area than its NHD catchment (residual vs surface depth r = −1.00 at Greenbrier). The crosswalk geometry is correct. Catchments that pass score higher held-out flow KGE in all six basins, and there two-stage matches NWM ET at 0 to −0.04 flow KGE: **most of the ET-vs-flow trade-off was the targets, not CFE structure.** New QA column `flag_budget` (`scripts/check_budget.py`), not yet an exclusion rule. Options (a) group catchments, (b) budget-scaled targets (experimental branch `budget-scaled-targets`), (c) fallback: advisor decision. |
| 2026-11-25 | Total-ET objective (`et_scope = "total"`: P − QINSUR − ΔSWE + CFE ET) tested as stage 2d on Greenbrier [E: `results/target_budget/summary.md` §1]: total ET 1.32 → 1.23× NWM, held-out flow KGE 0.628 → 0.572. Not rolled out to six basins; explained by the target budget finding above. |
| 2026-11-25 | Rust CFE plan decisions settled (`docs/cfe_rust_plan.md` §10): `rust/` here, CLI first, PET multiplier in v1, `max_gw_storage` quirk replicated with a fix flag, VPU 16 first. Arid test basin chosen: Susie Ck at Carlin NV (10321590; 67 catchments, 23 mm/yr runoff, 31% zero-flow days); pipeline running. |
| 2026-11-24 | First draft (flowchart, classes, parameters, objectives, scaling, open questions). |
| 2026-11-24 | PET multiplier tested on Greenbrier (stage 2c) [E: `results/two_stage/summary.md`]: held-out flow KGE 0.58 → 0.63, ET unchanged (1.24×). Found that the ET objective compares CFE ET only, missing Noah's ~61 mm/yr canopy evaporation and sublimation, which NWM's ET includes: total model ET is ~25% high. Next: score total ET. |
| 2026-11-24 | Stage 2b results [E: `results/two_stage/summary.md`]. Warm start + 500 iterations + ±10% ET band recovers all of the flow loss at Provo (held-out 0.84 vs flow-only 0.82) and half at Chehalis (0.81 vs 0.85), with ET 0.79 and 1.10 of NWM. Greenbrier is unchanged (0.58, ET 1.26): structural, and the PET-multiplier test case. Warm start and the ET band are the working stage-2 settings. **The iteration count is NOT settled**: 500 costs 2.5× today's stage 2. Decide after timing on the VM with the Rust CFE kernel and the other speedups (Will, 2026-11-24). |
| 2026-11-24 | Rust CFE kernel made a requirement for production (VM is 24 vCPU: today's tooling ≈ 38 days for CONUS, with the kernel ≈ 2–3.5 days). Plan: `docs/cfe_rust_plan.md`. |
| 2026-11-24 | Two-stage tested on six basins [E: `results/two_stage/summary.md`]. ET now within 0–22% of NWM (flow-only was 3–48% off). Perpetual snow gone. Vermont SWE KGE 0.71 → 0.90. Cost: held-out catchment flow KGE −0.02 to −0.12. Stage 2b (warm start, 500 iterations, wider ranges, ±10% ET tolerance) is testing on WV, WA, Provo. |

---

## 1. Pipeline flowchart

```mermaid
flowchart TD
    A[Catchment enters pipeline<br/>VPU subset, crosswalk, AORC forcing, NWM targets] --> QA{Target QA:<br/>is the NWM target trustworthy?}
    QA -->|"sliver / runoff outside 1/3-3x basin median /<br/>runoff > precip / crosswalk mismatch"| FB[Fallback: regionalize<br/>params from donors]
    QA -->|"lake or reservoir reach in catchment"| LK{Target still a<br/>land-surface flux?}
    LK -->|no / unclear| FB
    LK -->|yes| CL
    QA -->|pass| CL[Classify regime<br/>NWM peak SWE, ET/P, runoff ratio, slope, tile drainage]
    CL --> BL[Baseline run<br/>uncalibrated, bmi-driver]
    BL --> SN{Real snow AND poor baseline SWE fit?<br/>peak >= 50 mm and SWE KGE < 0.85<br/>or melt-out off > 5 d}
    SN -->|yes| S1[Stage 1: Noah snow<br/>MFSNO, SCAMAX, RSURF_SNOW, HVT >= HVB+margin<br/>objective: SWE KGE]
    SN -->|no| KEEP[Keep Noah table values]
    S1 --> SAVE
    KEEP --> SAVE[Run Noah once, save QINSUR + PET<br/>for the CFE stage]
    SAVE --> DX{Baseline diagnosis:<br/>what is off vs NWM?}
    DX -->|"ET volume off"| OBJ_ET[Use kge_et<br/>flow KGE + ET bias]
    DX -->|"baseflow / recession off"| OBJ_LF[kge_et + low-flow term<br/>widen GW ranges]
    DX -->|"flashiness / timing at outlet only"| RT[Flag for routing study<br/>not a catchment fix]
    DX -->|"mostly bias / variability"| OBJ_ET
    OBJ_ET --> S2[Stage 2: CFE params<br/>class-specific subset, DDS ~150-200 iter]
    OBJ_LF --> S2
    RT --> S2
    S2 --> ACC{Acceptance checks}
    ACC -->|"HVT >= HVB, no perpetual snow,<br/>water balance within tolerance,<br/>ET within band of NWM,<br/>held-out KGE >= threshold and >= baseline"| OK[Accept parameter set]
    ACC -->|"fails plausibility"| RETRY{Retry once with<br/>tighter bounds / other objective?}
    RETRY -->|yes| S2
    RETRY -->|no, or already retried| FB
    FB --> FBC{Donor params pass<br/>held-out check where<br/>target exists?}
    FBC -->|yes| OK2[Accept regionalized set<br/>mark as transferred]
    FBC -->|no / no target| OK3[Accept regionalized set<br/>mark as unverified]
```

Notes on the chart:
- **Target QA, water budget [E]:** `scripts/check_budget.py` flags catchments whose NWM P − ET − Q is more than 10 points of P from the basin's. It predicts held-out skill in all six basins, but fails 90% of Greenbrier, so it can't be an exclusion rule until the target question (a/b/c in `results/target_budget/summary.md`) is decided.
- **Target QA** is the existing `fetch_nwm.py check_targets` (runoff depth outside 1/3-3x the basin median, runoff > precipitation, missing target) [E: `scripts/fetch_nwm.py`; caught the 0.01 km2 Provo sliver, cat-2863832, and the low-target Sipsey cat-486443]. Crosswalk mismatches like the Chehalis gage tag (12020000 sits on 12020525's flowpath) must be checked by hand today. A CONUS run needs an automated check [P].
- **Lakes/reservoirs.** `qSfcLatRunoff + qBucket` is a land flux before routing, so a lake inside a catchment should not break the catchment target in principle [P]. Lake/reservoir handling does break comparisons at the outlet. This branch has not been tested yet [P].
- **Stage 1 selection** reuses the query already in `config/stage1_snow_gage-10154200.toml` [H].
- **Routing problems** (Sipsey: routing ceiling 0.80, 4 h early) are not fixable by catchment parameters [E: `results/basins/summary.md`]. They go to a separate channel-parameter study.

---

## 2. Classify catchments, then reuse screening per class

### Cheap diagnostics (all available before any calibration)

| Diagnostic | Source | Used for |
|---|---|---|
| NWM peak SWE (mean of WY peaks) | `fetch_nwm_land.py` [E] | snow regime, stage 1 gate |
| NWM ET / AORC P | land targets + forcing [E] | arid vs humid, ET-term weight |
| NWM runoff ratio (target / P) | `check_targets` [E] | arid / low-runoff, target QA |
| Baseline SWE KGE, melt-out offset | `compare_noah_swe.py` [E] | stage 1 gate |
| Baseline flow KGE components (bias, variability, r) | iteration 0 of `calibrate.py` [E] | which process is off |
| Baseline CFE ET / NWM ET | `compare_noah_swe.py` [E] | ET term needed? |
| Slope, crop fraction, tile-drain proxy | hydrofabric attributes [P] | flat/ag class |

### Classification v2: evidence-based axes (test version, 2026-12-01)

Code: `scripts/classify_v2.py` (rules + evidence steps), `scripts/classify_v2_compare.py`; outputs in
`brief_build/followups_2026-12-01/classify_v2/` (not in git). Not yet wired into `ngencal`.

**Why.** The draft classes below label catchments from NWM's own outputs with untuned thresholds. An NWM
artifact therefore becomes a class: 695 VPU 06 mainstem/reservoir catchments were labelled arid. Absolute SWE
thresholds mislabel wet snowy basins. There's no confidence, and flat/ag was never detected. v2 separates
*what the climate is* (independent data) from *what NWM does* (the target), and checks the second against
the first. Every cut is either a published convention or fitted on data, and is recorded in `evidence.json`.

| Axis | Index | Data | Cut / class | Basis |
|---|---|---|---|---|
| Climate: aridity | AI = P / PET | PRISM 1991-2020 4 km normals (Daly et al. 2008); PET Hargreaves & Samani (1985), FAO-56 eq. 52 | UNEP (1992) zones: hyper-arid < 0.05, arid < 0.20, semi-arid < 0.50, dry sub-humid < 0.65, humid | published convention |
| Climate: aridity, seasonality | Im, Im_r (monthly moisture index) | same | descriptors, no cut | Knoben, Woods & Freer (2018, WRR 54:5088), Willmott & Feddema (1992) |
| Climate: snow | fs = share of P on days with mean T <= 0 C | the basin's AORC forcing (actual daily weather; `scripts/forcing_snow_fraction.py`); PRISM daily normals where no forcing exists yet | rain < 0.26 <= mixed < 0.69 <= snow | [E] fitted: CAMELS (671 basins, Addor et al. 2017) half-flow date vs fs, plateau-ramp-plateau, bootstrap 90% CI 0.22-0.34 and 0.61-0.71. Below 0.26 streamflow timing ignores snow; above 0.69 it's saturated (174 -> 244 days after Oct 1) |
| Climate: precip seasonality | driest/wettest month P, half-years | PRISM monthly | dry summer (s), dry winter (w) modifiers, only in humid / dry sub-humid zones | Koeppen rules as in Kottek et al. (2006); the arid class takes precedence, as in Koeppen |
| Target: plausibility | log(NWM runoff ratio / Fu runoff ratio at the catchment's AI) | NWM + PRISM | outside [-1.30, 1.21] = **target-unreliable** | [E] Fu (1981) Budyko curve, w = 2.6 (Zhang et al. 2004); band = 2.5-97.5% of observed runoff vs Fu over 670 CAMELS basins |
| Target: yield | NWM runoff ratio | NWM | < 0.21 = **low-yield** (rain / snow subtype from fs) | [E] fitted: changepoint of held-out KGE vs NWM on the sweep (1,567 catchments, 42 basins), basin-block bootstrap 90% CI 0.16-0.29. Median KGE -0.03 below, 0.69 above |
| Target: pathway | NWM qBucket share of inflow | NWM chrtout | descriptor | results/arid_mechanism (Martin/Susie bucket-dominated) |
| Landscape | land cover mode, slope, impervious, lakes | hydrofabric v2.2 divide attributes (NWM's USGS 24-class land cover) | cropland (codes 2-6), /flat (slope in the lowest CONUS quartile, [P] no standard cut), wetland/water (16-18), urban (impervious >= 10%: Schueler 1994; Arnold & Gibbons 1996), lake | conventions; flat cut is [P] |

Group used by the pipeline: target-unreliable, else low-yield (rain / snow), else rain / mixed snow/rain / snow by
fs. Modifiers are listed after it. Basin labels use area-weighted indices plus a confidence: the share of the
basin's area whose catchments get the same group, and how far the deciding index is from its cut.

Index checks [E]: on the 43 sweep basins that are in CAMELS, PRISM P vs CAMELS (Daymet) r = 0.95 (ratio 0.99) and
AI r = 0.95 (Hargreaves AI ~0.90 of CAMELS' Priestley-Taylor AI). Snow fraction vs CAMELS: AORC forcing r = 0.957
(worst miss 0.16); PRISM daily normals r = 0.925 and monthly (Knoben's form) r = 0.914, both missing Trinity CA
(0.09 vs 0.43): a 30-year normal is a smoothed "typical day", so near-freezing places look snow-free. So fs
comes from actual daily weather, and in ngencal that means the forcing it already prepares before classifying.

**Results [E]** (`compare_sweep.md`, `compare_vpu06.md`, `coverage.md` in the output folder). eta^2 = share of
the variance of held-out KGE ranks that lies between groups (Kruskal-Wallis effect size), QA-passing catchments:

| Test | Current classifier | Brief groups (manual override) | v2 |
|---|---|---|---|
| Sweep, 42 basins, catchment labels | 0.396 (5 groups) | 0.438 (6) | **0.458** (6) |
| VPU 06, 14,167 catchments (out of sample for the 0.21 cut) | 0.134 (2) | n/a | **0.347** (3) |

- VPU 06: 638 of the 695 catchments the current classifier called arid are target-unreliable (median AI 1.15,
  humid; NWM runoff ratio 0.06 where Budyko expects 0.36); held-out KGE: target-unreliable -2.19, low-yield 0.13,
  rain 0.79.
- Sweep: v2 finds Martin Ck (low-yield, snow) without the manual override, and flags Corral Gulch (mismatched
  subset) and Seco Ck (ephemeral) as target-unreliable on its own (catchment KGE -0.60).
- Under the CAMELS-derived snow cuts most western "snow" basins are *mixed* (fs 0.30-0.66): only fs >= 0.69 is
  snow-dominated in the streamflow-timing sense. Provo (0.66) sits just below; its confidence says so.
- Misses: Coal Ck UT and Little Withlacoochee FL are low-yield (NWM runoff ratio 0.19, 0.18) but calibrate
  fine (0.66, 0.61). Jemez and Susie get the rain subtype with fs 0.23-0.25, just under the 0.26 cut, though
  their failure is the snowmelt one; the subtype cut needs more than fs (bucket share, [P]). West Canyon's bad
  subset is not caught (see limits).

**Coverage: there are more classes than we have tested [E]** (`coverage.md`, random 2% of CONUS catchments,
16,631). 7.6% of CONUS catchments are in climate cells no sweep basin tests, mostly *arid* in the UNEP sense
(AI < 0.20, 6.3% of CONUS, desert Southwest): our "arid" basins are all semi-arid or drier sub-humid. Landscape
types with no test basin: urban (3.1%), lake/reservoir catchments (0.7%), barren (0.4%); wetland/water (5.5%) and
flat cropland (12.6%) have only 2 and 4 basins. Not detectable with current data, so not counted: karst
(Edwards Plateau, Florida, Ozarks), glacier-fed (North Cascades), regulated / irrigated, prairie-pothole
non-contributing areas (VPU 09, the Mac run), coastal / tidal.

Known limits [P]: Budyko only catches gross target errors. West Canyon UT (subset 0.19x the gage area) passes,
so the gage-area check in `collect.py` is still needed for gage basins. The low-yield cut is fitted on the
same sweep it is scored on (VPU 06 is the out-of-sample test). Karst, glacier, regulation and prairie-pothole
non-contributing areas need data we don't have yet (see question 12).

### Draft classes (superseded by v2, kept for reference) [P]

Thresholds are first guesses. We should tune them on the VPU.

| Class | Rule (draft) | Test-basin example | What differs |
|---|---|---|---|
| Snow-dominated | NWM peak SWE >= 150 mm | Provo UT | stage 1 only if baseline SWE is poor (Provo's baseline SWE KGE is already 0.92) |
| Mixed snow/rain | 50-150 mm | Black R VT | stage 1 likely (VT melts out 18 days early); baseflow emphasis |
| Rain, humid | < 50 mm, ET/P < 0.6 | Sipsey AL, Greenbrier WV, Chehalis WA | no stage 1; routing check if flashy |
| Flat / agricultural | low slope + high crop fraction | Robinson Ck IL | CFE structure may be the limit (41% of gap closed); low-flow term |
| Arid / ephemeral | runoff ratio < ~0.1 or ET/P > 0.85 | Susie Ck NV (10321590) | **Standard approach fails** [E: `results/basins/10321590.json`]: held-out catchment KGE −0.36, and NWM itself is −0.36 vs USGS. Needs its own strategy (TBD) |

### Reuse screening per class instead of re-screening every catchment [P]

- Screening is expensive and the ranking was stable. satdk was #1 in all six basins, and the top 3 were satdk/maxsmc/refkdt in 4 of 6 [E: `results/basins/summary.md`]. Provo's top 15 held across 3, 6 and 8 Morris trajectories [E: `results/screen_gage-10154200_r8/README.md`].
- Proposal: run Morris on ~3-5 representative basins per class, sampled across the VPU or CONUS. Use the union of the top-ranked parameters as that class's calibration set. Re-screen only when a class's acceptance rate is low.
- With bmi-driver, a Morris screening of one basin is minutes. The Spearman ranking matched ngen exactly (1.000) [E: calibration progress report 2026-11-23]. Per-class screening is therefore cheap; per-catchment screening is not needed.

---

## 3. Parameter priorities

### Stage 1, Noah snow (only where gated in) [E for 2 basins]
- MFSNO, SCAMAX, RSURF_SNOW, and HVT with `above_table = "HVB"` [config: `stage1_snow_*.toml`].
- Tested: the gate picked 35/53 Provo and 27/30 Vermont catchments. Vermont SWE KGE 0.71 → 0.90, melt-out 17 → 10 days early; Provo 0.92 → 0.93 (already good) [E: `results/two_stage/summary.md`].
- Vermont still melts out ~10 days early: the remaining gap may be forcing or Noah structure, not parameters [P].
- Evidence: SCAMAX has the largest effect on correlation of any parameter (snowmelt timing). MFSNO and RSURF_SNOW rank low against hourly flow, but that ranking may not hold against SWE [E: screening README].
- HVT must stay above HVB. Two catchments grew perpetual snow because calibrated HVT fell below HVB [E: `results/noah_swe/summary.md`].

### Stage 2, CFE vs flow + ET [H]
- **Core (all classes):** satdk, maxsmc, b, wltsmc, refkdt. These are ranks 1-4 and 6, and in the top 10 for 77-100% of catchments [E: screening].
- **Groundwater / recession:** Cgw, expon, max_gw_storage. These matter for the winter-baseflow gap at Provo (~40% low Jan-Mar) and for weak basins [E: progress report]. Widen their ranges for VT/IL-like classes [P].
- **Shape / routing inside CFE:** slope, satpsi, Kn, Klf, alpha_fc (ranks 8-15) [E]. Candidates to drop where the class screening shows them inert, to save iterations [P].
- **Removed from stage 2:** SCAMAX and HVT. HVT acted as a PET knob; flow calibration changed Noah PET at Sipsey from 1399 to 1268 mm/yr [E: noah_swe summary].
- **Pinned at bounds in stage 2** (≥ 25% of catchments) [E: stage2 best_params]: Vermont Kn low 63%, satpsi low 33%, Cgw high 30%; Chehalis Kn low 53%, Klf low 37%, b low 26%; Greenbrier maxsmc high 19%. Kn and Klf at 0 are their physical floor: CFE turning off its lateral subsurface path is a structural signal, not a range problem.
- **Candidate new parameter: PET multiplier** on the PET Noah passes to CFE [P]. With ET in the objective, CFE soil parameters must both cap ET and shape runoff, so the two compete. A multiplier gives ET its own control (what HVT was being misused for, but explicit). Needs a small change in the bmi-driver fork or CFE. Build it if stage 2b leaves a real flow-KGE gap.

### Leave at defaults
- **Inert in PET mode (exactly zero effect):** MP, VCMX25, RSURF_EXP, DKSAT, REFKDT, SLOPE (Noah) [E: screening]. MP, VCMX25 and RSURF_EXP are in ngiab-cal's default list; we should tell upstream.
- **Near-zero effect on flow:** CWP, BEXP, SMCMAX (Noah) [E].
- **Known model issues, not parameters:** TBOT is hard-coded at 263 K, and `set_value("max_gw_storage")` doesn't rescale the initial GW storage [E: next steps recap]. Spin-up or warmup has to absorb the latter.

---

## 4. Objectives and validation

| Stage / case | Objective | Status |
|---|---|---|
| Stage 1 snow | SWE KGE at NWM 3-hourly times | [E] Vermont 0.71 → 0.90 |
| Stage 2 default | `kge_et` = 1 - sqrt((1-KGE)^2 + (w*e)^2), e = max(0, \|ET_cfe/ET_nwm - 1\| - tolerance), w = 1 | [E] tested with tolerance 0: ET lands within 0–22% of NWM, but flow KGE drops most where flow-only had distorted ET (WV −0.12, WA −0.08). Illinois and Sipsey, where ET was already right, barely change. Tolerance 0.1 + warm start in test (stage 2b) |
| Weak baseflow (VT, IL-like) | kge_et + low-flow term (KGE on log or sqrt flow, or a weighted mix) | [P] |
| Arid / ephemeral | volume + timing terms, not plain KGE; or skip and regionalize | [P] |
| Ranking during screening | bounded KGE = KGE/(2-KGE) | [E] |

Split-sample design:
- **Current [E]:** WY2017 warmup, calibrate WY2018-19, validate WY2020-21. Held-out median catchment KGE went from 0.34 to 0.78 across basins.
- **Proposed [P]:**
  - Use a 10+ year record with at least two splits, swapping calibration and validation, and include a wet-year/dry-year contrast. Provo undershoots the dry WY2018 SWE by ~20%.
  - Add a validation check against USGS at gaged outlets. This is not a calibration target; it tracks parity with NWM.
  - Make the acceptance window long enough to catch slow drift. The perpetual-snow failure was invisible in the 2-year flow KGE.

Acceptance checks [P, thresholds to set]:
- Physical: HVT >= HVB, and late-summer SWE about 0 wherever NWM's is.
- Water balance: P - Q - ET within ~10% of NWM's own residual (NWM's closes 3-7%) [E: `results/land_targets/summary.md`].
- ET within ±20-25% of NWM.
- Held-out KGE >= baseline and >= a class threshold.

---

## 5. Scaling path and compute

| Step | Catchments | Purpose |
|---|---|---|
| 6 test basins (done) | 225 | method works on held-out years [E] |
| 6 basins, two-stage (done) | 225 | ET near NWM and no perpetual snow, at a cost in flow KGE [E: `results/two_stage/summary.md`]; stage 2b testing whether warm start + tolerance recovers it |
| One VPU | 10-30k | class rules, screening reuse, target QA at scale, regionalization test |
| CONUS | ~800k | production |

Compute estimates (bmi-driver ~0.2 s per catchment-5yr; core counts are laptop-core equivalents) [P, arithmetic only]:
- **Single-stage, 200 iterations, 5 yr:** 800k x 200 x 0.2 s = ~8,900 core-h. Stopping at the score end (3 simulated years) and using 150 iterations brings it to ~4,000 core-h. That matches the progress report's ~4,200 core-h.
- **One VPU (20k):** ~220 core-h for 5 yr / 200 iterations. That matches the "~200 core-hours" in the next-steps recap.
- **Two-stage with the Rust CFE kernel:**
  - Noah is ~60-70% of cost. Running it once per catchment (plus stage-1 DDS on the snow subset only) removes most of the cost.
  - The CFE stage at 10-100x faster becomes tens to a few hundred core-h for CONUS.
  - Expected total: well under 1,000 core-h, dominated by stage 1 on snowy catchments. This is unmeasured; the snow fraction of CONUS is unknown.
- **Storage for saved Noah outputs:** 2 vars x 43,824 h x 4 B ≈ 0.35 MB per catchment for 5 yr, so ~0.3 TB for CONUS (more for 10+ yr). This fits the 20 TB VM.
- **The bottleneck at CONUS is probably data prep, not model runs:** NWM extraction aligned to zarr chunks, AORC subsetting, and the crosswalk. The Sipsey AORC download alone took ~25 min.

Where the Rust CFE kernel fits [P]:
- It goes after stage 1 and the saved-Noah step. It runs K parameter sets x N catchments per call, with DDS in-process.
- Validate it against C CFE through bmi-driver outputs on the six basins before using it on the VPU.
- Until then, the VPU can run on bmi-driver, which is affordable at ~220 core-h.

Regionalization for uncalibratable or ungauged catchments [P]:
- Donors are accepted catchments in the same class and nearby, ranked by attribute similarity (soil, veg, slope, climate) and distance.
- Options: nearest-donor transfer; attribute-similarity transfer; or regression of each parameter on attributes (fit on the VPU, test with leave-one-out).
- Test on the VPU by holding out accepted catchments and scoring transferred parameters against their own NWM targets.
- Sliver catchments probably just inherit their neighbour's parameters. Their output is too small to matter at the outlet.

---

## 6. Open questions for advisor / team

1. **Parameter list:** confirm the 13 CFE params for stage 2 and the 3-4 Noah snow params for stage 1. Is the 15-param list from the six-basin run the one to scale, or the two-stage split? Decide after the current run.
2. **Routing in scope?** Channel parameters (n, MusK) could close the Sipsey gap (outlet 0.76 vs ceiling 0.80, 4 h early). Is matching NWM's outlet part of the goal, or only catchment inflow?
3. **NWM vs USGS:** where NWM is itself poor vs USGS (Vermont 0.55, Chehalis 0.41), do we still match NWM? The project goal says yes (parity). Should we flag these catchments in the white paper?
4. **Lakes/reservoirs:** keep catchments with NWM lake or reservoir reaches in the calibration set, or exclude them until the reservoirs-off issue in t-route is sorted?
5. **PET mode:** is running Noah in PET mode (so CFE does actual ET) the intended NextGen configuration for production? It makes 6 Noah params inert and makes NWM ET a check on CFE only. New evidence: Noah's PET is 1.6–2× NWM's actual ET, and with ET in the objective CFE can't match both NWM flow and ET in some basins (WV stays 22% high on ET; Provo ends 15% low and loses outlet KGE 0.94 → 0.82) [E: `results/two_stage/summary.md`]. Options: a PET multiplier (cheap), or Noah options closer to NWM's Noah-MP (team decision).
10. **ET vs flow trade-off:** how much flow KGE are we willing to give up for ET that matches NWM? This sets `et_weight` / `et_tolerance` in production.
6. **Weak basins:** for Vermont (0.57) and Illinois (41% of gap closed), is a lower acceptance bar OK, or is CFE structure (no tile drainage, simple GW bucket) something to raise upstream?
7. **Record length:** can we afford 10+ years for calibration/validation at CONUS (storage and time roughly double)?
8. **Arid strategy (needed):** Susie Ck shows plain KGE calibration to NWM fails where flow is mostly zero, and NWM is itself poor there (−0.36 vs USGS held-out). Options to weigh: volume/timing objectives, flow-duration or signature targets, USGS where NWM is poor, or regionalization only. Ruled out [E: run 2, run 4]: alternative objectives (no positive held-out catchment KGE) and a longer record (10-yr makes held-out worse, -0.59 -> -1.49). Remaining: basin-scale acceptance (basin monthly KGE vs USGS ~0.4 beats NWM's 0.22) or regionalization. Run 5 [E]: regionalization does not beat own calibration per catchment; in-basin donors match it at basin scale (0.42); donors from non-arid basins fail (5x volume). So regionalization needs arid donors from the same region (test with a second VPU 16 arid basin). Run 6 [E]: routed and scored at the gauge in both windows, per-catchment calibrations beat NWM only in the drought years and lose to NWM and climatology in WY2018-19; basin-scale acceptance is only viable with basin-scale calibration (untested). Run 7 [E]: the snowmelt-arid failure is CFE structure (Schaake runoff floor; no bucket memory); Xinanjiang fixes the spikes, not the memory. Testing a component objective and a wet+dry calibration window. Decide before VPU 16, which is largely arid.
12. **Other classes:** which other basin classes should we expect at VPU/CONUS scale beyond the five drafted (snow, mixed, humid rain, flat/ag, arid)? Candidates to check: karst, lake/wetland-dominated, urban/impervious, glacier-fed, regulated/irrigated, coastal/tidal. Each needs a test basin or a fallback rule. **2026-12-01 [E]:** classify_v2's coverage check (§2) puts 7.6% of CONUS catchments in untested climates (mostly UNEP-arid desert, 6.3%) and finds no test basin for urban (3.1%), lakes (0.7%) or barren; karst, glacier, regulated and pothole areas need extra data (USGS karst map, RGI glaciers, NID dams / irrigation, a non-contributing-area layer). Next [P]: pick one test basin per untested type, starting with true-arid (VPU 15) and urban.
11. **Targets that don't close the budget:** NWM's per-catchment surface runoff comes from its 250 m routing grid, not the catchment. Do we (a) calibrate groups of catchments, (b) rescale target volumes so each catchment's budget closes (not pure NWM output), or (c) keep NWM's targets and send failing catchments to the fallback? [E: `results/target_budget/summary.md`]
9. **Acceptance thresholds:** who sets them? Class-specific or a single CONUS number?

## 7. Pipeline-structure tests (plan, 2026-12-02) [P]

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

