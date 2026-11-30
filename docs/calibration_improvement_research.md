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

## Ranked routes

Gain = held-out (WY2020-21) catchment flow KGE vs NWM. Cost at CONUS uses the measured stage-2 kernel
rate on the Mac (~1 core-ms per catchment-iteration; 500 x 1 = ~0.5 core-s per catchment, measured while
other jobs ran) and ~800k catchments.

| # | Route | Evidence | Gain | Cost at CONUS | Risk | Call |
|---|---|---|---|---|---|---|
| 1 | **All 13 CFE parameters + more DDS search** (drop Morris screening; 2000 iterations x best of 3 seeds) | [E] dev and confirm, beyond noise | dev +0.064 / confirm +0.047 basin median; 46-56% of catchments better vs 9-10% worse (seed noise: ~18-20% each way) | ~1,400 core-h (~2.5 days on the 24-vCPU VM) vs ~110 for today's 500 x 1; Morris screening step goes away | low: ET moves -0.01; a few arid basins overfit (Green ND) | **adopt** |
| 2 | **Spend calls on seeds, not iterations** (500 x best of 3 instead of 2000 x 1) | [E] dev, both parameter spaces | same or better per call: all-13 500 x best of 3 (1,500 calls) +0.100 mean bKGE vs screened control, 2000 x 1 +0.096 | 1,500 calls ~350 core-h | low | **adopt** as the budget knob |
| 3 | Difficulty-adaptive budget | [E] partial: gains concentrate where calibration KGE is 0.6-0.8; catchments below 0.4 gain ~0 | saves calls, little gain | cheaper | low | [P] test next week |
| 4 | Algorithm change (SCE-UA, CMA-ES) | [L] DDS is the right choice at ~13 parameters; CMA-ES unresolved | none expected | n/a | n/a | skip |
| 5 | Objective changes: sqrt-flow blend, Split KGE, KGE', non-parametric KGE, daily scoring | [E] dev (and confirm for sqrt) | sqrt +0.002 dev, -0.004 confirm (not real); Split KGE ~0; KGE' -0.004, np-KGE -0.12, daily -0.07 | free | n/a | **keep hourly KGE + ET band** |
| 6 | ET band / weight / flow-only | [E] batch 1 | 0.000 to -0.003 | free | n/a | keep as is (band rarely binds) |
| 7 | Priors toward hydrofabric values | [E] dev | -0.013 (0.1), -0.021 (0.3); 11 of 20 basins worse at 0.3 | free | n/a | drop |
| 8 | Wider ranges, PET multiplier, class-specific ranges | [E] batch 1 | -0.002 / -0.005 | free | n/a | drop for now |
| 9 | Calibration window: wet vs dry years, 3 vs 2 years, 7 years | [E] year configs, window length, run 4; [L] Coron 2012, Fowler 2016 | no consistent gain from dry or wet years or a third year (-0.005 to +0.014); 7 years worse at 3 basins | forcing downloads | medium | **don't buy older forcing for this**; 2 recent years stay |
| 10 | Learned parameters (dPL / dCFE, MPR) | [L] large transfer gains elsewhere; [E] run 5: in-basin donors match own calibration at basin scale only | unknown for NWM emulation | high build cost, cheap to apply | medium | medium-term; contact the dCFE group (EGU26-14714) |
| 11 | Other structure for arid (SAC-SMA, TOPMODEL, LSTM; Xinanjiang; per-year volume) | [E] Xinanjiang and yearly-volume term fail (E1/E2); [L] NWM itself weak in arid SW | unknown | bmi-driver path, no kernel | high | [P] small arid pilot with SAC-SMA |
| 12 | Different targets (budget-scaled, clusters, USGS where NWM is poor) | [E] runs 3-4 worse; [L] NWM v3.0 weak vs benchmarks in ~1/3 of calibration basins | negative or n/a | | | flag NWM-poor basins in reporting, keep NWM targets |

