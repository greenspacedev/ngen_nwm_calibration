---
layer: 2
name: Model capability
question: Where can NGIAB's Noah-OWP + CFE reproduce a trusted target at all?
done_when: A ceiling estimate per class, with every structural limit written up (and raised upstream where it is a model issue).
---

# Layer 2: Model capability

The model chain is NGIAB's: Noah-OWP-Modular in PET mode (snow + PET), then CFE (runoff, actual ET),
then t-route. This layer separates "the model can't" from "the calibration didn't find it".

## Threads

| ID | Thread | Status | Next step | Links |
|---|---|---|---|---|
| Q2.1 | Ceiling per class (skill-loss breakdown) | done | X2.8 card in (F2.12): structure dominates (68% of the held-out nMAE gap), transfer 25% (≈31% arid), search 7%. Next: aim G3 at structure (Q2.10 spikes, F2.10 recessions) and at transfer in arid basins, not at the optimizer | X2.8, F2.12 |
| Q2.2 | Rain-fed low-yield: CFE runoff too linear | open | ceiling test; small SAC-SMA pilot if the structure gap dominates | F2.5, F2.6, F2.8, X2.5, D2.2 |
| Q2.3 | Snowmelt-arid: no bucket memory | open | ceiling test; all 13 params already rescue some (Jemez, Big Ck) | F2.4, F3.12, X2.4, X2.6 |
| Q2.4 | Low flows (log NSE 0.19 in rain basins) | open | measure the low-flow structure gap in the ceiling run | F0.3, F3.7 |
| Q2.5 | ET vs flow tension | open | mostly targets (F1.4) plus k² (F1.8); the residual is per catchment (F3.11) | F2.3, F1.4, F3.11 |
| Q2.6 | PET mode as the production configuration | decide | team decision (D2.1) | F2.1, D2.1 |
| Q2.7 | Snow timing: Vermont melts out ~10 days early after stage 1 | open | forcing or Noah structure; low priority | F2.2 |
| Q2.8 | Alternative runoff structures (Xinanjiang, SAC-SMA) | built | Xinanjiang in Python CFE only (not the Rust kernel); scope is D2.2 | F2.4, X2.4, X2.6, D2.2 |
| Q2.9 | Known model quirks | done | documented; HVT ≥ HVB enforced; GW-init quirk replicated with a fix flag | F2.7, D2.3 |
| Q2.10 | Spikiness: CFE turns intense rain into short spikes NWM doesn't make. Jemez (arid) is the clearest case; humid summers too (Potts Ck, Little Tennessee, Little Withlacoochee). James (12-04): same rain, why is WRF-Hydro smooth, with no smoothing bucket he knows of? Gus: below the Jemez gauge it's a real river | running | Jemez diagnosis (VM run jemez-diag-08324000, `brief_build/jemez_spiky/`, no summary yet): split target and sim into surface vs bucket per event; check where NWM's infiltration-excess goes (Noah-MP runoff + terrain-routing re-infiltration) vs CFE's Schaake | F2.4, F2.11, F3.21 |
| Q2.11 | Snow elevation bands (Snow-17 "snow levels", usually 3): staggered melt timing | planned | Iman's track after his January ET paper: snow-basin subset, ping-pong NOM-CFE, then SAC-SMA + Snow-17 made equivalent, then bands on. Fits our low snowmelt humps (Mammoth, Pecos, F3.21) and Vermont melt timing (Q2.7). Could also be added to NOM | F2.2, F3.21, D2.2 |

## Findings

