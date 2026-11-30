# Calibration improvement research (2026-11-30)

Which changes to the stage-2 method raise held-out flow KGE vs NWM Retrospective v3.0, by basin class,
and what they cost at VPU/CONUS scale. Branch `improve-research` (off `improve`). Results:
`results/improvement_2026-11-30/` (README there lists every file). Labels: **[E]** measured here,
**[L]** literature (cited), **[H]** hypothesis, **[P]** proposal (untested).

Method of every test: dev/confirm split of the 44-basin sweep (`improvement_2026-11-30/dev_confirm_split.csv`,
random half per class, seed 1). Methods were chosen on the dev half (20 basins with finished runs: 14
non-arid, 6 arid) and only the dev winners were run on the confirmation half. Kernel-only variants of the
sweep's stage 2 (`scripts/variant_sweep.py`; Rust kernel, existing bundles, so Noah/stage 1 unchanged),
calibrated on WY2018-19 and scored on held-out WY2020-21: median over QA-passing catchments of hourly
flow KGE vs NWM. Paired per basin and per catchment against the control (the sweep's own setting: screened
parameters, `kge_et`, ET band 10%, 500 DDS iterations, 1 seed). **Noise floor**: the control rerun with
seeds 2 and 3. Seed alone moves the basin median by up to ±0.02 and moves ~20% of catchments by more than
0.05 bounded KGE each way, so a variant counts only if it beats those numbers.

Terms: **bKGE** = bounded KGE, KGE / (2 − KGE), in (−1, 1]; used for medians and paired changes because
single-year or near-dry KGEs explode (−381). **all-13** = calibrate all 13 CFE parameters (no Morris
screening). **N × best of K** = K independent DDS runs of N iterations, keep the best per catchment by
calibration objective.

<!-- RANKED -->

<!-- EXPERIMENTS -->

## Literature [L]

From a deep-research pass (5 search angles, 23 sources fetched, 25 claims put to 3-vote adversarial
checks; 23 kept, 2 refuted). None of these studies emulates a reference model or uses CFE; nearly
all calibrate to observed flow, mostly in Australia, Ireland or CAMELS. Transfer the direction, not
the numbers.

| Route | What the literature says | Source |
|---|---|---|
| Wet → dry transfer | Calibrating on a wetter period over-produces in a drier one (and the reverse); a 10-20% rainfall difference gives ~20% absolute volume bias on average. Rainfall change matters far more than PET. | Coron et al. 2012, WRR 48 W05552 |
| Single-objective calibration | Many "model fails under drought" results are calibration artifacts: Pareto search found parameter sets good in both wet and dry periods for 155 of 282 apparent failures. Catchments that fail even then are drier, flatter and more drought-prone (a structural limit). | Fowler et al. 2016, WRR 52:1820 |
| Objective for drying climates | Avoid untransformed least-squares objectives (NSE, plain KGE on flow). Split KGE (mean KGE over years, each year weighted equally) and an absolute-error index transferred better into the Millennium Drought. | Fowler et al. 2018, WRR 54:3392 |
| sqrt-flow KGE | KGE on sqrt(Q) was the most robust single objective across signature sets and lost < 0.01 from calibration to evaluation; signature-tailored objectives transferred worse. | Hallouin et al. 2020, HESS 24:1031 |
| Non-parametric KGE | Equal or better on mean and low flows in an independent period, worse on timing-sensitive high flows; the FDC term does most of the work. | Pool et al. 2018, HSJ 63:1941 |
| KGE component weights | Reweighting alpha trades one term against another (VIC: better variability, worse mean and r). | Mizukami et al. 2019, HESS 23:2601 |
| Search budget | Beyond ~10k calls, calibration gains are marginal; validation skill has no general relation to budget (1k-30k) and sometimes degrades, mostly when calibration and validation climates differ. (Smallest budget tested: 1k.) | Piotrowski et al. 2019, WRM 33:19 |
| Algorithm | DDS is the right choice for ~10+ parameters at limited budget; SCE-UA wins only at ≤ 6 parameters or unlimited budget. Evidence on CMA-ES vs DDS is unresolved (a "they tie" claim was refuted). | Tolson & Shoemaker 2007; Arsenault et al. 2014 |
| Learned parameters (dPL) | One attribute-to-parameter network trained across basins beats regionalization in time and space transfer (VIC: NSE 0.44 vs 0.32 for MPR; HBV ungauged: KGE 0.56-0.59 vs 0.48). Self-reported, USGS targets, no arid breakdown; differentiable models are weakest in highly arid and human-affected basins. | Tsai et al. 2021 Nat Comms 12:5988; Feng et al. 2022 WRR, 2023 HESS 27:2357, 2024 GMD 17:7181 |
| MPR | One CONUS set of transfer-function parameters for VIC did about as well as per-basin calibration, without discontinuities. | Samaniego et al. 2010; Mizukami et al. 2017 WRR 53:8020 |
| CFE specifically | A differentiable CFE (dCFE) in NeuralHydrology is being trained to regionalize CFE parameters across CONUS for NextGen. NGWPC's region manager regionalizes gauge-calibrated CFE parameters to ungauged catchments. | EGU26-14714 (Li, Wood, McKenzie, Frame); ngwpc.github.io/nwm-region-mgr |
| Formulation choice | Picking the best NextGen formulation per basin beat NWM v2.1 at 64% of CAMELS basins and raised overall skill; NWM bias is largest in arid, snowy and urban basins. No dryland breakdown of CFE vs SAC-SMA/TOPMODEL/LASAM was found. | OWP, AMS 2024; Frame et al. 2025 JAWRA; JGR-Atmos 2023 NWM v2.0 evaluation |
| Arid structure | NWM itself struggles with low flows in the semi-arid southwest; adding channel transmission losses plus a new objective improved 85% of semi-arid basins (calibration period). Infiltration-excess dominates where arid climate and storms are in phase. | Lahmers et al. 2021 JHM; HESS 30:553 (2026) |
| NWM as target | NWM v3.0 has considerable skill limits against simple benchmarks in about a third of its calibration basins and half the regionalized ones; NWM v2.1 beat seasonal climatology at only ~80% of 5,390 gauges. | Gründemann, Knoben et al. 2026 (EGUsphere); Towler et al. 2023 HESS 27:1809 |
| Longer record | Catchments with nonstationary rainfall-runoff need longer calibration; but simply adding drought years did not improve reliability without a matching objective. | J. Hydrol. 2022 (UiO repository); Trotter et al. MODSIM 2021 |

Not found or not verified: multi-start or difficulty-adaptive budgets, ET constraints, hourly vs daily vs
event scoring, spin-up length, MPR on CFE, SAC-SMA/LASAM/TOPMODEL/LSTM in drylands, cluster calibration.
Rankings on those rest on our runs.

<!-- PLAN -->

<!-- OPEN -->
