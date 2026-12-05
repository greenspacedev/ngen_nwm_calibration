# X3.17: ping-pong calibration (base flow → events → all) vs M4 (Q3.12)

Status: done, kernel only, laptop. 11 humid B-dev basins (8 rain, 3 mixed snow/rain), 362 QA-passing catchments.
Tags: `[T2 · M4r · B-dev humid]`, `[T2 · PP · B-dev humid]`, `[T2 · PPc · B-dev humid]`. Held-out WY2020–21.

**Card verdict: not adopted.**
- Ping-pong (PP) doesn't improve held-out nMAE beyond the seed noise: −0.002 [−0.005, +0.013] vs a seed-noise difference
  of −0.001 [−0.003, +0.011].
- It slightly improves base-flow hours, but the control without masks (PPc) improves them as much or more. So the
  base-flow gain comes from the phased schedule, not from fitting groundwater on base-flow hours.
- Both phased arms lose event-hour KGE (−0.015 / −0.011, CIs below 0). Neither recovers the storm-volume deficit of F0.14.

## Arms

- **M4r:** M4 rerun on the laptop through the same kernel and the same form m inputs as PP. Same objective, 500
  DDS iterations, 3 seeds, best seed per catchment. **M4rb** is the same with seeds 4–6, a second best-of-3
  realization that measures the seed noise.
- **PP:** three phases per seed, all under M4's objective: nMAE + ±10% volume band + ±10% ET band.
  1. Groundwater parameters (Cgw, expon, max_gw_storage, Klf) on base-flow-dominant hours (X0.7 mask). The other 9
     stay at the template values. 125 iterations.
  2. The 9 surface/soil parameters on event hours, with GW locked at phase 1's best. 125 iterations.
  3. All 13 on all hours, from phases 1 + 2. 248 iterations.
- **PPc:** the same three phases on all hours (restart control).
- **M4:** the Mac's t2m4 parameters, shown for reference.

Each arm uses the same budget: 501 evaluations per catchment and seed (1 + 500 for M4r; (1 + 125) + (1 + 125) + (1 + 248)
for PP and PPc).

**Why 25/25/50:** F3.23 shows DDS gets 93–97% of its gain by iteration 100 and 99% by 250. Phases 1 and 2 search 4 and
9 dimensions, so 125 iterations each is past that knee. Phase 3 keeps half the budget for the joint search, which still
gains a little after 250 iterations (F3.23).

**Why M4r rather than M4 as the reference.** Form m (D1.6) needs `components.f64` (each target's qSfcLatRunoff /
qBucket split), and the synced t2m4 runs don't carry it.
- 3 basins reproduce M4 exactly:
  - 03180500 and 05592050 use X1.7's components (same groups.csv; the sum matches the T2 target to ≤ 1.5e-6).
  - 03340800 has no flagged members.
- The other 8 basins run with every member lambda set to 0, so form m is off for their 60 flagged members (and their
  cluster mates).

All laptop arms share these inputs, so M4r vs PP is a like-for-like comparison. On basin medians M4r and M4 are equal
(paired 0.000 [0.000, 0.000]), because most catchments are not in flagged clusters.

## Held-out results (paired arm − M4r: per catchment → basin median → median over 11 basins, basin-block 90% CI; nMAE: negative = better)

| metric | M4r | PP | PPc | PP − M4r | PPc − M4r | seed noise M4rb − M4r |
|---|---|---|---|---|---|---|
| nMAE (window) | 0.50 | 0.50 | 0.50 | −0.002 [−0.005, +0.013] | −0.003 [−0.011, +0.016] | −0.001 [−0.003, +0.011] |
| nMAE·win, base-flow hours | 0.23 | 0.22 | 0.23 | −0.004 [−0.010, −0.001] | −0.007 [−0.011, −0.001] | −0.003 [−0.008, +0.003] |
| nMAE·win, event hours | 0.73 | 0.73 | 0.76 | −0.001 [−0.008, +0.015] | −0.000 [−0.010, +0.037] | +0.001 [−0.003, +0.017] |
| nMAE, basin's longest base-flow period | 0.45 | 0.36 | 0.39 | −0.015 [−0.056, −0.005] | −0.022 [−0.037, −0.011] | +0.002 [−0.013, +0.043] |
| KGE (window) | 0.56 | 0.54 | 0.55 | −0.015 [−0.027, −0.001] | −0.014 [−0.028, −0.008] | +0.001 [−0.009, +0.007] |
| KGE, event hours | 0.53 | 0.51 | 0.51 | −0.015 [−0.050, −0.006] | −0.011 [−0.025, −0.006] | +0.000 [−0.003, +0.012] |
| volume bias, event hours | −0.13 | −0.13 | −0.13 | | | |
| volume bias, base-flow hours | +0.02 | +0.03 | +0.03 | | | |
| calibration objective (median) | 0.582 | 0.590 | 0.584 | | | |

