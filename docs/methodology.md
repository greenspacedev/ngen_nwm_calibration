# Methodology

How the NextGen-to-NWM calibration work is organized. Adopted 2026-12-02 (Will). Revisit after the lab
review on 2026-12-05. The live dashboard of everything below is the hub page (`hub/`; private artifact
https://claude.ai/artifact/1XHQLGtnvP7veEoF1EX8Ka), built from these docs by `scripts/hub/build_hub.py`.

## Goal

One parameter set per NextGen catchment (~828k) so that Noah-OWP-Modular + CFE (routed by t-route)
reproduce NWM Retrospective v3.0. There are two objectives (reviewer, 2026-12-01): emulate the NWM, and
give NGIAB a baseline parameter set. USGS is secondary validation only.

## 1. Five layers, worked in dependency order

| Layer | Question | Done when | Doc |
|---|---|---|---|
| 1 Target | What are we matching, and where can we trust it? | a frozen target version (T2) and a per-catchment trust flag for CONUS | [L1](layers/L1_target.md) |
| 2 Model capability | Where can NGIAB's Noah-OWP + CFE reproduce a trusted target at all? | a ceiling estimate per class, with every structural limit written up | [L2](layers/L2_model.md) |
| 3 Method | Which recipe gets closest to the ceiling at CONUS cost? | a frozen method version (M3) that passes B-confirm | [L3](layers/L3_method.md) |
| 4 Coverage | What does every catchment the calibration can't serve get? | every catchment has parameters, a provenance tag and a confidence | [L4](layers/L4_coverage.md) |
| 5 Scale | Can we run ~828k catchments reproducibly? | a CONUS run from one tagged commit | [L5](layers/L5_scale.md) |
| 0 Evaluation and reporting (cross-cutting) | How is every result scored and reported? | one scorecard every run reports through; reports cite finding IDs | [L0](layers/L0_evaluation.md) |

Rule: a question is settled at the lowest layer that can change its answer. Don't tune layer 3 on
targets layer 1 is still changing. Don't spend method effort where layer 2 says the model can't get there.

## 2. Versioned inputs

Every number is a function of five inputs. Every run records them, and every quoted number carries them.

| Input | Versions |
|---|---|
| **T** target | **T1**: NWM `qSfcLatRunoff + qBucket` summed by COMID, split reaches shared by length, `check_targets` flags (all results to date). **T2** (frozen 2026-12-04, `ngencal --t2`): T1 + orphans absorbed into their containing divide (D1.4), giant divides as class `giant` (D1.5), lake inflow for lake reaches (D1.7), surface form m for flagged catchments (D1.6); plain NWM flow, no k² (D1.3); trust flag = D1.8–D1.10. **T2+k2**: the X1.9 shadow arm |
| **M** method | **M1**: sweep default (Morris-screened 13 CFE params, 500 DDS its, 1 seed, `kge_et` ±10% ET band, stage 1 where gated). **M2**: as M1 but all 13 params, best of 3 seeds × 500 (brief, VPU 06, VPU 09). One `ngencal/methods/M*.toml` per version. |
| **C** code | git commit + dirty flag. Runs only from a pushed commit; no hand-patched copies on the Mac or VM. |
| **B** benchmark set | **B-dev** (24 sweep basins) · **B-confirm** (20) · **B-region** (VPU 06, VPU 09) · **B-gap** (new basins for untested classes) · **locked VPU** (chosen once, not looked at until the method is frozen). Older sets: six basins (11-23), sweep-44/45. |
| **P** period | spin-up WY2017, calibrate WY2018–19, held-out WY2020–21 (default). |

Tag format: `[T1 · M2 · B-dev]`. Older results get the closest honest tag (e.g. `[T1 · six basins]`).
`ngencal` writes `runs/<name>/manifest.json` at every invocation (commit, dirty flag, method version, target
version, benchmark sets, machine) and prints the tag at start. Method versions are `ngencal/methods/M*.toml`;
benchmark sets are `ngencal/benchmarks/sets.toml`. See L5 Q5.5.

## 3. Where skill is lost

For every catchment with a trusted target, on the same metric (KGE vs the NWM target):

- **oracle** (C1o): the ceiling search calibrated on the held-out years themselves, scored there
- **ceiling** (C1): generous search (all 13 params, widened ranges, 2000 × 5 seeds) on the calibration years, scored held-out
- **achieved**: the production recipe (M4), scored held-out

Per catchment, held-out nMAE splits into three gaps that add up to the achieved score: **structure**
(the oracle's error → layer 2), **transfer** (ceiling − oracle → layer 3 objective/windows, or
nonstationarity) and **search** (achieved − ceiling → layer 3). The calibration-window search gap (M4 vs
ceiling on the same years) is reported beside it. Summed by class, they decide which work can pay off.
Caveat: the oracle is itself a search, so the structure gap is an upper bound (the card reports the share
of parameters at a bound). Card: X2.8 (gate G2); definition in L2 Detail (2026-12-04, replaces the
calibration-window version).

## 4. Experiment cards

Every experiment gets an ID (`X<layer>.<n>`) and a card in its layer doc before it runs:

```
X-nn  <short name>
Layer:      1 target | 2 model | 3 method | 4 coverage | 5 scale | 0 evaluation
Question:   one sentence
Hypothesis: what we think and why (cite F-ids)
Prediction: written before running, with direction and size
Design:     changed factor; fixed T / M / C; set B-dev; seeds >= 2
Metric:     primary + scorecard; paired per catchment
Decide:     adopt if ... ; drop if ... ; else ...
Cost:       machine, core-hours, disk; timebox
Result:     results/<name>/summary.md -> F-ids
Decision:   D-id (or none)
```

Rules: one factor changes. Choose on B-dev, report on B-confirm, and never select on the basins you
report. At least 2 seeds; anything smaller than the seed-to-seed spread counts as no difference. Each card
has a timebox, and a prediction that fails twice goes back to triage.

## 5. Statistics

- Paired comparisons: per-catchment difference → basin median → median across basins.
- Uncertainty: basin-block bootstrap 90% CI (catchments in a basin are not independent).
  `scripts/optimizer_compare.py` already implements it.
- Noise floor: seed-to-seed spread per method version (so far: basin median about ±0.02; about 20% of
  catchments move > 0.05 bKGE each way, F0.5).
- Thresholds (class cuts, acceptance bars) are fitted on B-dev and tested out of sample.
- Always show the denominators: basins, catchments, and how many were excluded and why.
- Scorecard columns: held-out KGE vs NWM target (median of trusted catchments, by class); KGE r / α / β;
  top-10% NSE, log NSE, volume error; ET ratio; SWE KGE (snow classes); share of params within 1% of a
  bound; the three gaps; benchmarks (uncalibrated, NGIAB defaults, mean flow KGE −0.41); routed outlet KGE
  vs NWM streamflow (once built); core-hours per 1,000 catchments; USGS as secondary.

## 6. Documents and IDs

| Where | What | IDs |
|---|---|---|
| `docs/layers/L*.md` | per layer: question, threads, findings, experiments, decisions, detail | Q, F, X, D (`F1.3` = layer 1, finding 3) |
| `docs/roadmap.md` | gates and this week's work | G0–G6 |
| `docs/methodology.md` | this file; changes only by a decision (D0.x) | |
| `docs/history/` | frozen old documents | |
| `hub/` | dashboard page generated from the above | |
| recaps (`~/code/hydro recaps/`) | daily narrative; cite IDs rather than restating numbers | |
| `rust/DECISIONS.md` | kernel implementation decisions (student account); linked from L5 | |

Statuses: threads are `decide`, `running`, `built` (built, not adopted), `open` or `done`; experiments are
`planned`, `queued`, `running` or `done`; decisions are `pending` or `made`; findings are `current` or
`superseded`. Evidence labels: **[E]** evidence, **[H]** working hypothesis, **[P]** proposal.

To add something: add a row to the right layer table (next free number), then run
`python3 scripts/hub/build_hub.py`. Never renumber; mark old rows superseded.

## 7. Code, branches, machines

- `main` plus short-lived branches, merged or closed within about a week. One-off experiment code goes in
  `scripts/experiments/<X-id>/` and moves into `ngencal` only when a decision adopts it.
- Small results go in `results/<name>/` (in git), bulk output in `runs/` (ignored) with a manifest.
- The Mac and the VM run from `git clone` at a pushed commit. Mac: `~/cal/ngencal-main` (clone of `main`; update with
  `git pull`, rebuild the kernel with `cargo build --release -p cfe-calib`), with `--workspace ~/cal/ngencal/workspace`.
- The student account takes whole cards or whole layer 5 items, on its own branch.

## 8. Cadence and gates

- **Monday, triage**: up to 3 cards and the decisions due, lowest layer first.
- **Tuesday to Thursday**: runs overnight; fill in the cards.
- **Friday, synthesis**: update findings and decisions; the same scorecard table goes to the advisor.
- Gates G0 consolidate → G1 freeze T2 + re-baseline → G2 skill-loss breakdown → G3 method (M3) →
  G4 coverage → G5 regional (incl. the locked VPU) → G6 CONUS. Status in [roadmap.md](roadmap.md).
- Work on T1 that is already running finishes and is recorded as T1 evidence; only winners are repeated on T2.
