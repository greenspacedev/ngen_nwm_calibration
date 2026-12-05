# X0.7: base-flow vs event scoring of M2 and M4 (Q0.10)

Status: done on 25 of the 44 basins. The other 19 basins' t2m4 bundles were never synced from the Mac
(`runs/x04_t2/t2m4-<gage>/` has no `bundle/` for them), and this run had no remote access. Tags: `[T2 · M2 · B-dev+B-confirm(25)]`,
`[T2 · M4 · B-dev+B-confirm(25)]`, uncalibrated `[T2 · B-dev+B-confirm(25)]`. Held-out WY2020–21; the calibration
window is the second table in `baseflow_tables.md`.

## What it shows

1. **Per hour, M4's gain is larger on base-flow hours than on event hours, but event hours improve too.** nMAE over
   base-flow-dominant hours (whole-window mean as the denominator) falls from 0.47 to 0.28 (−40%). On event hours it
   falls from 1.23 to 1.04 (−15%). Paired basin-median differences: −0.188 [−0.247, −0.092] on base flow,
   −0.118 [−0.177, −0.072] on events.
2. **"Most of the gain" depends on the mask, and splits about half and half with the main mask.** The window nMAE splits
   exactly into a base-flow part and an event part (contrib). Of the catchment-mean change (−0.306), 44% is on
   base-flow hours and 56% on event hours. By basin medians the base-flow part is larger (−0.088 vs −0.053). Across the
   mask variants the base-flow share runs from 22% (BFImax 0.5, 28% of hours flagged) to 67% (threshold 0.8, 73% flagged).
   The per-hour result (1) holds in every variant.
3. **On event hours, M4 is better by nMAE but slightly worse by KGE and volume.** Event-hour KGE: −0.070 [−0.149, −0.018].
   Event volume bias (share of window volume): −0.13 for M4 vs −0.02 for M2, so M4 under-delivers storm volume.
   This matches the lower α and β in F0.13. On base-flow hours M4 is +0.03 vs −0.02.
4. **Recessions are where M2 fails.** In the longest base-flow period of each basin, catchment-median nMAE is
   1.02 (M2) vs 0.59 (M4), paired −0.659 [−0.823, −0.369]. On the basin-sum target it is 1.01 vs 0.39, and M4 is
   lower in 21 of 25 basins. The figure shows why: M2's CFE drains to near zero between storms (03180500), while
   M4 holds a base flow close to NWM's.
5. **The class prediction can't be tested on this subset.** Only 1 snow basin has a bundle here (vs 9 of 44 in the
   full set). Longest-period nMAE for M4 by class: mixed 0.22, snow 0.36 (n=1), rain 0.46, arid (snowmelt) 0.93,
   arid (rain-fed) 1.22. The arid basins have the largest recession error, not the humid ones.

**Card verdict:** partly holds. Holds: the per-hour gain is concentrated on base flow, and log NSE moved for that
reason (KGE on base-flow hours: −2.32 → −0.58). Doesn't hold: event hours are not "about equal" (nMAE better, KGE
and volume slightly worse), and "most of the gain" is about half and mask-dependent. Humid vs snow: untested
(1 snow basin).

## Held-out tables (main mask: BFImax 0.8, threshold 0.9)

From `baseflow_tables.md` / `baseflow.json`. 791 QA-passing catchments (25 basins), medians over catchments. Per-hour
and contrib values are fractions of the whole-window mean NWM flow.

| arm | hours flagged | nMAE | contrib bf | contrib ev | nMAE·win bf | nMAE·win ev | nMAE·sub bf | nMAE·sub ev | KGE bf | KGE ev | bias bf | bias ev | nMAE longest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| M2 (t2m2) | 53% | 0.91 | 0.24 | 0.51 | 0.47 | 1.23 | 1.05 | 0.85 | −2.32 | 0.27 | −0.02 | −0.02 | 1.02 |
| M4 (t2m4) | 53% | 0.59 | 0.14 | 0.39 | 0.28 | 1.04 | 0.58 | 0.61 | −0.58 | 0.34 | +0.03 | −0.13 | 0.59 |
| uncalibrated | 53% | 1.48 | 0.50 | 0.94 | 1.05 | 2.31 | 1.98 | 1.30 | −16.94 | −1.40 | +0.05 | +0.07 | 2.05 |

Paired M4 − M2 (per catchment → basin median → median over 25 basins; basin-block bootstrap 90% CI; for nMAE,
negative means M4 is better):

