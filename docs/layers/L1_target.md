---
layer: 1
name: Target
question: What are we matching, and where can we trust it?
done_when: A frozen target version (T2) and a per-catchment trust flag for all of CONUS.
---

# Layer 1: Target

Per NextGen catchment, the target is NWM Retrospective v3.0 `qSfcLatRunoff + qBucket`, summed over the
NWM reaches (COMIDs) the flowpath was built from (`network.hf_id`). Reaches split between flowpaths are
shared by length. ET and SWE targets come from the 1 km LDASOUT grid by exact polygon overlap. Full
write-up of the 2026-12-02 QC: [`target_qc_findings.md`](../target_qc_findings.md)
(PR #9); QC map: private artifact https://claude.ai/artifact/6zCKb48hGbQkbmpP5Vb5k7.

## Threads

| ID | Thread | Status | Next step | Links |
|---|---|---|---|---|
| Q1.1 | k² map-area correction of flow targets | done | D1.3: keep NWM as is (A), confirm Mon 12-07; k² tracked as an unreported shadow arm (X1.9) | F1.8, X1.5, D1.3 |
| Q1.2 | Orphan NWM reaches (in no NextGen flowpath) | done | absorb into the containing divide only (D1.4); `--orphans` does this; becomes the default when T2 is frozen | F1.5, F1.6, F1.13, D1.4 |
| Q1.3 | Giant cross-border divides | done | own class `giant` (> 1,000 km²): calibrated to the absorbed target, reported apart, not a donor (D1.5) | F1.5, F1.13, D1.5 |
| Q1.4 | Surface runoff piles onto larger channels | done | D1.6 = arm m (F1.14); in ngencal as `--surface m` (part of `--t2`), basin and VPU mode | F1.4, F1.12, X1.3, X1.7, D1.6 |
| Q1.5 | Lake reaches missing local inflow | done | `ngencal --lakes` (part of `--t2`), basin and VPU mode (per block, with `--orphans`); Fulldom only if lake catchments still fail | F1.7, F1.15, X1.6, X1.10, D1.7 |
| Q1.6 | Per-catchment trust flag | done | combine Budyko band (classify_v2), bucket/grid ratio and runoff checks into one QA column | F1.3, F1.4, F4.1, D1.8 |
| Q1.7 | Catchments with only some reaches missing (VPU 09) | done | D1.9: QA-flagged "unreliable" (`check_targets` column `partial`) | F1.16, X5.3 |
| Q1.8 | Slivers and gauge-tag mismatches | done | `check_targets` flags slivers and runoff > P; gauge tags still checked by hand (Chehalis) | F1.9 |
| Q1.9 | Lakes that lose water (outflow < inflow): D1.7 adds nothing, so flowpaths below them run high vs NWM (VPU 09: 85 of 320 lakes, 60 of 985 below-lake flowpaths > 1.1) | open | left as is for now; decide once a basin with such a lake can be calibrated and checked | F1.15 |
| Q1.10 | Near-zero targets: nMAE's normalizer is ~0, so scores run to the hundreds or thousands whatever the fit (found on 09447800 in X0.4) | done | D1.10: below 1 mm/yr QA-flagged "unreliable" (`check_targets` column `low_yield`; the scorecard applies the floor to older target checks too) | F1.18 |

## Findings

| ID | Finding | Label | Tags | Evidence | Status |
|---|---|---|---|---|---|
| F1.1 | `qSfcLatRunoff + qBucket` closes NWM's outlet balance within 1.3% at Provo; `q_lateral` is 16% short and zero on 8 reaches. qBucket is ~94% of inflow there. | E | T1 · Provo | `scripts/compare_nwm.py` (2026-11-23) | current |
| F1.2 | `q_lateral` in the retro zarr is int32 at 0.1 m³/s (qSfc/qBucket at 1e-5): VPU 09 sum 0.77 of qSfc + qBucket, many exact zeros. Never use it. | E | T1 · VPU 09 | target_qc_findings §7 | current |
| F1.3 | The ID crosswalk is sound. Area is within 0.5% of NHDPlus for 90% of catchments (CONUS 1.6% outside 0.8–1.25). 95% drain where NextGen says (69% exactly). The bucket part matches UGDRNOFF over the catchment (median 0.93, Greenbrier and VPU 09). | E | T1 · CONUS, VPU 09, Greenbrier | target_qc_findings §2–3; `results/target_qc/` | current |
| F1.4 | The per-catchment budget fails where surface runoff dominates (Greenbrier 52/58, VT 22/30): NWM routes overland flow on its 250 m grid. Surface depth tracks stream order (VPU 09: 2 mm/yr on 1st-order vs 51 on 4th-order reaches; 32% of reaches get ~0). | E | T1 · six basins, VPU 09 | `results/target_budget/summary.md`; target_qc_findings §3 | current |
| F1.5 | 131,588 orphan reaches (4.7%) carry ≥ 4,114 m³/s (VPU 04 2,192, VPU 17 1,569; 22% of VPU 09 inflow). 108 giant divides (> 1,000 km²) hold 6.4% of the hydrofabric's area, mostly cross-border. | E | T1 · CONUS | target_qc_findings §2, §8 | current |
| F1.6 | Absorbing orphans into the divide that contains them gives the border divides 49–117 mm/yr (from ~0) and moves the VPU 09 25th-percentile accumulation ratio from 0.70 to 0.85. | E | T1 · VPU 09 | target_qc_findings §4 (orphan_fix) | current |
| F1.7 | NWM lake outflow exceeds inflow by 61 m³/s in VPU 09 (not storage). Hypothesis: overland flow enters lake cells directly. 36% of VPU 06's near-zero catchments sit on lake reaches, vs 13% of the rest. | H | T1 · VPU 06, VPU 09 | target_qc_findings §4 | current |
| F1.8 | WRF-Hydro counts each Lambert cell at its nominal area, so NWM channel inflow = k² × land runoff (CONUS 0.952; 33/45 basins within 2% of k²). Paired calibrations: outlet volume vs USGS 0.921 → 0.956, fit unchanged, Greenbrier ET tension unchanged. | E | T1 vs T1+k² · sweep-45 | target_qc_findings §6; `results/target_qc/k2_calibration/pairs.json` | current |
| F1.9 | Sliver catchments mapped to a whole reach are uncalibratable (cat-2863832: 0.01 km², 2,560 mm/yr implied). `check_targets` flags slivers, runoff outside 1/3–3× the basin median, and runoff > P. | E | T1 · Provo | `scripts/fetch_nwm.py` (2026-11-23) | current |
| F1.10 | VPU 09's low score is mostly real low-yield NWM hydrology: 1,416 of 1,936 low-flagged catchments have grid UGDRNOFF below 1/3 of the VPU median; only 50 lose water in the mapping. | E | T1 · M2 · VPU 09 | target_qc_findings §3 | current |
| F1.11 | Calibration absorbs bad surface targets by pushing soil params to bounds: 26% of values near a bound where surface inflow < 0.1× the basin median (16% at 0.5–2×). Those parameters are target artefacts. | E | T1 · M1 · sweep-45 | target_qc_findings §9 | current |
| F1.12 | Option (b), budget-scaled targets, fixes ET but drifts from NWM per catchment (Greenbrier 0.47 → 0.11). Option (a), upstream clusters, fixes ET (1.30 → 1.03) and gives the best cluster-scale flow in budget-failing basins. | E | T1 · 7 basins · run 3 | `results/target_options/summary.md` | current |
| F1.13 | Orphan coverage: all 131,588 orphans have a home. 87,598 (51% of the 4,764 m³/s) sit inside a divide: 365 catchments receive water, at a plausible median of 129 mm/yr (max 1,734), and 99% of it enters NextGen at or below its home. The other 49% sits outside every divide, and 99% of that is Canada's Great Lakes drainage. The drains-into fallback would pile it onto four tiny lake-outlet catchments (St. Marys, St. Clair, Niagara, St. Lawrence; up to 3.5M mm/yr). That fallback is dropped: it's boundary inflow for routing, not a target. 46% of orphan water lands in giant divides. | E | T1 · CONUS | `scripts/orphan_coverage.py`; `results/target_qc/conus/orphan_coverage/`; target_qc_findings §10 | current |
| F1.14 | Clustering only the flagged catchments (X1.7 arm m) keeps parity and fixes the physics. Against per-catchment calibration (c), median nMAE vs NWM: catchment 0.573 vs 0.568, cluster 0.397 vs 0.395, basin sum 0.337 vs 0.339. Basin volume 0.839 → 0.872; ET 1.169 → 1.120 (Greenbrier 1.365 → 1.185; flagged 1.18 → 0.90); params at bounds in starved catchments 25% → 13% (normal level). Cost: the flagged catchments' own fit (median nMAE 0.80 → 0.98; Greenbrier 0.90 → 4.7, normalized by near-zero targets; invisible at cluster and basin scale). Whole clusters (a+c) also cost the unflagged neighbours (Greenbrier 0.61 → 0.74); clusters everywhere (a) cost 23% catchment nMAE; the 50/50 mix (w) keeps parity but leaves ET and bounds as in c. | E | T1 · M4 · run-3 basins × 3 seeds, held-out WY2020-21 | `results/x17/summary.md` (PR #17); `runs/x17/` | current |
| F1.15 | Adding each lake's missing inflow (outflow − inflow − lake-reach inflow, ≥ 0) to the catchments holding its reaches closes most of VPU 09's lake gap: 235 of 320 lakes add 46.4 m³/s; flowpaths (Q > 1 m³/s) outside 0.9–1.1 of NWM streamflow 592 → 267 of 1,636; below lakes, in band 546 → 833 of 985. New overshoots (> 1.1: 18 → 60 below lakes) sit below lakes that lose water, which the rule doesn't subtract. | E | T1+orphans · VPU 09 means | `results/target_qc/vpu09/lake_surplus/check.md` (PR #17) | current |
| F1.16 | Partial targets are rare: 244 of 828,288 CONUS catchments (0.03%) have some, not all, of their NWM reaches missing from the retrospective (median missing share of reach length 1/3); 335 more have all reaches missing (no target). Mostly border and coastal VPUs: 13 (63), 04 (50), 01 (45), 15 (27); VPU 09 has 17. None in B-dev / B-confirm. List: `results/target_qc/conus/partial_catchments.csv` | E | hydrofabric v2.2 crosswalk vs retrospective reach list · CONUS | `results/target_qc/conus/partial_catchments.csv` (PR #17) | current |
| F1.17 | The form-m flag cutoff doesn't change the outcome. Over the 7 X1.7 basins (3 seeds, held-out), cutoffs 0.05×/10×, 0.1×/5× (adopted) and 0.2×/3× give the same cluster nMAE (0.389) and basin-sum nMAE (0.338). Tighter cutoffs flag more and move volume (0.881 → 0.883 → 0.890) and ET (1.144 → 1.120 → 1.068) toward NWM; catchment nMAE is mixed (0.571, 0.573, 0.556: Greenbrier worse, Vermont, Chehalis and Susie Ck better). Keep 0.1×/5×. Also: Sipsey and Provo were rerun with their bundles' template CFE values, which the first X1.7 pass skipped; F1.14's conclusions hold (catchment nMAE c 0.568 / m 0.573; flagged 0.804 / 0.982; basin volume 0.850 / 0.883) | E | T1 · M4 · run-3 basins × 3 seeds, held-out WY2020-21 | `results/x17/summary.md` (PR #17); `runs/x17/` | current |
| F1.18 | Near-zero targets are a few percent of catchments: in B-dev + B-confirm, 1 of 1,955 has a zero 5-year NWM target and 66 more (3.4%) are under 1 mm/yr. A zero target over the calibration window alone also occurs (09447800: 6 catchments), which froze `cfe-calib cluster` until fixed (X0.4) | E | T2 · B-dev + B-confirm target checks | X0.4 logs, benchmac `~/cal/t2run` | current |

## Experiments

| ID | Experiment | Status | Date | Result |
|---|---|---|---|---|
| X1.1 | NWM target construction and outlet balance, Provo | done | 2026-11-23 | F1.1 |
| X1.2 | Per-catchment target budget check, six basins | done | 2026-11-25 | F1.4; `flag_budget` column |
| X1.3 | Run 3: target options (b) budget-scaled vs (a) clusters, 7 basins × 3 seeds | done | 2026-11-26 | F1.12 |
| X1.4 | Target QC: area, topology, orphans, bucket vs grid, accumulation (CONUS, VPU 09, Greenbrier, sweep) | done | 2026-12-02 | F1.3, F1.5, F1.6, F1.10 |
| X1.5 | k² paired calibrations, 45 basins (`k2test-{nwm,k2}-<gage>`) | done | 2026-12-02 | F1.8 |
| X1.6 | Fulldom_hires test of the 250 m-grid and lake hypotheses | planned | | needs D1.7 |
| X1.7 | Grouped calibration of the surface part, 7 run-3 basins × 3 seeds, M4 (nMAE + ET band), held-out years, laptop (`cfe-calib cluster`, PR #17). Arms: c (per catchment, baseline), a (clusters everywhere), a+c (clusters only around flagged catchments: surface depth < 0.1× or > 5× basin median), w (flagged: 50/50 catchment and cluster terms), m (added: only the flagged members get bucket + cluster-surface terms; neighbours stay per catchment). Measures parity (nMAE/KGE vs NWM per catchment, per cluster, outlet) and physics (ET ratio, share of params at bounds in starved catchments). Prediction: a loses catchment parity in Greenbrier/VT, gains ET and bounds; a+c keeps most parity | done | 2026-12-04 | F1.14 |
| X1.9 | k² shadow arm: T1 + k² run next to T1 in each re-baseline; tracked, not reported, to judge whether k² gives a more trustworthy target. First run: arm t2k2m4 in X0.4 (benchmac, 2026-12-04 night) | done | closed 2026-12-05: T2+k2·M4 matches T2·M4 (nMAE 0.54 / 0.54, KGE 0.48 / 0.49, F0.13); no reason to switch; D1.3 confirmed | D1.3, F0.13 |
| X1.10 | Lake inflow rule (D1.7), VPU 09 accumulation check before/after, plus an hourly end-to-end test on three lakes | done | 2026-12-04 | F1.15 |
| X1.11 | Form-m flag cutoff sensitivity: arm m at 0.05×/10× and 0.2×/3× on the X1.7 basins | done | 2026-12-04 | F1.17 |
| X1.12 | CONUS count of partial-target catchments (hydrofabric v2.2 crosswalk vs the retrospective's reach list) | done | 2026-12-04 | F1.16 |
| X1.8 | Orphan coverage check, CONUS (homes, entry point, absorbed depth per home) | done | 2026-12-02 | F1.13 |

## Decisions

| ID | Decision | Status | Who | Date |
|---|---|---|---|---|
| D1.1 | Target uses `qSfcLatRunoff + qBucket`, never `q_lateral` | made | Will | 2026-11-23 |
| D1.2 | Target per NextGen catchment = sum over the NWM catchments inside it (option C) | made | advisor | 2026-11-23 |
| D1.3 | Keep NWM flow as is (A), not k²: the goal is parity with NWM. Confirmed 2026-12-05 after the k² shadow arm changed nothing (X1.9, F0.13) | made | Will | 2026-12-04, confirmed 2026-12-05 |
| D1.4 | Absorb orphan reaches into the containing divide. Inside-divide homes only; orphans outside every divide (Great Lakes drainage) are not added to any target (F1.13) | made | Will | 2026-12-02 |
| D1.5 | Giant cross-border divides (> 1,000 km², 108 in CONUS) are their own class `giant`: calibrated to the orphan-absorbed target, left out of headline scorecard medians (reported apart), never a regionalization donor | made | Will | 2026-12-02 |
| D1.6 | Surface part, form m (X1.7, F1.14): flagged catchments (surface depth < 0.1× or > 5× basin median) are calibrated to their bucket flow plus their cluster's summed surface flow; every other catchment per catchment as before. Settled; revisit only on convincing new evidence | made | Will | 2026-12-04 |
| D1.7 | No Fulldom_hires download now. Lake catchments flagged from RouteLink; each lake's surplus (outflow − inflow) goes to its catchments in T2. Download only if X1.7 or the lake catchments still fail | made | Will | 2026-12-04 |
| D1.8 | Budget check is a diagnostic, not an exclusion rule (it fails healthy humid catchments); the Budyko band marks "target-unreliable". Defined for parity: unreliable catchments are still calibrated to NWM as is, reported apart, never a donor (like `giant`) | made | Will | 2026-12-04 |
| D1.9 | Partial targets (Q1.7) are "unreliable" as in D1.8: calibrated to NWM as it is, reported apart, never a donor. Not rescaled (that would break D1.3's parity) and not excluded | made | Will | 2026-12-04 |
| D1.10 | Near-zero targets (Q1.10): mean target runoff below 1 mm/yr is "unreliable" as in D1.8 (calibrated, reported apart, never a donor) | made | Will | 2026-12-04 |

## Detail

### Target QA as implemented (carried from the strategy doc, §1 notes)

- `fetch_nwm.py check_targets` flags runoff depth outside 1/3–3× the basin median, runoff > precipitation
  and missing targets. It caught the Provo sliver (cat-2863832) and the low Sipsey target (cat-486443).
- `scripts/check_budget.py` adds `flag_budget` (P − ET − Q more than 10 points of P from the basin's). It
  predicts held-out skill in all six basins but fails 90% of Greenbrier, so it isn't an exclusion rule (D1.8).
- Gauge tags must still be checked by hand (Chehalis: the hydrofabric's 12020000 tag is really 12020525).
  A CONUS run needs an automated check.
- Lakes: `qSfcLatRunoff + qBucket` is a land flux before routing, so a lake inside a catchment should not
  break the target in principle [P]. F1.7 suggests NWM may route some overland flow straight into lake
  cells, which would leave lake catchments' targets too dry [H].

### What the QC means for calibration (target_qc_findings §5)

- The ID mapping is sound for the bucket part and for area. The two real problems are NWM water with no
  NextGen home (orphans, giant divides; regional, predictable per VPU from `conus/by_vpu.csv`), and surface
  runoff landing on reaches by terrain routing, which makes per-catchment surface targets noisy.
- VPUs 13, 09, 17 and 04 need the orphan fix before they are run.
- The k² choice: dividing flow targets by k² at the catchment centroid gives targets consistent with NWM's
  own land model (and with its ET/SWE targets). Keeping them as is emulates NWM streamflow. Either way,
  report that NWM's lateral inflow under-counts its land runoff by 0–7% depending on latitude.
