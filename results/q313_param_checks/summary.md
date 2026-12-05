# Q3.13: physical checks on calibrated CFE parameters (X1.7 runs)

Diagnostic, not a prior. Script: `scripts/param_checks.py` (`selftest`, `check`, `x17`). Full generated
tables: `tables.md`; one row per run × catchment: `per_catchment.csv` (all 7 X1.7 arms, 147 run folders,
6132 parameter sets). Arms c and m: 42 run folders (7 basins × 2 arms × 3 seeds), 292 catchments,
1752 sets. Shares below are over parameter sets (catchment × seed). [T1 · M4 · X1.7 basins × 3 seeds]

## Update 2026-12-05: maxsmc judged as a storage knob (D3.8)

CFE's soil depth is fixed (2 m), so maxsmc sets the size of the soil store; calibration lowered it
because the model wanted less storage, not because the soil has less pore space. The texture rule now
uses b, satpsi and satdk only. `tables.md` and `per_catchment.csv` are regenerated under that rule;
the sections below keep the first-pass numbers (maxsmc as porosity), reproducible with
`--texture-maxsmc` (checked: identical flags to the committed first pass).

| arm c, all sets (n=876) | first pass | D3.8 |
|---|---|---|
| fits no texture class | 64.5% | 28.4% |
| any implausible | 71.2% | 44.3% |
| any implausible, flagged catchments, arm c / arm m | 84.7% / 59.7% | 43.1% / 23.6% |

- The remaining texture flags are all combinations: each of b, satpsi, satdk fits some class on its
  own, but no single class fits all three (typically sand-like satdk with loam-to-clay b).
- New columns, reported not flagged: `soil_storage_mm` = maxsmc × depth (arm c median 644 mm,
  a priori 859 mm) and `maxsmc_below_porosity` (maxsmc < 0.274; 38.8% of arm-c sets).
- Form m's advantage in flagged catchments gets larger (43% → 24% any implausible).

## What it means (first pass, maxsmc as porosity)

- **Nothing is physically impossible, but that comes from the X1.7 ranges, not from the calibration.**
  The ranges rule out two of the three "impossible" cases outright: wltsmc ≤ 0.138 < maxsmc ≥ 0.16, and
  at depth 2 m field capacity can't reach saturation with satpsi ≤ 0.955 and alpha_fc ≥ 0.1. So 0 of
  6132 sets is expected, not a finding.
- **Calibration turns clay-like soils into sandy soils with too little pore space.** Against the
  nearest Clapp & Hornberger (1978) texture class, the a priori sets are mostly sandy clay / silty clay
  loam; arm-c calibrated sets are mostly sandy loam / sandy clay / sand.
  - satdk rises by a median 2.1 decades (8.3e-7 → 1.6e-4 m/s). 49% of sets end above CH78's sand
    value; no a priori set is.
  - b falls from 7.8 to 5.8.
  - maxsmc falls from 0.43 to 0.32. 38% of sets have maxsmc below the lowest porosity limit of any
    CH78 class (0.274); no a priori set does.
  - 64.5% of arm-c sets fit no texture class (a priori: 1.7%). maxsmc alone is outside every class
    in 77% of those; the other 23% are combinations no single class has. So CFE is using maxsmc as a
    storage knob, not as porosity.
- **The NGIAB default groundwater store is the implausible one, and calibration fixes it.**
  - With the constant default Cgw = 0.005 m/h and the hydrofabric's max_gw_storage and expon, 52.7%
    of a priori sets can empty the groundwater store in one hourly step (median half-drain time
    0.35 h). That covers all of Greenbrier and Vermont and 99% of Susie Ck.
  - Calibration cuts Cgw by a median 2.5 decades. The median half-drain time becomes ~500 h, and
    the share with a one-step store falls to 15%.
- **Starved catchments under arm c show the F1.11 signature, and arm m removes most of it.** In arm
  c, starved sets peg maxsmc at 0.70 and alpha_fc at 0.5 (both hold more water in the soil to
  evaporate): 20 of the 35 maxsmc = 0.70 pegs and 10 of the 30 alpha_fc = 0.5 pegs are in starved
  catchments, which are 6.5% of sets. Field capacity ≤ wilting point is 12.5% in flagged sets vs
  2.7% in unflagged. Under arm m, flagged sets drop to 59.7% any-implausible (c: 84.7%).