| ID | Finding | Label | Tags | Evidence | Status |
|---|---|---|---|---|---|
| F2.1 | NGIAB runs Noah in PET mode (stomatal_resistance_option 4, evap_srfc_resistance_option 5). Six Noah params are exactly inert: MP, VCMX25, RSURF_EXP, DKSAT, REFKDT, SLOPE. CFE computes actual ET from Noah's PET. | E | T1 · Provo | `results/screen_gage-10154200_r8/` (2026-11-23) | current |
| F2.2 | Uncalibrated Noah SWE already matches NWM (peak within 8%; Provo KGE 0.92); Vermont melts out ~18 days early. Stage 1 raises VT SWE KGE 0.71 → 0.90, still ~10 days early. | E | six basins | `results/noah_swe/summary.md`, `results/two_stage/summary.md` | current |
| F2.3 | Total model ET runs ~25% high at Greenbrier: NWM's ET includes canopy evaporation and sublimation that Noah removes before CFE. Most of the ET-vs-flow trade-off is targets failing the budget (F1.4), not CFE structure. | E | T1 · Greenbrier, six basins | `results/two_stage/summary.md`, `results/target_budget/summary.md` | current |
| F2.4 | Snowmelt-arid (Susie, Martin Ck): NWM's target is 63–91% qBucket, a smooth melt pulse; CFE-Schaake makes ~92% direct runoff in storm spikes. Xinanjiang removes the spikes but CFE's subsurface runs dry in drought. | E | T1 · Susie, Martin, Cave Ck · run 7 | `results/arid_mechanism/summary.md` | current |
| F2.5 | Rain-fed arid: CFE's year-to-year runoff ratio is too flat. A per-water-year volume term (E1, w = 2) matches calibration-year volumes, but held-out years still miss. Only White Rock KS improved. | E | T1 · arid dev basins | branch `arid-wyvol` (archived); recap 2026-11-30 | current |
| F2.6 | In arid basins CFE can't fit the driest year even when calibrated on it (median in-sample KGE −1.2); blind years drier than every calibration year are the worst case. | E | T1 · 13 basins | `docs/calibration_improvement_research.md` §A | current |
| F2.7 | Model quirks: HVT < HVB grows perpetual snow (2 of 225 catchments); Noah TBOT is hard-coded to 263 K under OPT_TBOT=2; `set_value("max_gw_storage")` doesn't rescale initial GW storage. Noah's BMI ACSNOM is melt per step. | E | | `results/noah_swe/summary.md`; recap 2026-11-23 | current |
| F2.8 | Held-out skill tracks wetness: held-out KGE vs log(NWM runoff ratio) r = 0.82 across the sweep, within classes too. | E | T1 · M1 · sweep-36 | `improvement_2026-11-30/README.md` | current |
| F2.9 | Susie Ck (arid) fails the standard approach: held-out catchment KGE −0.36. Neither a 10-yr record (−1.49) nor any objective tried gives positive held-out KGE. | E | T1 · Susie | `results/basins/10321590.json`, `results/arid_objectives/`, `results/long_record/` | current |
| F2.10 | Calibrated CFE (M2) drains too fast after peaks in humid basins: daily recession rate (days 2–8) CFE/NWM median 1.48, faster in 20 of 30 humid basins and slower in 1; peak timing matches (t50 diff 0 d). Points at the lateral/groundwater drainage (Kn, Klf, Cgw, expon): mostly the objective: the nMAE objective brings it to 0.93 (M3) / 0.89 (M4) on B-dev (F3.21). Hourly recessions are not usable: NWM unrouted inflow halves within 1 h (surface pulse). | E | T1 · M2 · sweep-44, basin sums | `brief_build/recession/summary.md` (outside the repo) | current |
| F2.11 | The M2 humid hourly figure shows CFE spikes in summer storms where the NWM target has little or no response (Potts Ck Jul–Aug 2021, Little Tennessee Jul–Aug 2020), while winter peaks match in timing and fall short in size. Spikes are not only an arid problem. | E | T1 · M2 · 5 humid basins | `~/Desktop/hourly_nwm_vs_nextgen/hourly_humid.png` | current |
| F2.12 | Ceiling split (X2.8), held-out WY2020–21 nMAE vs T2, median over 858 QA-passing B-dev catchments (24 basins): M4 0.543 = structure 0.458 (oracle C1o on its own years; 68% of the summed gaps) + transfer 0.077 (C1 ceiling − oracle; 25%) + search 0.019 (M4 − ceiling; 7%). By class, structure: rain 0.49, arid rain-fed 0.63, arid snowmelt 0.81, snow 0.28, mixed 0.28; transfer share is largest in arid (31%) and smallest in rain (15%). Log NSE M4 / ceiling / oracle 0.17 / 0.29 / 0.52. M4 beats the ceiling held-out by > 0.02 in 21% of catchments (ceiling overfits WY2018–19). Caveats: C1o refits Noah snow (stage 1) on WY2020–21 too, so snow-basin structure and transfer include the snow refit; the oracle's objective has volume/ET bands, so negative transfer gaps are possible (not yet counted) | E | T2 · M4/C1/C1o · B-dev | `results/x28_ceiling/card.md`, `card.csv`, `per_catchment.csv` (benchmac `~/cal/x28/`, commit 41f35ea) | current |
| F2.13 | Where M4's held-out storm error comes from (T2, 44 basins, 1,651 QA-passing catchments, WY2020–21, X0.7 mask). (1) Volume: M4 is 8.8% low overall, almost all of it on event hours (−10.6% of total vs base-flow hours +2.1%); 42% of non-arid catchments end below −9.5% in the calibration years, against M2's 16%. M2, with the same model, matches event volume (−2%): the shortfall is the objective (MAE favours the median; the ±10% band is soft), not the structure. (2) Timing: no offset (best lag 0 h within ±12 h; shifting gains ~1%); mixed snow/rain runs ~7 h early. Smoothing to 72 h removes only ~25% of event nMAE (0.76 → 0.58 non-arid). (3) Storm volumes, one storm = a run of ≥ 12 event hours: in non-arid basins CFE tracks storm-to-storm volume (log r 0.94, slope 0.97; big storms at 0.89 of NWM under M4, 1.02 under M2). In arid basins Schaake fails: log r 0.63, big storms at 0.34 of NWM, small at 1.41. M4 hydrographs are muted (flashiness ratio 0.68 non-arid). Leads to: structure work aims at arid runoff generation (X2.9); for non-arid basins, a stiffer volume band (X3.20) | E | T2 · M2/M4 · B-dev + B-confirm | `results/storm_diag/` (voldec.py, evshape.py, events.py on the X0.7 series) | current |
| F2.14 | Arid transfer gap vs climate (X2.8 B-dev catchments, NWM target and AORC in the t2m4 bundles): the held-out years WY2020–21 are drier than the calibration years in arid basins (precipitation ratio, median: rain-fed 0.85, snowmelt 0.69, arid-like 0.78; non-arid 0.82–1.00), and NWM's runoff ratio moves much more (0.29× to 4.1× per basin; rain-fed median 0.77, snowmelt 0.51), at tiny ratios (calibration-year runoff ratio 0.3–11%). Within classes, the transfer gap tracks the runoff-ratio change only weakly (Spearman 0.19 arid, 0.26 non-arid). Reading [H]: arid 'transfer' is mostly the same nonlinearity as the structure gap (F2.13, E1: CFE's runoff ratio is too stable from year to year), so the structural fix (X2.9) is also the transfer fix; a robust multi-year objective is the method-side alternative | E/H | T2 · M4 · B-dev | `results/storm_diag/arid_transfer_climate.py` on the X2.8 card (benchmac `~/cal/x28/card/per_catchment.csv`) | current |
| F2.15 | Xinanjiang vs Schaake under M4 (X2.9), 24 B-dev basins, held-out, paired basin-median diff vs Schaake: nMAE −0.020 [−0.037, −0.007] (seed noise −0.001); rain −0.011, snow −0.007, mixed −0.009, arid −0.050; KGE −0.008 overall but −0.20 in arid; most of the gain is on base-flow hours (−0.023). Mechanism: Xinanjiang removes NWM's short storm spikes (event-hour flashiness 0.66 → 0.17) and delays and flattens peaks; nMAE rewards the smoothing. Arid big-storm volume gets worse (rain-fed 0.44 → 0.33 of NWM), the opposite of the prediction. Not recommended as default: nMAE alone can be gamed by smoothing, so keep a flashiness / peak check next to it | E | T2 · M4 · B-dev, kernel only (form m off where components weren't on the laptop, both arms) | `results/x29_xinanjiang/summary.md` | current |
| F2.16 | Calibrated GIUH time scale (X2.10), 24 B-dev basins, real form m, held-out paired basin-median diff vs M4r: nMAE −0.000 [−0.009, +0.002] (seed noise −0.001); rain −0.008 [−0.016, +0.001], mixed +0.009, snow +0.002, arid −0.006; event-hour nMAE −0.001. Fitted scale bimodal over [0.25, 4] (48% < 0.5, 29% > 2, 13% pegged): not identifiable against Kn / surface fraction. Every T2 catchment has the same GIUH [0.55, 0.25, 0.2]. With F2.15 and F3.28: storm shape under M4 is set by the objective, not the GIUH or runoff scheme | E | T2 · M4 · B-dev, kernel only, benchmac | `results/x210_giuh/summary.md` | current |

