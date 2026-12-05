---
layer: 4
name: Coverage
question: What does every catchment the calibration can't serve get?
done_when: Every catchment has parameters, a provenance tag (calibrated / transferred / default) and a confidence.
---

# Layer 4: Coverage and transfer

Covers classification (which catchments are alike), the acceptance rules (which calibrations we trust),
and transfer (what failed, flagged or untested catchments get).

## Threads

| ID | Thread | Status | Next step | Links |
|---|---|---|---|---|
| Q4.1 | Classification v2 (evidence-based) | built | wire into `ngencal classify`, with snow fraction from the prepared forcing (PR #7 has the scripts) | F4.1, F4.2, F4.5, X4.2, D4.1 |
| Q4.2 | Regionalization at VPU scale | open | hold out accepted VPU 06 catchments and score transferred params against their own targets | F4.4, X4.3 |
| Q4.3 | Untested classes: true arid 6.3%, urban 3.1%, lakes 0.7%, barren; karst, glacier, regulated, pothole need data | open | pick one B-gap basin per type, starting with true arid (VPU 15) and urban | F4.3 |
| Q4.4 | Keep target-artefact parameters out of transfer | decide | flag starved / piled-up catchments (cheap, `qc_components.py`) and exclude them as donors (D4.2) | F1.11, D4.2 |
| Q4.5 | Acceptance checks and thresholds | decide | per class or one CONUS bar (D4.3; Friday Q3) | D4.3 |
| Q4.6 | Classifier misses | open | Coal Ck UT and Little Withlacoochee FL (low-yield but fine); Jemez/Susie subtype needs bucket share, not snow fraction alone; West Canyon bad subset | F4.1 |

## Findings

| ID | Finding | Label | Tags | Evidence | Status |
|---|---|---|---|---|---|
| F4.1 | classify_v2 explains more of held-out KGE than the current classifier: η² 0.458 vs 0.396 (sweep), 0.347 vs 0.134 (VPU 06). 638 of VPU 06's 695 "arid" catchments become target-unreliable. | E | T1 · M2 · sweep-42, VPU 06 | `brief_build/followups_2026-12-01/classify_v2/`; `scripts/classify_v2*.py` (PR #7) | current |
| F4.2 | Snow fraction must come from actual daily weather (AORC forcing, r = 0.957 vs CAMELS). 30-year normals miss near-freezing snow (Trinity CA 0.09 vs 0.43). | E | 43 CAMELS basins | same | current |
| F4.3 | 7.6% of CONUS catchments lie in climates no test basin covers, mostly UNEP-arid (6.3%). There is no test basin for urban (3.1%), lake (0.7%) or barren catchments. | E | random 2% of CONUS | `classify_v2/coverage.md` | current |
| F4.4 | Run 5 at Susie Ck: no donor variant beats the catchment's own calibration (best −1.27 vs −0.59). In-basin donors match it at basin scale (0.41–0.42 monthly vs USGS). Cross-basin (non-arid) donors give 4.7–5.4× USGS volume. | E | T1 · Susie | `results/regionalization/summary.md` | current |
| F4.5 | The low-yield cut is at NWM runoff ratio 0.21 (bootstrap 0.16–0.29): median held-out KGE −0.03 below vs 0.69 above. Fitted on the sweep; VPU 06 is the out-of-sample test. | E | T1 · M2 · sweep (1,567 cats) | `classify_v2/evidence.json` | current |

## Experiments

| ID | Experiment | Status | Date | Result |
|---|---|---|---|---|
| X4.1 | Run 5: regionalization at Susie Ck (nearest donors by attributes) | done | 2026-11-28 | F4.4 |
| X4.2 | classify_v2 test vs the current classifier (sweep, VPU 06, CONUS coverage) | done | 2026-12-01 | F4.1, F4.2, F4.3, F4.5 |
| X4.3 | Regionalization at VPU scale (hold out accepted catchments) | planned | | |

## Decisions

| ID | Decision | Status | Who | Date |
|---|---|---|---|---|
| D4.1 | Adopt classify_v2 in ngencal (with its fixes for the misses) | pending | Will | |
| D4.2 | Exclude starved / piled-up catchments as donors for transfer and parameter maps (giant divides are already excluded by D1.5) | pending | Will | |
| D4.3 | Acceptance thresholds: class-specific or one CONUS number, and who sets them (old open questions 6, 9) | pending | advisor (Friday Q3) | |
| D4.4 | Catchments that fail acceptance get regionalized params, tagged transferred or unverified. 12-04: catchments failing target QA are settled by D1.8–D1.10 (calibrated to NWM as is, reported apart, never a donor), so D4.4 is left with acceptance failures | pending | Will | |

## Detail

### Acceptance checks (proposed, thresholds unset; from strategy doc §4)

- Physical: HVT ≥ HVB; late-summer SWE about 0 wherever NWM's is.
- Water balance: P − Q − ET within ~10% of NWM's own residual (NWM closes within 3–7%).
- ET within ±20–25% of NWM.
- Held-out KGE ≥ baseline and ≥ a class threshold.

### Regionalization (proposed; from strategy doc §5)

- Donors are accepted catchments in the same class, nearby, ranked by attribute similarity (soil, veg,
  slope, climate) and distance.
- Options: nearest-donor transfer; attribute-similarity transfer; regression of each parameter on
  attributes (fit on the VPU, leave-one-out test).
- Slivers inherit a neighbour's parameters; their output is too small to matter at the outlet.
- Medium-term: learned parameters (dPL / dCFE, MPR); contact the dCFE group (EGU26-14714).

### Classification (carried verbatim from the strategy doc §2)

#### Cheap diagnostics (all available before any calibration)

| Diagnostic | Source | Used for |
|---|---|---|
| NWM peak SWE (mean of WY peaks) | `fetch_nwm_land.py` [E] | snow regime, stage 1 gate |
| NWM ET / AORC P | land targets + forcing [E] | arid vs humid, ET-term weight |
| NWM runoff ratio (target / P) | `check_targets` [E] | arid / low-runoff, target QA |
| Baseline SWE KGE, melt-out offset | `compare_noah_swe.py` [E] | stage 1 gate |
| Baseline flow KGE components (bias, variability, r) | iteration 0 of `calibrate.py` [E] | which process is off |
| Baseline CFE ET / NWM ET | `compare_noah_swe.py` [E] | ET term needed? |
| Slope, crop fraction, tile-drain proxy | hydrofabric attributes [P] | flat/ag class |

#### Classification v2: evidence-based axes (test version, 2026-12-01)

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

#### Draft classes (superseded by v2, kept for reference) [P]

Thresholds are first guesses. We should tune them on the VPU.

| Class | Rule (draft) | Test-basin example | What differs |
|---|---|---|---|
| Snow-dominated | NWM peak SWE >= 150 mm | Provo UT | stage 1 only if baseline SWE is poor (Provo's baseline SWE KGE is already 0.92) |
| Mixed snow/rain | 50-150 mm | Black R VT | stage 1 likely (VT melts out 18 days early); baseflow emphasis |
| Rain, humid | < 50 mm, ET/P < 0.6 | Sipsey AL, Greenbrier WV, Chehalis WA | no stage 1; routing check if flashy |
| Flat / agricultural | low slope + high crop fraction | Robinson Ck IL | CFE structure may be the limit (41% of gap closed); low-flow term |
| Arid / ephemeral | runoff ratio < ~0.1 or ET/P > 0.85 | Susie Ck NV (10321590) | **Standard approach fails** [E: `results/basins/10321590.json`]: held-out catchment KGE −0.36, and NWM itself is −0.36 vs USGS. Needs its own strategy (TBD) |

#### Reuse screening per class instead of re-screening every catchment [P]

- Screening is expensive and the ranking was stable. satdk was #1 in all six basins, and the top 3 were satdk/maxsmc/refkdt in 4 of 6 [E: `results/basins/summary.md`]. Provo's top 15 held across 3, 6 and 8 Morris trajectories [E: `results/screen_gage-10154200_r8/README.md`].
- Proposal: run Morris on ~3-5 representative basins per class, sampled across the VPU or CONUS. Use the union of the top-ranked parameters as that class's calibration set. Re-screen only when a class's acceptance rate is low.
- With bmi-driver, a Morris screening of one basin is minutes. The Spearman ranking matched ngen exactly (1.000) [E: calibration progress report 2026-11-23]. Per-class screening is therefore cheap; per-catchment screening is not needed.