## Card check

| Prediction | Holds? | Evidence |
|---|---|---|
| Most calibrated sets are physically possible | yes, trivially | 0/6132 impossible; the ranges make it so (above) |
| Implausible sets cluster in flagged (starved / piled) catchments | partly | arm c any-implausible: flagged 84.7% vs unflagged 70.0% (every seed: 92/92/71% vs 72/71/67%). Base rate is high (70%), driven by the maxsmc texture flag; fc ≤ wilt clusters clearly (12.5% vs 2.7%); GW-fast goes the other way (6.9% vs 15.7%) |
| Form m has fewer than arm c | yes for flagged catchments, not overall | flagged: m 59.7% vs c 84.7% (m 58/58/63% vs c 92/92/71% by seed); unflagged 69.5% vs 70.0%; all 68.7% vs 71.2% |

## Share flagged, per rule (arms c and m)

Flagged = surface target < 0.1× or > 5× the basin median (`runs/x17/in_<gage>/groups.csv`).

| rule | c, unflagged (n=804) | c, flagged (n=72) | m, unflagged (n=804) | m, flagged (n=72) | a priori (n=292) |
|---|---|---|---|---|---|
| impossible (any of 3) | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| implausible: fits no CH78 texture class | 63.2% | 79.2% | 62.6% | 54.2% | 1.7% |
| implausible: field capacity ≤ wilting point | 2.7% | 12.5% | 2.4% | 8.3% | 0.0% |
| implausible: GW store can empty in one step | 15.7% | 6.9% | 15.4% | 0.0% | 52.7% |
| any implausible | 70.0% | 84.7% | 69.5% | 59.7% | — |
| parameter values pegged (within 1% of a bound) | 8.8% | 12.9% | 8.8% | 9.8% | — |

By surface class, and the other arms (a has the fewest implausible sets overall, 61.4%, mostly because
its GW-fast share is 0.6%): see `tables.md`. As a cross-check, pegged shares at F1.14's 2% tolerance
reproduce `results/x17/summary.md` exactly for starved catchments (e.g. Sipsey c 0.256 → m 0.077,
Greenbrier 0.251 → 0.134).

## Which parameters move furthest from a priori (arm c)

`|Δ|` = |calibrated − a priori| as a fraction of the search range (log10 space for satdk, Cgw),
median over sets. Arm m is within 0.03 of arm c for every parameter. Five a priori values are constant
NGIAB defaults, not hydrofabric values: refkdt 2.0, Cgw 0.005, Klf 0.01, Kn 0.03, alpha_fc 0.33.

| param | median \|Δ\| (range fraction) | median a priori | median calibrated | direction |
|---|---|---|---|---|
| Cgw | 0.67 | 0.005 (default) | 1.5e-5 | −2.5 decades |
| satdk | 0.55 | 8.3e-7 | 1.6e-4 | +2.1 decades |
| slope | 0.47 | 0.073 | 0.57 | up |
| refkdt | 0.43 | 2.0 (default) | 3.5 | up |
| max_gw_storage | 0.34 | 0.057 | 0.165 | up ~3× |
| maxsmc | 0.32 | 0.43 | 0.32 | down |
| expon | 0.31 | 4 | 3.3 | down |
| alpha_fc | 0.28 | 0.33 (default) | 0.31 | spread both ways |
| wltsmc | 0.27 | 0.066 | 0.090 | up |
| Klf | 0.27 | 0.01 (default) | 0.28 | up |
| b | 0.23 | 7.8 | 5.8 | down |
| Kn | 0.19 | 0.03 (default) | 0.22 | up |
| satpsi | 0.18 | 0.078 | 0.24 | +0.5 decade |

Together satdk, slope and refkdt all move toward more infiltration and drainage and less Schaake surface
runoff, so calibration is shifting water from the surface path to the soil/groundwater path.

## Pegged parameters: limited by the range, by physics, or pulled from the a priori value

Share of arm-c sets pegged at each bound (arm m within 1.6 points everywhere). Classes:
- "Range": the a priori value lies beyond that bound. This is rare: 4% of satpsi-low pegs and 39% of
  expon-low pegs, where a priori expon = 1 equals the bound.
- "Pulled": every other peg not at a physical limit. Calibration pushed away from an a priori value
  that sits inside the range.