| metric | M4 − M2 |
|---|---|
| nMAE (window) | −0.143 [−0.188, −0.098] |
| contrib bf / ev | −0.088 [−0.129, −0.032] / −0.053 [−0.070, −0.026] |
| nMAE·win bf / ev | −0.188 [−0.247, −0.092] / −0.118 [−0.177, −0.072] |
| nMAE·sub bf / ev | −0.372 [−0.640, −0.324] / −0.076 [−0.101, −0.038] |
| KGE bf / ev | +1.130 [+0.332, +4.430] / −0.070 [−0.149, −0.018] |
| nMAE longest period | −0.659 [−0.823, −0.369] |

By class (M4 − M2, basin median, 90% CI). The CIs are wide with so few basins; classes with 1 basin have no CI.

| class | basins | hours flagged | nMAE·win bf | nMAE·win ev | KGE ev | nMAE longest |
|---|---|---|---|---|---|---|
| arid (rain-fed) | 9 | 50% | −0.105 [−0.278, −0.087] | −0.055 [−0.177, +0.056] | −0.116 [−0.170, +0.077] | −0.688 [−1.404, −0.029] |
| arid (snowmelt) | 3 | 54% | −0.524 [−0.818, −0.261] | −0.950 [−1.112, −0.447] | +0.408 [−0.018, +1.012] | −0.707 [−0.844, −0.428] |
| arid-like | 1 | 62% | −0.304 | −0.471 | −0.098 | −0.450 |
| mixed snow/rain | 4 | 48% | −0.086 [−0.104, −0.063] | −0.095 [−0.138, −0.055] | −0.056 [−0.178, +0.079] | −0.230 [−0.742, −0.137] |
| rain | 7 | 50% | −0.203 [−0.247, −0.081] | −0.122 [−0.213, −0.086] | −0.159 [−0.212, −0.001] | −0.680 [−1.717, −0.343] |
| snow | 1 | 50% | −0.049 | −0.017 | −0.054 | −0.369 |

Mask sensitivity (held-out, M4 − M2):

| mask | hours flagged | Δ nMAE·win bf | Δ nMAE·win ev | Δ KGE ev | share of Δ nMAE on bf hours |
|---|---|---|---|---|---|
| main: BFImax 0.8, threshold 0.9, a = q0.9 | 53% | −0.188 [−0.247, −0.092] | −0.118 [−0.177, −0.072] | −0.070 [−0.149, −0.018] | 44% |
| BFImax 0.5 | 28% | −0.127 [−0.212, −0.095] | −0.112 [−0.180, −0.087] | −0.051 [−0.130, +0.023] | 22% |
| threshold 0.8 | 73% | −0.180 [−0.231, −0.098] | −0.137 [−0.287, −0.088] | −0.121 [−0.187, −0.047] | 67% |
| a = median rate | 45% | −0.182 [−0.253, −0.106] | −0.118 [−0.164, −0.067] | −0.055 [−0.152, −0.011] | 39% |

Calibration window (WY2018–19): the same picture. nMAE·win bf 0.42 → 0.21 and ev 1.21 → 0.92. Base-flow hours carry 51% of
the catchment-mean change. Event-hour KGE 0.63 → 0.39, which is a larger drop than held-out.

![hydrographs](hydrographs_wy2021.png)

*Basin-sum hourly flow, held-out WY2021, log scale; base-flow-dominant hours of the basin-sum mask shaded.
03180500 (rain): M2 recessions drain to near zero, M4 holds base flow. 01052500 (mixed): the NWM target is almost
pure bucket flow, and the mask calls its slow winter rise "event" (see caveats). 06344600 (arid): the target is a smooth
bucket decline; both arms add surface-runoff spikes the target doesn't have.*

## Definitions

- **Base-flow-dominant hour:** Eckhardt (2005) filtered base flow ≥ 0.9 × total, on the catchment's own NWM target.
  The Eckhardt filter is a two-parameter recursive digital filter. It splits a hydrograph into a slow component
  (base flow) and a fast one, using a recession constant *a* and the maximum base-flow index BFImax.
- **nMAE·win vs nMAE·sub:** the same mean absolute error over the subset's hours, divided either by the window's mean
  NWM flow (headline, comparable across subsets) or by the subset's own mean. Base-flow hours have a lower mean,
  so nMAE·sub is larger there.