Bottom line [E]: the sweep under-searches. Most of today's measurable gain comes from search effort and
from calibrating all 13 parameters, which only pays off once the search is big enough (all-13 at 500 x 1:
-0.003 basin median, the batch-1 result). Every cheap objective, range, prior and window change tested is
within or below the seed noise. The rain-fed arid failure is not touched by any of it.


## Experiments today

### A. Calibration years (`year_configs.py`, 13 basins, 10 arid) [E]

Calibrate on the driest year, the wettest year, an adjacent wet+dry pair, or WY2018-19; score each water
year alone. Tables: `results/improvement_2026-11-30/yearcfg/`.

- "mixed" resolved to WY2018-19 (= std) in 10 of 13 basins, so it only differs in 3; drop it.
- Dry-only vs wet-only on the years blind to both: no consistent winner (arid median -0.086 bKGE,
  4 better / 5 worse; non-arid +0.018, 0/0).
- Two years beat one: dry vs WY2018-19 -0.097 (arid), wet vs WY2018-19 -0.008 (arid), -0.048 (non-arid).
- Transfer direction: blind years drier than every calibration year are the worst case (arid median
  KGE -3.2 vs -0.5 for wetter blind years; non-arid 0.57 vs 0.71), matching the wet-to-dry bias in the
  literature [L: Coron 2012].
- Part of it is structural: in arid basins CFE can't fit the driest year even when calibrated on it
  (median in-sample bKGE -0.37 = KGE -1.2). The extra loss from not seeing it is ~0.35 bKGE (wettest
  year: 0.56). Non-arid: 0.26 and 0.11.

### B. Window length, 2 vs 3 years (`year_configs.py --configs`, 24 dev basins) [E]

Paired on the same left-out year (`results/improvement_2026-11-30/winlen/`):

| Left-out year | Pair | Median change, bKGE | Better / worse (> 0.05) |
|---|---|---|---|
| WY2021 | 3 yr (18-20) vs 2 yr (19-20) | +0.014 | 5 / 2 |
| WY2021 | 3 yr (18-20) vs 2 yr (18-19) | +0.002 | 6 / 3 |
| WY2018 | 3 yr (19-21) vs 2 yr (19-20) | +0.005 | 4 / 0 |
| WY2018 | 3 yr (19-21) vs 2 yr (20-21) | -0.005 | 1 / 7 |

A third year doesn't reliably help; with run 4 (7 calibration years: Greenbrier 0.47 -> 0.42, Provo
0.83 -> 0.82, Susie -0.59 -> -1.49) the record-length route is closed for the method [E]. The literature
agrees that more years alone don't fix drought transfer without a matching objective [L: Trotter 2021].

### C. Kernel variants on the dev half (`variant_sweep.py`; `results/improvement_2026-11-30/variants_dev/`) [E]

Control = sweep settings, 500 x 1. Noise floor = control at seeds 2 and 3.

| Variant | Basin median change | Basins better / worse | Catchments better / worse (> 0.05 bKGE) |
|---|---|---|---|
| seed 2 / seed 3 (noise) | -0.004 / -0.001 | 5/7, 4/6 | 22%/18%, 18%/20% |
| **screened, 2000 x best of 3** | **+0.039** | **14 / 0** | **39% / 8%** |
| **all-13, 2000 x best of 3** | **+0.064** | **15 / 2** | **56% / 10%** |
| all-13, 2000 x 3 + sqrt blend | +0.064 | 15 / 2 | 59% / 11% |
| all-13, 500 x 1 | -0.003 | 7 / 6 | 30% / 21% |
| sqrt-flow blend 50% | +0.002 | 6 / 4 | 32% / 14% |
| log-flow blend 50% | -0.015 | 6 / 9 | 24% / 24% |
| Split KGE (per water year) | -0.017 | 7 / 10 | 29% / 29% |
| Split KGE + sqrt | +0.007 | 8 / 7 | 34% / 29% |
| KGE' | -0.004 | 4 / 8 | 18% / 37% |
| non-parametric KGE | -0.116 | 7 / 12 | 25% / 53% |
| daily scoring | -0.074 | 2 / 17 | 16% / 45% |
| prior 0.1 / 0.3 | -0.013 / -0.021 | 0/6, 0/11 | 8%/16%, 10%/25% |