The last column is a judgement, labelled as such.

| bound | share c | from flagged | can it be widened on physical grounds? (proposal, untested) |
|---|---|---|---|
| Kn low (0) | 18.3% | 5% | no: physical limit. Kn < 0.01 means a > 100 h Nash residence; in 11% of sets lateral flow goes into a near-stagnant cascade |
| refkdt high (4) | 15.8% | 7% | no physical anchor: refkdt is an empirical Schaake scaling (a priori is a constant default). Widening is a skill question, not physics. Rarely co-pegged with satdk high (0.2%) |
| max_gw_storage high (0.25 m) | 11.0% | 13% | yes: 0.25 m is no physical ceiling for a conceptual aquifer store, though it is 4× the hydrofabric value |
| Klf low (0) | 10.3% | 7% | no: physical limit |
| satdk high (7.26e-4 m/s) | 8.8% | 10% | no: already 4× CH78 sand Ksat; beyond is gravel/macropore |
| satpsi low (0.01 m) | 5.1% | 24% | slightly: 4 a priori values are below 0.01 (min 0.0022) |
| Cgw low (1.8e-6 m/h) | 5.0% | 11% | yes on physics (slower baseflow is plausible), but it may just mean the target has no baseflow to fit |
| maxsmc high (0.70) | 4.0% | 57% | no: above every CH78 class's porosity (max mean + 2 SD = 0.62). Mostly starved catchments; suggests bringing the top back to ~0.6 |
| b high (15) | 3.8% | 3% | yes, to ~19 (CH78 clay mean + 2 SD = 18.8) |
| wltsmc high (0.138) | 3.8% | 3% | open: CH78 gives no wilting point; not judged here |
| slope high (1) | 3.8% | 6% | no: physical limit |
| alpha_fc high (0.5 atm) | 3.4% | 37% | no: 0.1–0.33 bar is the usual field-capacity convention; 0.5 is already generous |

Full table, including every low/high bound: `tables.md` §4.

## Rules and their sources (all in `scripts/param_checks.py`)

- **Impossible: outside the kernel domain.** The domain is where CFE's equations hold
  (`rust/cfe-core/src/model.rs`):
  - b > 1 (`soil_threshold` divides by 1 − 1/b);
  - alpha_fc > 0.048, so the field-capacity head ω = alpha_fc·101325/9810 − 0.5 m is positive;
  - Klf, Kn and slope in [0, 1];
  - maxsmc in (0, 1];
  - positive satpsi, satdk, max_gw_storage and expon.
- **Impossible: wltsmc ≥ maxsmc.**
- **Impossible: field capacity ≥ saturation.** This uses CFE's own `soil_threshold` (the
  Clapp–Hornberger curve integrated from ω to ω + depth). When the threshold reaches the soil's
  maximum storage, the reservoir can never percolate or drain laterally.
- **Implausible: texture.** The set fits no Clapp & Hornberger (1978) Table 2 class: b and θs within
  2 SD of the class mean, ψs ≤ mean + 2 SD, Ksat within ×10 of the class value. The table is taken
  as reproduced in Dingman (2002, Table 6-1) and on the CSDMS TopoFlow soil-properties page. CH78
  gives no Ksat spread, so the ×10 is our choice.
- **Implausible: field capacity ≤ wilting point.** CFE's ET is then never moisture-limited above the
  wilting point.
- **Implausible: GW store can empty in one step.** Cgw·(e^expon − 1) ≥ max_gw_storage. This is
  exactly the condition under which the kernel's `gw_flux > gw` cap can fire (the flux is convex in
  storage and zero at zero storage). `per_catchment.csv` also gives the half-drain time `gw_half_h`.
- **Pegged.** Within 1% of a range bound in search space (log10 for satdk and Cgw). F1.14 used 2%.

Checks run:
- `selftest`: a clean loam plus one hand-made row per rule; each fires only its own rule, except
  wltsmc ≥ maxsmc, which also implies fc ≤ wilt. Also covers .ini parsing with unit brackets and the
  analytic half-drain time against an Euler integration.
- The field-capacity formula matches direct numerical integration of θ(ψ) to 3e-12 relative error
  (200 random sets).
- The bundle `.ini` copies match the 292 basin-folder `config/cat_config/CFE/*.ini` files exactly.