## Experiments

| ID | Experiment | Status | Date | Result |
|---|---|---|---|---|
| X2.1 | Noah SWE baseline vs NWM, six basins | done | 2026-11-24 | F2.2 |
| X2.2 | Stage 2c: PET multiplier on Greenbrier (held-out 0.577 → 0.628, ET unchanged) | done | 2026-11-24 | F2.3 |
| X2.3 | Stage 2d: total-ET objective on Greenbrier (ET 1.32 → 1.23, flow 0.628 → 0.572) | done | 2026-11-25 | F2.3 |
| X2.4 | Run 7: arid mechanism, Xinanjiang pilot, component objective, calibration windows | done | 2026-11-28 | F2.4 |
| X2.5 | E1: per-water-year volume term in the kernel | done | 2026-11-30 | F2.5 |
| X2.6 | E2: Xinanjiang on the Mac (arid dev basins) | done | 2026-11-30 | no fix (improvement research route 11) |
| X2.7 | Susie Ck arid test basin | done | 2026-11-25 | F2.9 |
| X2.8 | Ceiling study on B-dev with T2: C1 (M4's objective, 2000 iterations × 5 seeds, widened ranges) and C1o (the same, calibrated on WY2020-21); card from `scripts/ceiling_card.py`. `scripts/mac/x28_ceiling.sh` (2.4 h on benchmac, not the ~10 h estimated). Card fixes from the student review (review-x28) shipped before the run | done | 2026-12-05 | F2.12; gate G2 |
| X2.9 | Xinanjiang partitioning in the Rust kernel (port from CFE a349a95, differential test vs the C reference), then Schaake vs Xinanjiang under M4 on the 24 B-dev basins, kernel only. Decision rule: adopt for a class if held-out nMAE beats Schaake beyond the seed noise and KGE drops ≤ 0.02 | done | 2026-12-05 done, F2.15: passes the rule in rain/snow, fails in arid; not adopted (D2.5) (the gain comes from smoothing out storm spikes). Port merged (bit for bit with C) | Q2.8, D2.2, F2.4, F2.13, F2.15 |
| X2.10 | Calibrated GIUH time scale: `giuh_scale` in [0.25, 4] (log) stretches the GIUH time axis, volume kept, 1.0 = C CFE bit for bit (`rust/cfe-core/src/giuh.rs`). Arms M4r vs M4 + giuh_scale (G), 24 B-dev basins, real form m, 3 seeds (+ M4r seeds 4–6), kernel only. From F2.13 (muted storm hydrographs, flashiness 0.68). Note: every T2 bundle catchment has the same GIUH [0.55, 0.25, 0.2]. Adopt for a class if held-out nMAE beats M4r beyond the seed noise and base-flow-hour nMAE isn't worse | decide | 2026-12-05 done, F2.16: no gain beyond seed noise in any class, scale poorly identified (bimodal); not adopted. Ran on benchmac (`~/cal/x210`; kernel by student run x210-giuh-scale, runner + run by the main session after the student account hit its limit). M4r on the Mac reproduces t2m4 seed 1 exactly | F2.13, F2.16 |

## Decisions

| ID | Decision | Status | Who | Date |
|---|---|---|---|---|
| D2.1 | Production runs Noah in PET mode (NGIAB default), or with options closer to NWM's Noah-MP | pending | team | |
| D2.2 | Alternative runoff structure (SAC-SMA, Xinanjiang) in scope where CFE can't match NWM. 12-04: James proposed Iman try SAC-SMA + Snow-17 on snow basins (Q2.11); ask James whether that covers it or Will also runs SAC-SMA on arid basins | pending | James | |
| D2.3 | Constrain HVT ≥ HVB in stage 1 (`above_table = "HVB"`) | made | Will | 2026-11-24 |
| D2.4 | Arid strategy (old open question 8): document the limit, change structure, or fallback/regionalize | pending | advisor | |
| D2.5 | Runoff scheme (X2.9, Will 2026-12-05): Schaake stays the default; Xinanjiang remains available in the kernel (`surface_water_partitioning_scheme` in the .ini). Its nMAE gain came from flattening storm peaks (fails D0.9) and arid KGE fell 0.20 | decided | Will | F2.15, D0.9 |

## Detail

### Ceiling card (Q2.1, X2.8)

Question: of the held-out error M4 leaves against the T2 target, how much is the model, how much is
changing years, and how much is our search? Per catchment, held-out (WY2020-21) nMAE splits into three
gaps that add up to M4's score:

| Gap | Measured as | Reading |
|---|---|---|
| structure | oracle (C1o, calibrated on WY2020-21) scored on WY2020-21 | CFE + Noah can't do better even with the answer in hand: model structure, or forcing vs target |
| transfer | ceiling (C1, calibrated on WY2018-19) on WY2020-21, minus structure | best-found parameters don't carry to other years (overfit, or non-stationary behaviour) |
| search | M4 on WY2020-21 minus ceiling | lighter search and narrower ranges leave skill behind (L3's job) |

- Arms: C1 = M4's objective (nMAE + ±10% volume band + ±10% ET band) with 2000 iterations × 5 seeds and
  widened ranges (b to 20, maxsmc to 0.8, refkdt 0.05-10, max_gw_storage to 1, expon to 10, Cgw 1e-7-0.1,
  wltsmc 0.005-0.15, alpha_fc 0.05-0.95, satdk 1e-8-1e-3), T2 targets, form m. C1o is C1 with the windows
  swapped. M4 is X0.4's t2m4 arm. Methods `ngencal/methods/C1.toml`, `C1o.toml`.
- Reported by basin class (rain, snow, mixed, arid, ...): median of each gap and each gap's share of the
  summed total; the same split for 1 - KGE; low flows as log NSE for M4 / ceiling / oracle (Q2.4); the
  share of ceiling parameters at a C1 bound (if high, the ranges still bind and the structure gap is an
  upper bound).
- QA-flagged catchments (D1.8-D1.10) and giant divides are left out, as in the scorecard.
- Readings that drive the next step: a large structure gap in a class points to Q2.2 / Q2.3 / D2.2
  (structure); a large transfer gap to regularisation or longer calibration windows (L3); a large search gap
  to L3's optimizer work (G3). A negative search gap (M4 beats the ceiling held-out) means the ceiling overfits
  WY2018-19; the card counts these.

### Arid strategy: what has been tried (old open question 8)

Ruled out [E]: alternative objectives (run 2: no positive held-out KGE), a longer record (run 4: 10 years
makes held-out worse), regionalization from non-arid donors (run 5: ~5× volume), per-catchment
basin-scale acceptance (run 6: beats NWM only in drought years), a component objective and calibration
windows (run 7), a per-water-year volume term (E1), Xinanjiang (E2). Partly works: all 13 parameters
rescue some snowmelt-arid basins (Jemez, Big Ck; group −0.66 → −0.20). Not tried: SAC-SMA in place of CFE,
or basin-scale calibration against the gauge. Decide before VPU 16, which is largely arid.

### Weak basins (old open question 6)

Vermont (0.57) and Illinois (41% of the gap closed): is a lower acceptance bar OK, or is CFE structure
(no tile drainage, simple GW bucket) something to raise upstream? Feeds D4.3.