Other metrics (held-out, vs the rescored control; `variants_dev/other_metrics.csv`): the sqrt blend also
raised daily and sqrt-flow KGE and cut arid volume error (|ln vol ratio| 0.48 -> 0.44) on dev; daily
scoring did not even raise held-out daily KGE (+0.001); KGE' and np-KGE cut arid volume error
(0.39, 0.37) at the cost of timing.

### D. Search effort: iterations vs seeds (`search_matrix.py`; `results/improvement_2026-11-30/search/`) [E]

Every 2000-iteration seed rebuilt at 250/500/1000/2000 iterations from its history, plus best-of-3 of
the three 500-iteration replicates; held-out change vs the screened 500 x 1 control, QA catchments:

| Budget | Calls | Screened: mean change bKGE | All-13: mean change | All-13: better / worse |
|---|---|---|---|---|
| 500 x 1 | 500 | +0.003 (noise) | +0.053 | 32% / 18% |
| 1000 x 1 | 1000 | +0.020 | +0.085 | 41% / 15% |
| 500 x best of 3 | 1500 | +0.035 | +0.100 | 43% / 12% |
| 2000 x 1 | 2000 | +0.029 | +0.096 | 44% / 14% |
| 2000 x best of 3 | 6000 | +0.056 | +0.143 | 56% / 10% |

- At equal calls all-13 beats screened everywhere: screening (keep_frac 0.05) costs skill now that the
  kernel makes all 13 cheap.
- Seeds beat iterations per call (500 x best of 3 >= 2000 x 1). Calibration-window fit is still rising
  at 6000 calls: the knee isn't found.
- By difficulty (`search/per_catchment_b5_vs_b1.csv`): held-out gains come from catchments with control
  calibration KGE 0.6-0.8 (+0.05-0.07 bKGE, ~60-80% better); below 0.4, ~0. Search doesn't rescue
  structural misfits.
- The literature's "more budget doesn't help validation" [L: Piotrowski 2019] starts at 1,000 calls with
  other models; here 500 is clearly under-searched.

### E. Confirmation half (only dev winners; `results/improvement_2026-11-30/variants_confirm/`) [E]

| Variant | Basin median change | Basins better / worse | Catchments better / worse |
|---|---|---|---|
| seed 2 / seed 3 (noise) | +0.007 / +0.002 | 6/4, 5/2 | 18%/18%, 20%/17% |
| **screened, 2000 x best of 3** | **+0.042** | **14 / 0** | **32% / 7%** |
| **all-13, 2000 x best of 3** | **+0.047** | **14 / 1** | **46% / 9%** |
| sqrt-flow blend 50% | -0.004 | 8 / 6 | 15% / 29% |
| all-13, 2000 x 3 + sqrt blend | pending: run `c_all13_it2000s3_sqrt50` was still running at write-up (Mac, `~/cal/variants_confirm/`); rerun `summarize_improvement.py` on the confirm folder to add it. The sqrt blend alone did not confirm, so expect it to track all-13, 2000 x 3 | | |

By class (all-13, 2000 x 3): non-arid +0.042 (10/0); arid +0.474 basin median, driven by the two
snowmelt-arid basins: Jemez R NM -0.88 -> +0.02 and 10023000 -1.27 -> +0.57 (calibration KGE 0.81);
rain-fed arid barely moves (Cherry 0.07 -> 0.05, Cave Ck -0.10 -> -0.06, Los Gatos -7.9 -> -5.8,
Corral Gulch -1.9 -> -2.3, a 6-catchment sliver). On dev the snowmelt-arid basins improved only modestly
(Susie -0.39 -> -0.23, Vernon -0.44 -> -0.37), so [H] freeing the groundwater parameters helps
snowmelt-arid basins where NWM's bucket pulse is reachable, not all of them.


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