- **contrib:** Σ over the subset of |sim − NWM| / Σ over the window of NWM. The base-flow and event parts add up to the window
  nMAE, which makes this the only split of "the gain" that adds up. It is checked to 3e-11.
- **Longest period:** the basin's longest contiguous run of base-flow-dominant hours in the window, from the
  basin-sum target and its own mask. Median length is 2,609 h held-out (`basin_longest.csv`).

## Method choices

- **Recession constant a,** per catchment from its own target. Take runs of non-increasing flow, drop the first 24 h,
  keep segments ≥ 72 h that fall ≥ 1%. Within those, every 24 h step that falls gives an hourly rate
  (Q_{t+24}/Q_t)^{1/24}; the 24 h lag averages over the target's 1e-5 m3/s storage steps. a is the 90th percentile
  (the slow end: base-flow recession is the slowest). If a catchment has fewer than 3 segments, a = 0.98^{1/24}.
  Median a per basin is 0.99910–0.99992 per hour (`masks_main.log`). 39 of the 975 catchments fell back, 26 of them in 09447800.
- **BFImax 0.8** (the perennial/porous default). Sensitivity to 0.5 is shown above.
- **Filter behaviour that matters (found with the self-test):** with hourly a ≈ 0.9995, the gap between base flow and
  total flow closes by a factor (1−BFImax)/(1−a·BFImax) per hour after an event. That is a half-life of about 15 days at
  BFImax 0.8 and about 2 months at 0.5. So BFImax 0.5 with threshold 0.9 flags only long dry spells (28% of hours).
  Under constant flow, b/Q tends to BFImax. The mask therefore flags receding flow, not just low flow.

## Checks

- **Kernel byte-identity:** with `--catchment-series` off, `score` CSV and `--basin-series` output are byte-identical to the
  pre-change binary (2 basins × 2 windows, `kernel_identity_check.txt`). They stay identical with the flag on.
  `cargo test`: all pass, including the new `series::tests::round_trip`.
- **Bundle swap (step 2):** t2m2 `best_params.csv` scored on the t2m4 bundle vs the Mac's own t2m2 scores
  (`runs/x04_t2/score/t2m2/<gage>/score_{valid,calib}.csv`). Max |ΔKGE| = 2.9e-11, max |ΔnMAE| = 1.1e-14 over 25 basins
  and both windows, with no NaN mismatches (`bundle_swap_check.csv`). The t2m4 and uncalibrated arms match to ≤ 1.6e-11 as well.
- **Series vs kernel:** the window nMAE recomputed from the f32 series matches the kernel's `nmae` to ≤ 7.2e-7 in
  QA-passing catchments. The largest gap, 2.3e-4, is in a QA-excluded catchment with near-zero target.
- **Same denominators as the scorecard:** the 25-basin QA medians from the Mac's `report/per_catchment.csv` match
  (791 catchments; t2m2 0.909, t2m4 0.592, uncalibrated 1.477).
- **Filter self-test** (`tests/test_baseflow_flags.py`, `baseflow_flags.py selftest`): synthetic linear-reservoir base
  flow (k = 0.9995/h) plus storms every 30 days. a recovered = 0.99950. With BFImax 0.8, 100% of flagged hours are recession
  hours, all late-recession hours are found, and 0% of storm hours are flagged. Also checked: the pure-recession and
  constant-flow limits, a quantized slow recession, the import path, and NaN → 255.

## Caveats

- **25 of 44 basins, skewed toward arid:** all 9 arid rain-fed basins are here, but only 7 of 16 rain and 1 of 9 snow.
  Medians are higher than in the 44-basin scorecard (t2m2 nMAE 0.91 vs 0.72).
- **The mask is defined on the NWM target, and NWM's target is itself qSfcLatRunoff + qBucket.** Where it is almost
  all bucket (01052500, many arid catchments), the filter labels slow rises as "event". An exact alternative is the
  qBucket share of the target, which needs the components in the bundle.
- **KGE on base-flow hours is unstable** (tiny variance; medians of −2 to −17). Read it as direction only, and use
  nMAE·win.
- **Paths:** scores and masks were produced on the laptop in the session scratch (not in `runs/`). The masks for X3.17
  must be regenerated where the run's bundle lives (command below).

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
uv run --no-project --with numpy --with matplotlib python results/x07_baseflow/make_figure.py <dir> <masks> \
   results/x07_baseflow/hydrographs_wy2021.png 03180500,01052500,06344600
```
