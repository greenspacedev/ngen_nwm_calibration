# X0.7: base-flow vs event scoring of M2 and M4 (Q0.10)

Status: done on all 44 basins of B-dev + B-confirm (1,651 QA-passing catchments). Tags: `[T2 · M2 · B-dev+B-confirm]`,
`[T2 · M4 · B-dev+B-confirm]`, uncalibrated `[T2 · B-dev+B-confirm]`. Held-out WY2020–21; the calibration window is the
second table in `baseflow_tables.md`. Every arm is scored on the t2m4 bundle. The 19 bundles rebuilt on the Mac
reproduce the original t2m4 scores exactly (checked on the Mac before the sync).

An earlier version of this page covered 25 basins and over-weighted the arid ones. Two of its readings change with
the full set: the per-hour gain on base-flow hours is no longer larger than on event hours in whole-window units, and
the humid-vs-snow question now has an answer.

## What it shows

1. **Per hour, M4 removes about the same absolute error on base-flow hours as on event hours, but a much larger share
   of the base-flow error.** Errors here are in units of the whole-window mean NWM flow.
   - Base-flow hours: nMAE 0.41 → 0.25 (−39% of M2's base-flow error), paired −0.103 [−0.151, −0.084].
   - Event hours: nMAE 1.10 → 0.96 (−13%), paired −0.110 [−0.133, −0.078].
   - Measured against each subset's own mean flow, the base-flow gain is five times the event gain: −0.332 vs −0.062.
2. **The gain splits half and half between base-flow and event hours.** The window nMAE splits exactly into a
   base-flow part and an event part (contrib). Of the catchment-mean change (−0.210), 50% is on base-flow hours
   (−0.104) and 50% on event hours (−0.106). By basin medians: −0.052 vs −0.049. The split depends on how many hours
   the mask flags: 27% of the gain is on base flow with BFImax 0.5 (35% of hours flagged), 68% with threshold 0.8 (70%
   flagged). The per-hour result (1) is the same in every mask variant.
3. **On event hours, M4 is better by nMAE but slightly worse by KGE, and it under-delivers storm volume.**
   - Event-hour KGE: −0.043 [−0.096, −0.022].
   - Event-hour volume bias (share of window volume): −0.11 for M4 vs −0.02 for M2. This matches the lower α and β in F0.13.
   - On base-flow hours, M4's bias is +0.02 vs −0.01 for M2.
4. **Recessions are where M2 fails, and M4 fixes most of it.**
   - Over each basin's longest base-flow period, catchment-median nMAE is 0.98 (M2) vs 0.52 (M4), paired −0.356
     [−0.445, −0.185].
   - On the basin-sum target it is 0.74 vs 0.34, and M4 is lower in 37 of 44 basins.
   - M2's volume bias over that period is about −0.39 in both humid and snow basins (`humid_vs_snow.json`): it
     delivers only ~60% of the recession flow. The figure shows its CFE draining to near zero between storms.
5. **Humid vs snow: holds for M2; M4 mostly closes the gap.** Unit is the basin: per basin the median over its
   catchments, humid = rain + mixed snow/rain (21 basins), snow = 9 basins. The 90% CI comes from resampling basins
   within each class.

   | longest-period nMAE, held-out | humid (21) | snow (9) | humid − snow [90% CI] |
   |---|---|---|---|
   | M2, catchment median | 0.99 | 0.57 | +0.41 [+0.09, +0.68] |
   | M2, basin-sum target | 0.78 | 0.26 | +0.52 [+0.20, +0.75] |
   | M4, catchment median | 0.44 | 0.36 | +0.08 [−0.08, +0.29] |
   | M4, basin-sum target | 0.34 | 0.24 | +0.10 [−0.02, +0.26] |

   Over all base-flow hours (not only the longest period), M4 is equal in the two groups (nMAE·sub 0.46 vs 0.45). The
   periods differ in kind: the median longest period is 912 h in rain basins but 4,114 h in snow basins, where it is
   the long winter recession that both arms follow closely (figure, 10154200). Rain basins also gain the most from M4
   on recessions (−0.432 [−0.601, −0.322] vs snow −0.129 [−0.230, −0.000]).

**Card verdict: partly holds.**
- **Holds:**
  - Most of the per-hour *relative* gain is on base flow, and that is why log NSE moved (base-flow KGE −1.05 → −0.29).
  - Recession error is larger in humid than snow basins under M2, with a CI that excludes 0.
- **Doesn't hold:**
  - "Most of the nMAE gain" is half, and the exact share depends on the mask.
  - Event hours are not "about equal or slightly worse": nMAE improves by about as much as on base flow, while KGE
    (−0.04) and storm volume get slightly worse.
  - Under M4 the humid-vs-snow gap is no longer clear (CI includes 0).

## Held-out tables (main mask: BFImax 0.8, threshold 0.9)

From `baseflow_tables.md` / `baseflow.json`, 1,651 QA-passing catchments, medians over catchments.

| arm | hours flagged | nMAE | contrib bf | contrib ev | nMAE·win bf | nMAE·win ev | nMAE·sub bf | nMAE·sub ev | KGE bf | KGE ev | bias bf | bias ev | nMAE longest | longest, basin sum |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| M2 (t2m2) | 56% | 0.72 | 0.22 | 0.45 | 0.41 | 1.10 | 0.99 | 0.65 | −1.05 | 0.49 | −0.01 | −0.02 | 0.98 | 0.74 |
| M4 (t2m4) | 56% | 0.54 | 0.14 | 0.38 | 0.25 | 0.96 | 0.59 | 0.54 | −0.29 | 0.45 | +0.02 | −0.11 | 0.52 | 0.34 |
| uncalibrated | 56% | 1.37 | 0.50 | 0.84 | 0.95 | 2.26 | 1.83 | 1.25 | −11.81 | −1.10 | +0.04 | +0.06 | 1.46 | 1.34 |

Paired M4 − M2 (per catchment → basin median → median over 44 basins; basin-block bootstrap 90% CI; for nMAE,
negative means M4 is better):

| metric | M4 − M2 |
|---|---|
| nMAE (window) | −0.105 [−0.138, −0.088] |
| contrib bf / ev | −0.052 [−0.079, −0.036] / −0.049 [−0.056, −0.035] |
| nMAE·win bf / ev | −0.103 [−0.151, −0.084] / −0.110 [−0.133, −0.078] |
| nMAE·sub bf / ev | −0.332 [−0.427, −0.219] / −0.062 [−0.079, −0.049] |
| KGE bf / ev | +0.426 [+0.265, +1.157] / −0.043 [−0.096, −0.022] |
| nMAE longest period | −0.356 [−0.445, −0.185] |

### By class

Medians per class (M2 → M4). "longest" is the catchment-median nMAE over the basin's longest base-flow period.

| class | basins | hours flagged | nMAE·win bf | nMAE·win ev | KGE ev | longest |
|---|---|---|---|---|---|---|
| arid (rain-fed) | 9 | 50% | 0.63 → 0.34 | 2.30 → 2.14 | −0.01 → 0.02 | 1.36 → 1.22 |
| arid (snowmelt) | 4 | 55% | 0.76 → 0.65 | 1.21 → 1.19 | −0.22 → −0.18 | 1.00 → 0.88 |
| arid-like | 1 | 62% | 0.69 → 0.34 | 1.27 → 0.79 | −0.25 → −0.33 | 0.96 → 0.37 |
| mixed snow/rain | 5 | 51% | 0.33 → 0.20 | 0.78 → 0.63 | 0.42 → 0.45 | 0.42 → 0.27 |
| rain | 16 | 53% | 0.39 → 0.21 | 0.92 → 0.75 | 0.66 → 0.56 | 0.99 → 0.47 |
| snow | 9 | 66% | 0.28 → 0.20 | 0.95 → 0.79 | 0.59 → 0.59 | 0.57 → 0.35 |

Paired M4 − M2 by class (basin median, 90% CI; classes with 1 basin have no CI):

| class | basins | nMAE | contrib bf | contrib ev | nMAE·win bf | nMAE·win ev | KGE ev | longest |
|---|---|---|---|---|---|---|---|---|
| arid (rain-fed) | 9 | −0.119 [−0.144, −0.045] | −0.052 [−0.156, −0.016] | −0.025 [−0.092, +0.024] | −0.105 [−0.278, −0.087] | −0.055 [−0.177, +0.056] | −0.116 [−0.170, +0.077] | −0.688 [−1.404, −0.029] |
| arid (snowmelt) | 4 | −0.487 [−0.829, −0.195] | −0.273 [−0.536, −0.085] | −0.103 [−0.189, −0.014] | −0.393 [−0.818, −0.167] | −0.698 [−1.112, −0.215] | +0.198 [−0.015, +1.012] | −0.568 [−0.844, −0.237] |
| arid-like | 1 | −0.411 | −0.191 | −0.172 | −0.304 | −0.471 | −0.098 | −0.450 |
| mixed snow/rain | 5 | −0.101 [−0.143, −0.040] | −0.032 [−0.045, −0.027] | −0.064 [−0.089, −0.014] | −0.093 [−0.115, −0.047] | −0.118 [−0.157, −0.039] | −0.042 [−0.178, +0.199] | −0.140 [−1.162, −0.134] |
| rain | 16 | −0.132 [−0.179, −0.096] | −0.075 [−0.111, −0.037] | −0.053 [−0.057, −0.042] | −0.145 [−0.196, −0.073] | −0.119 [−0.139, −0.080] | −0.111 [−0.162, −0.041] | −0.432 [−0.601, −0.322] |
| snow | 9 | −0.044 [−0.097, −0.029] | −0.023 [−0.066, −0.019] | −0.027 [−0.049, −0.009] | −0.051 [−0.097, −0.032] | −0.083 [−0.133, −0.017] | −0.039 [−0.054, −0.002] | −0.129 [−0.230, −0.000] |

Event-hour KGE gets worse with M4 in rain (−0.11) and snow (−0.04) basins with CIs below 0; nMAE improves in every class.

### Mask sensitivity (held-out, M4 − M2)

| mask | hours flagged | Δ nMAE·win bf | Δ nMAE·win ev | Δ KGE ev | share of Δ nMAE on bf hours |
|---|---|---|---|---|---|
| main: BFImax 0.8, threshold 0.9, a = q0.9 | 56% | −0.103 [−0.151, −0.084] | −0.110 [−0.133, −0.078] | −0.043 [−0.096, −0.022] | 50% |
| BFImax 0.5 | 35% | −0.109 [−0.130, −0.086] | −0.108 [−0.130, −0.088] | −0.040 [−0.081, −0.017] | 27% |
| threshold 0.8 | 70% | −0.104 [−0.145, −0.086] | −0.103 [−0.142, −0.065] | −0.055 [−0.116, −0.046] | 68% |
| a = median rate | 50% | −0.116 [−0.170, −0.100] | −0.096 [−0.125, −0.066] | −0.047 [−0.068, −0.024] | 46% |
| exact NWM split (qBucket share) | – | – | – | – | skipped: not in the bundle |

**Exact NWM split: skipped.** The bundle's `series.f64` holds only the summed target (qSfcLatRunoff + qBucket), NWM ET
and precipitation per catchment. qBucket is not kept separately. The only per-reach qBucket on the laptop is in older T1
NWM extracts for 9 gages (`data/nwm/gage-<id>/nwm_chrtout_*.nc`). That is not the T2 target, which adds orphan reaches
and lake surplus, so it was not used. Doing this properly means `make_bundle.py` / `fetch_nwm.py` writing the
qBucket part of each catchment's target as a fourth series. That is a change to the target pipeline and outside this
task.

**Calibration window (WY2018–19):** the same picture.
- nMAE·win bf 0.33 → 0.19, ev 0.93 → 0.74.
- Base-flow hours carry 52% of the catchment-mean change.
- Event-hour KGE 0.73 → 0.58: paired −0.092 [−0.140, −0.074], a larger drop than held-out.

![hydrographs](hydrographs_wy2021.png)

*Figure: basin-sum hourly flow, held-out WY2021, log scale; base-flow-dominant hours of the basin-sum mask shaded.*
- *03180500 (rain): M2's recessions drain to near zero; M4 holds base flow.*
- *01052500 (mixed): the NWM target is almost pure bucket flow, and the mask calls its slow winter rise "event"
  (see caveats).*
- *10154200 (snow): the longest base-flow period is the winter recession, followed closely by both arms; the error is
  in the melt peak.*
- *06344600 (arid): the target is a smooth bucket decline; both arms add surface-runoff spikes the target doesn't have.*

## Definitions

- **Base-flow-dominant hour:** Eckhardt (2005) filtered base flow ≥ 0.9 × total, computed on the catchment's own NWM
  target. The Eckhardt filter is a two-parameter recursive digital filter. It splits a hydrograph into a slow component
  (base flow) and a fast one, using a recession constant *a* and the maximum base-flow index BFImax.
- **nMAE·win vs nMAE·sub:** the same mean absolute error over the subset's hours, divided either by the window's mean
  NWM flow (headline, comparable across subsets) or by the subset's own mean. Base-flow hours have a lower mean flow,
  so nMAE·sub is larger there.
- **contrib:** Σ over the subset of |sim − NWM| / Σ over the window of NWM. The base-flow and event parts add up to the window
  nMAE, so this is the only split of "the gain" that adds up. Checked to 3e-11.
- **Longest period:** the basin's longest contiguous run of base-flow-dominant hours in the window, found on the
  basin-sum target with its own mask. Median length is 2,370 h held-out (`basin_longest.csv`).

## Method choices

- **Recession constant a:** estimated per catchment from its own target.
  - Take runs of non-increasing flow, drop the first 24 h, and keep segments ≥ 72 h that fall ≥ 1%.
  - Within those, every 24 h step that falls gives an hourly rate (Q_{t+24}/Q_t)^{1/24}. The 24 h lag averages over
    the target's 1e-5 m3/s storage steps.
  - a is the 90th percentile of those rates (the slow end, since base-flow recession is the slowest).
  - Fallback: a = 0.98^{1/24} for catchments with fewer than 3 segments. 53 of 1,905 catchments fell back, 26 of them
    in 09447800 and 11 in 12141300.
  - Result: median a per basin is 0.99910–0.99995 per hour (`masks_main.log`).
- **BFImax 0.8:** the perennial/porous default. Sensitivity to 0.5 is in the table above.
- **Filter behaviour that matters (found with the self-test):**
  - With hourly a ≈ 0.9995, the gap between base flow and total flow closes by a factor (1−BFImax)/(1−a·BFImax) per
    hour after an event. That is a half-life of about 15 days at BFImax 0.8 and about 2 months at 0.5.
  - Under constant flow, b/Q tends to BFImax.
  - So the mask flags receding flow, not merely low flow.

## Checks

- **Kernel byte-identity:** with `--catchment-series` off, the `score` CSV and `--basin-series` output are byte-identical
  to the pre-change binary (2 basins × 2 windows, `kernel_identity_check.txt`). They are also identical with the flag on.
  `cargo test`: 44 passed.
- **Bundle swap (step 2), all 44 basins:** t2m2 `best_params.csv` scored on the t2m4 bundle vs the Mac's own t2m2 scores
  (`runs/x04_t2/score/t2m2/<gage>/score_{valid,calib}.csv`).
  - Max |ΔKGE| = 2.9e-11 and max |ΔnMAE| = 1.1e-14 over both windows, with no NaN mismatches (`bundle_swap_check.csv`).
  - t2m4 and uncalibrated also match the Mac to ≤ 1.6e-11.
  - The 19 rebuilt bundles behave like the original 25. Their `fixed_params` also match each run's `stage2.toml`.
- **Masks:** rerunning `make` on all 44 basins reproduced the 25 earlier masks byte for byte (75 files). The format and
  README are unchanged.
- **Series vs kernel:** the window nMAE recomputed from the f32 series matches the kernel's `nmae` to ≤ 7.2e-7 in
  QA-passing catchments.
- **Same catchments as the scorecard:** the QA medians match the Mac's `report/per_catchment.csv` exactly (1,651
  catchments; t2m2 0.716, t2m4 0.542, uncalibrated 1.374).
