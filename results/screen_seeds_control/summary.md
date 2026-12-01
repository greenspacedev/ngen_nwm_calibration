# Control run: is the all-13 gain from the parameters or from the seeds? (2026-12-01)

The brief's results (all 13 CFE parameters, best of 3 DDS seeds x 500 iterations) beat the 44-basin sweep
(Morris-screened parameters, 1 seed x 500). That changed two things at once. This run separates them:
the sweep's screened parameter sets with 3 seeds x 500 (`scripts/variant_sweep.py --variant screen_500x3
--base stage2 --iterations 500 --seeds 3`, Rust kernel, benchmac, 6 min for all sweep runs).

Held-out (WY2020-21) median catchment KGE vs NWM inflow, per basin, then the median over basins. The brief's 44 basins: Seco Ck TX
(ephemeral gauge) excluded, and the two subsets whose area doesn't match the gauge aren't in the table:

| Group | Basins | Sweep (screened, 1 seed) | Screened, 3 seeds | All 13, 3 seeds |
|---|---|---|---|---|
| Non-arid | 30 | 0.613 | 0.633 | 0.655 |
| ... Morris kept all 13 | 20 | 0.634 | 0.662 | 0.667 |
| ... Morris dropped some | 10 | 0.530 | 0.545 | 0.655 |
| Arid (all types) | 14 | -0.492 | -0.495 | -0.286 |
| Basins >= 0.5 (non-arid) | | 21/30 | 21/30 | 23/30 |

By group (median of basins): rain 0.667 / 0.706 / 0.710; snow 0.602 / 0.640 / 0.663; mixed 0.422 / 0.532 /
0.602; arid snowmelt -0.658 / -0.611 / -0.201; arid rain-fed -0.157 / -0.150 / -0.283.

## Reading

- Where Morris kept all 13 parameters (20 non-arid basins), the gain is from the extra seeds
  (+0.03 median per basin); all 13 adds nothing beyond noise (-0.008; the two configs differ only in
  parameter order, which changes the DDS draws).
- Where Morris dropped parameters (10 non-arid basins), extra seeds add nothing (median 0.00); the gain is
  from calibrating the dropped parameters (+0.01 median per basin, but the group median goes 0.545 -> 0.655,
  driven by a few large rescues: 09210500 snow -0.50 -> 0.66, 08378500 mixed 0.28 -> 0.76).
- Snowmelt-arid basins improve only with all 13 (Jemez-type rescues: 10023000 -1.20 -> 0.14,
  08324000 -0.78 -> -0.07). Rain-fed arid gets worse with all 13 (-0.15 -> -0.28): more freedom fits the
  calibration years and fails the held-out ones.
- So the brief's caveat holds and splits cleanly: humid gain = seeds; big rescues = parameters Morris
  dropped. The screening rule (keep_frac 0.05 on median mu*) drops parameters that matter in a minority of
  catchments.

Files: `compare.csv` (per basin), `screen_500x3_summary.csv` (variant_sweep summary), `compare.py`
(run from `brief_build/`, which holds the sweep and all-13 tables). The all-13 results came from
`variant_sweep.py --variant all13_500x3 --base stage2_all --iterations 500 --seeds 3`.
