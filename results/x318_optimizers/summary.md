# X3.18: optimizer bake-off under M4 (DDS, NSGA-II, simulated annealing, DDS with restarts)

Kernel: student run x318-optimizers added SA (`optimizer = "sa"`) and DDS with restarts (`"dds_r"`) to
cfe-calib, with analytic-function tests; DDS stays byte-identical. The merged binary reproduces the student's SA and
DDS calibrations byte for byte (02014000 seed 1).

Design:
- Path: `cfe-calib calibrate` (per catchment), M4 objective from each t2m4 stage2.toml, 1,503 evaluations, seeds 1–3,
  best seed by calibration objective.
- Surface form m is off in every arm: the calibrate path has no cluster terms. Like-for-like across arms; not
  the Mac's M4.
- Arms:
  - DDS (r 0.2); DDSb = DDS seeds 4–6, for the seed noise.
  - NSGA2: pop 50.
  - SA.
  - DDSR: 3 × ~501 evaluations.
- Runner: `scripts/experiments/X3.18/bakeoff.py`.
- Machines: 19 basins ran on the laptop (student run). The student account hit its limit, so the main session
  ran 5 basins (04040500, 09210500, 10173450, 11523200, 12186000) entirely on benchmac, all arms and seeds,
  with hash-identical bundles. Each basin is on one machine, so pairs stay like-for-like.

## Held-out WY2020–21, paired basin-median diff vs DDS [90% CI], 24 basins (`tables.md`)

| arm | nMAE | KGE | log NSE | nMAE event h | nMAE base-flow h |
|---|---|---|---|---|---|
| seed noise (DDSb) | +0.001 [−0.002, +0.003] | −0.000 | +0.002 | −0.001 | +0.000 |
| NSGA2 | +0.004 [−0.003, +0.013] | −0.005 | +0.010 | +0.003 | +0.004 |
| SA | −0.002 [−0.006, +0.002] | −0.003 | −0.002 | +0.001 | −0.001 |
| DDSR | −0.001 [−0.001, +0.000] | −0.001 | +0.011 | −0.000 | −0.001 |

(nMAE lower = better.) By class, nothing exceeds ±0.01 except arid, where the CIs are wide.

## Calibration objective (median over catchments; `convergence.png`)

| evaluations | 250 | 500 | 1000 | 1503 |
|---|---|---|---|---|
| DDS, per seed | 0.350 | 0.408 | 0.430 | 0.435 |
| NSGA2, per seed | 0.306 | 0.414 | 0.450 | 0.466 |
| SA, per seed | 0.332 | 0.414 | 0.458 | 0.468 |
| DDSR, per seed | 0.335 | 0.387 | 0.428 | 0.448 |
| best of 3 seeds | DDS 0.489 | NSGA2 0.497 | SA 0.498 | DDSR 0.499 |

Pegging (share within 1% of a bound): DDS 0.22, DDSR 0.22, NSGA2 0.15, SA 0.15.

## Reading
- **Prediction held, rule not met:** no optimizer beats DDS by more than 0.01 held-out nMAE, and none has a CI
  clear of zero. Keep DDS.
- **Search does matter in calibration:**
  - Per seed, NSGA-II and SA reach a higher calibration objective than DDS (+0.03 at 1,503 evaluations), and are
    still climbing.
  - Picking the best of 3 seeds, which the pipeline already does, closes most of it (≤ 0.01).
  - The extra calibration fit doesn't transfer to held-out years.
- **Consistent with G2:** search is 7% of the held-out gap (F2.12).
- **Pegging:** NSGA-II and SA peg less (15% vs 22%), because DDS's coordinate perturbations reflect at the bounds.
  This changes no score but matters for the physical-plausibility checks (Q3.13).
- **Gus's suggestion (genetic algorithms, SA):** tested. Same held-out skill as DDS at the same budget.