- **Filter self-test** (`tests/test_baseflow_flags.py`, `baseflow_flags.py selftest`): synthetic linear-reservoir base
  flow (k = 0.9995/h) plus storms every 30 days.
  - a recovered: 0.99950.
  - With BFImax 0.8, 100% of flagged hours are recession hours, all late-recession hours are found, and 0% of storm
    hours are flagged.

## Caveats

- **The mask is defined on the NWM target, which is itself qSfcLatRunoff + qBucket.** Where the target is almost all
  bucket (01052500, many arid catchments), the filter labels slow groundwater rises as "event". The exact split would
  remove this, but it needs qBucket in the bundle (see above).
- **KGE on base-flow hours is unstable:** variance there is tiny, and medians run from −0.3 to −12. Read it as direction
  only, and use nMAE·win.
- **Humid vs snow compares different kinds of periods:** short summer recessions in rain basins vs months-long winter
  recessions in snow basins. Over all base-flow hours, M4 shows no humid–snow difference.
- **Where the outputs live:** scores, series and masks were produced on the laptop in the session scratch (not in
  `runs/`). For X3.17, regenerate the masks next to the bundles (command below; it takes seconds).

## Reproduce

```
cargo build --release   # in rust/
uv run --no-project --python 3.12 --with pandas --with numpy python scripts/scorecard.py score --series \
   --arm 't2m2=runs/x04_t2/t2m2-{gage}' --bundle-from 'runs/x04_t2/t2m4-{gage}' --qa-from 'runs/x04_t2/score/t2m2/{gage}' \
   --gages B-dev,B-confirm --kernel rust/target/release/cfe-calib --out <dir>       # likewise t2m4, uncalibrated-T2
uv run --no-project --python 3.12 --with pandas --with numpy python scripts/baseflow_flags.py make \
   --runs 'runs/x04_t2/t2m4-{gage}' --gages B-dev,B-confirm --out <masks>          # + --bfimax 0.5 / --threshold 0.8 / --a-quantile 0.5
uv run --no-project --python 3.12 --with pandas --with numpy python scripts/scorecard.py baseflow <dir> --masks <masks> \
   --ref t2m2 --arm t2m4 --sensitivity NAME=<masks2> ... --out results/x07_baseflow
uv run --no-project --with pandas --with numpy python results/x07_baseflow/humid_vs_snow.py results/x07_baseflow
uv run --no-project --with numpy --with matplotlib python results/x07_baseflow/make_figure.py <dir> <masks> \
   results/x07_baseflow/hydrographs_wy2021.png 03180500,01052500,10154200,06344600
```