Sources: `baseflow_tables.md` / `baseflow.json` (split metrics), `scorecard_summary.md` (KGE; it reports
ref − arm), `calib_objective.md`, `decision.json`. For KGE, positive = better (arm − ref in both files).

By class, PP − M4r window nMAE is −0.003 [−0.013, −0.000] in rain (8 basins) and +0.013 [−0.001, +0.024] in mixed
snow/rain (3).

Single seeds of the Mac's t2m4 run are worse than best-of-3 by 0.010–0.019 nMAE (M4s1–3 − M4r). Between two single
seeds the difference is ≤ 0.0024 (s2 − s1 +0.0024 [−0.0058, +0.0089]). The M4rb − M4r row is the noise that matters
here, because every arm keeps the best of 3 seeds.

**Decision rule (X3.17).** Adopt if both hold:
- (a) the held-out nMAE difference has its 90% CI below 0 and its median below the lower CI bound of the seed noise
  (−0.003);
- (b) base-flow-hour nMAE does not get worse.

| arm | (a) | (b) | outcome |
|---|---|---|---|
| PP | fails: CI [−0.005, +0.013] includes 0 | holds | not adopted |
| PPc | fails | holds | not adopted |

## What the phases do to the groundwater parameters

| arm | Cgw [m/h] | expon | max_gw_storage [m] | Klf | k0 [1/h] | k0 vs M4r, log10 ratio [90% CI] | slower than M4r |
|---|---|---|---|---|---|---|---|
| M4r | 1.90e-05 | 2.69 | 0.206 | 0.16 | 2.29e-04 | – | – |
| PP phase 1 | 1.74e-05 | 2.47 | 0.202 | 0.01 | 2.50e-04 | +0.07 [−0.17, +0.32] | 52% |
| PP final | 1.92e-05 | 2.41 | 0.209 | 0.02 | 2.15e-04 | −0.01 [−0.09, +0.05] | 53% |
| PPc phase 1 | 1.61e-05 | 2.36 | 0.191 | 0.01 | 3.13e-04 | −0.04 [−0.16, +0.50] | 46% |
| PPc final | 1.85e-05 | 2.56 | 0.199 | 0.02 | 2.46e-04 | +0.03 [−0.10, +0.10] | 48% |

The table reads as follows:
- **k0** is CFE's groundwater outflow rate linearized at empty storage (Cgw · expon / max_gw_storage). Lower means a
  slower groundwater recession.
- Phase 1 doesn't move the GW reservoir toward slower recessions. Half the catchments go slower and half faster, and
  the CI includes 0.
- The one consistent change is **Klf → ~0**. Klf is the coefficient of CFE's lateral subsurface (Nash cascade) flow.
  Phase 1 switches that flow path off in both PP and PPc, so the cause is the phase-1 parameter split, not the mask.
  Phase 3 doesn't bring it back (median 0.02 vs 0.16 in M4r).

In the recession rate on held-out base-flow hours (`recession.md`; own definition, see below), CFE recedes faster than
NWM in all arms: CFE/NWM is 1.09 in M4r, 1.06 in PP and 1.14 in PPc. The paired change is −0.003 [−0.029, +0.031]
(log10), so no clear shift.

![recession hydrographs](hydrographs_recession.png)

*Figure: basin-sum hourly flow over each basin's longest held-out base-flow period (shaded), log scale.*
- *03180500 (Greenbrier, rain, form m as on the Mac): PP holds too much base flow after the July storm. Its period
  nMAE is worse (0.20 → 0.36).*
- *02092500 (rain): both arms recede more slowly than the target's straight exponential decline. PP sits closer to
  it (0.26 → 0.18).*

Across the 11 basins, PP lowers the basin-sum longest-period nMAE vs M4r in 5 and raises it in 6 (`basin_longest.csv`).

## Prediction vs outcome

| card prediction | outcome |
|---|---|
| Small held-out nMAE gain (≤ 0.02) in rain and mixed basins | −0.002, within the seed noise. Rain −0.003; mixed +0.013 (worse) |
| Larger gain in recession-period nMAE | Yes, small: base-flow hours −0.004 and longest period −0.015. But PPc gains as much, so it comes from the phased schedule, not the masks |
| No loss on event hours | Event nMAE unchanged (−0.001), but event KGE −0.015 [−0.050, −0.006]. Storm volume bias unchanged (−0.13), so F0.14 is not recovered |

## Method choices