## Recommended plan

### Next week
1. **Change the stage-2 default** [P, backed by A-E]: all 13 CFE parameters, no Morris screening,
   DDS 500 iterations x best of 3 seeds (or 2000 x 3 when compute allows). In ngencal this is a method
   option (seeds, screening off), not a kernel change. Re-score the six test basins with the
   distributed C CFE to close the loop.
2. **Find the knee** [P, ~30 min Mac]: all-13 at 1000 x 3, 4000 x 1 and 1000 x 5 on the dev half; then
   a difficulty-adaptive rule (stop seeds early where they agree; extra seeds only where calibration KGE
   is 0.4-0.8 and still rising), checked on the confirm half.
3. **Snowmelt-arid** [P]: which parameters moved at Jemez and 10023000 (Cgw, expon, max_gw_storage?) and
   why much less at Susie/Vernon; compare with NWM bucket share.
4. **Rain-fed arid** [P]: no calibration change helps; next is structure. Pilot SAC-SMA (Fortran BMI)
   on Cherry, White Rock, E Fk Little Wichita through bmi-driver/calibrate.py (hours, not seconds,
   per basin). LASAM is C++ and not covered by bmi-driver's adapters [H].
5. Write NWM-vs-USGS skill flags into the per-basin results (Green ND, Susie, Martin are NWM-poor).

### VPU / CONUS scale

| Setting | Calls per catchment | Stage-2 core-h, CONUS (800k) | VM wall (24 vCPU) |
|---|---|---|---|
| today: screened 500 x 1 | 500 | ~110 | ~5 h |
| all-13 500 x best of 3 | 1,500 | ~350 | ~15 h |
| all-13 2000 x best of 3 | 6,000 | ~1,400 | ~2.5 days |

Plus the Morris screening step disappears. Stage 1 (snow) and data prep still dominate [H: per the
strategy doc]. Disk per run at 2000 x 3 is ~2 GB per 1,000 catchments (mostly `history.csv`, plus resume
checkpoints): at VPU scale keep only best_params and drop checkpoints after success.

### Forcing downloads (not started)
Not needed for the method (B, run 4). If Will wants a drought-transfer acceptance test anyway: AORC for
WY2012-16 on a subset (e.g. the 20 dev basins) is ~2-3 GB forcing + ~0.5 GB NWM + bundles, best done on
the laptop or the new VM, not the Mac (89 GB of the 100 GB cap). The laptop already has 10-yr folders
for 03180500, 10154200, 10321590, 10329500.


## Not determined

- Where the search gain saturates (calibration fit still rising at 6,000 calls).
- Whether all-13 + big search holds at VPU scale and with the distributed C CFE (kernel scoring is
  bit-identical for Schaake CFE, so expected yes).
- Why snowmelt-arid gains are basin-specific; any route for rain-fed arid.
- dPL/dCFE and other formulations: literature only.
- Noise at 2000 x 3 itself (replicates only at 500 x 1).

## Files

Kernel options (all off by default, bit-identical when off; checked on 3 + 1 basins):
`rust/cfe-calib/src/flowmetric.rs` (`flow_metric`, `score_step_hours`, `lowflow_transform`,
`lowflow_weight`, `split_wy`), `prior_weight` in `run.rs`, extra `score` columns (kge_daily, kge_sqrt,
vol_ratio). Scripts: `variant_sweep.py --seed-start`, `year_configs.py --configs/--split`,
`search_matrix.py`, `summarize_improvement.py`, `analyze_yearcfg.py`, `analyze_search.py`,
`analyze_winlen.py`. Mac run folders: `~/cal/variants/b6_* b9_* b10_* b11_*`, `~/cal/variants_confirm/`,
`~/cal/research/` (search matrices, window length, batch scripts and logs).