- **Mask in the kernel** (`cfe-calib cluster`, keys `hour_mask`, `mask_select`, `mask_min_hours`; `rust/cfe-calib/src/mask.rs`):
  - The flow terms (nMAE and the volume band; also form m's bucket term B_i) use only the selected hours. They are
    normalized by those hours' mean NWM flow, floored at 1% of the whole-window mean.
  - The ET band stays on the whole window: ET is a water-balance constraint, and a masked ET sum would mostly measure
    which hours were picked.
  - Form m's cluster surface term S also stays on the whole window, because it sums members whose masks differ.
  - The model always runs over every hour; only the scoring is masked. Hours flagged 255 (no data) are never selected.
- **Few masked hours:** a catchment with fewer than 200 selected hours in the calibration window is scored on all hours
  in that phase, so it keeps the same budget and effectively runs PPc's schedule.
  - Phase 1: 1 of 389 catchments falls back (cat-796427 in 03180500, 178 base-flow hours). The median is 10,076
    base-flow hours of 17,520.
  - Phase 2: none fall back. The median is 7,444 event hours (minimum 1,144).
- **Locking:** `init_from` in `cluster` sets every CFE column of the file on the starting parameters. Parameters outside
  `[params.CFE]` keep those values for the whole run (checked below); calibrated ones start there, clipped into the
  ranges. `fixed_params` was not used.
- **Recession rate (own definition):** for hours t where t and t+24 h are both base-flow-dominant and the NWM target
  falls, rate = −ln(Q(t+24)/Q(t))/24, for target and simulation at the same hours. Take the median per catchment
  (≥ 100 pairs), then the ratio CFE/NWM. F3.21's "recession rate CFE/NWM" script is not in the repo, so this number is not
  comparable with F3.21's 0.89.

## Checks (`regression_check.txt`)

- **No-mask regression:**
  - Without the new keys, the modified `cluster` writes byte-identical files to the previous binary (commit d245890) on the
    same laptop: best_params, members, cluster_objective, scores_cal and groups_cal, in 4 basins (03180500, 03340800,
    02312200, 05592050), seed 1.
  - An all-ones mask (min hours 0) is byte-identical too.
- **Laptop vs Mac:** the laptop's seed 1 does not match the Mac's t2m4 seed 1 byte for byte.
  - It does match to ≤ 3.2e-15 relative in parameters and ≤ 8.9e-16 in objective, in the 3 basins with the Mac's form m
    inputs: 53/58, 5/6 and 32/34 catchments identical. The rest are off by 1–2 ulps.
  - The likely cause is libm rounding in DDS's normal draws on arm64 vs x86 (not proven).
  - 02312200 (form m off) differs, as expected.
- **Masked objective, recomputed in numpy:** from `score --catchment-series`, agrees with the kernel's `kge` column to
  ≤ 1.2e-8 (f32 series) in phases 1 and 2 of 03180500 and 02092500.
- **Locking:** the same phase 2 check with GW at the template instead of phase 1's values misses by up to 1.4, so GW
  really stayed locked.
- **Unit tests:** all-ones mask = unmasked (bitwise); window mask = scoring the window alone (bitwise); a scattered mask by
  hand; mask flag selection with 255. `cargo test` passes on the workspace (48 tests; needs `CFE_SRC` pointing at
  `external/cfe`).
- **Scoring:** my M4 scores match the Mac's t2m4 scorecard to 4.4e-16 (kge, nmae; 11 basins × 2 windows). The masks are
  byte-identical to X0.7's main masks (11/11).

## Caveats

- Form m is off in 8 of 11 basins for every laptop arm (60 flagged members). The comparison is like-for-like, but it is
  not exactly the t2m4 setup there.
- The basin-median paired differences are dominated by the many catchments that barely move. Per catchment, PP is better
  than M4r by more than 0.05 nMAE in 13% of catchments and worse in 8% (scorecard).
- Mixed snow/rain has only 3 basins. Its +0.013 has a CI that touches 0.

## Reproduce

```
S=<scratch>; MAIN=<main checkout>
uv run --no-project --python 3.12 --with numpy --with pandas python scripts/baseflow_flags.py make \
    --runs "$MAIN/runs/x04_t2/t2m4-{gage}" --gages <11 gages> --out $S/masks
P="uv run --no-project --python 3.12 --with numpy --with pandas python scripts/experiments/X3.17/pingpong.py"
$P prep --src "$MAIN/runs/x04_t2/t2m4-{gage}" --gages <11 gages> --masks $S/masks --comp-from "$MAIN/runs/x17/in_{gage}" --work $S/work
$P run --work $S/work --kernel rust/target/release/cfe-calib --arms M4r,PP,PPc --seeds 1,2,3 --threads 4 --jobs 3
$P run --work $S/work --kernel rust/target/release/cfe-calib --arms M4r --seeds 4,5,6 --threads 4 --jobs 3
$P pick --work $S/work --arms M4r,PP,PPc --seeds 1,2,3; $P pick --work $S/work --arms M4r --seeds 4,5,6 --name M4rb
bash scripts/experiments/X3.17/score.sh "$MAIN" $S/work $S/scored $PWD/rust/target/release/cfe-calib
scorecard.py report $S/scored --ref M4r; scorecard.py baseflow $S/scored --masks $S/masks --ref M4r --arm PP --out $S/bf
analyze.py --work $S/work --scored $S/scored --masks $S/masks --baseflow $S/bf --t2 "$MAIN/runs/x04_t2" --out results/x317_pingpong
```

All 132 seed-runs (11 basins × (M4r 6 + PP 3 + PPc 3)) took 334 s on the laptop (performance profile, AC power, 3 jobs
× 4 threads). Scoring took 30 s.
