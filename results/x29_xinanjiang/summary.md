# X2.9: Xinanjiang vs Schaake partitioning under M4 (kernel only)

Port: `rust/cfe-core` runs CFE a349a95's Xinanjiang scheme bit for bit with the C code (cfe-cref differential
tests, including a 300-catchment fuzz). Schaake output is byte-identical to before (student run
x29-xinanjiang-port; rust/DECISIONS.md rows 25–27).

Design: 24 B-dev basins, t2m4 bundles, M4 objective, 500 iterations, seeds 1–3, best seed per catchment. Runner:
`scripts/experiments/X2.9/xaj.py`. Arms:
- S: Schaake, the 13 CFE parameters (M4 rerun on the laptop).
- Sb: S seeds 4–6, for the seed noise.
- X: Xinanjiang, the 12 parameters without refkdt plus a, b, x. Ranges a [−0.49, 0.49], b and x [0.01, 1]; the
  template a −0.2, b 0.2, x 0.2 is from the X2.4 / X2.6 pilots.

Form m runs as in X3.17: on the laptop the components exist for only a few basins, so form m is off in the others,
identically in all arms. The runs were done by the student session, which then hit the account limit. Picking,
scoring (scorecard `--series`) and this analysis are by the main session. The kernel was rebuilt from the
committed code and is byte-identical to the binary the runs used.

Held-out WY2020–21, QA-passing catchments. Full tables in `tables.md`, per catchment in `per_catchment.csv.gz`,
script `scripts/experiments/X2.10/analyze.py`. Paired basin-median diffs vs S [90% CI]:

| subset | basins | nMAE | KGE | log NSE | nMAE base-flow h | nMAE event h | flashiness | big storms |
|---|---|---|---|---|---|---|---|---|
| seed noise (Sb), all | 24 | −0.001 [−0.007, +0.001] | −0.000 | +0.005 | −0.003 | −0.000 | −0.001 | −0.003 |
| X, all | 24 | −0.020 [−0.037, −0.007] | −0.008 [−0.026, +0.008] | +0.020 | −0.023 | −0.015 | −0.378 | −0.009 |
| X, rain | 8 | −0.011 [−0.050, −0.006] | −0.011 | +0.049 | −0.022 | −0.008 | −0.154 | +0.002 |
| X, mixed | 4 | −0.009 [−0.033, +0.000] | −0.007 | +0.008 | −0.013 | −0.013 | −1.256 | +0.024 |
| X, snow | 5 | −0.007 [−0.028, −0.004] | +0.007 | +0.024 | −0.007 | −0.006 | −0.287 | −0.025 |
| X, arid | 7 | −0.050 [−0.173, −0.034] | −0.200 [−0.928, +0.128] | −0.007 | −0.134 | −0.060 | −0.441 | −0.217 |

Median flashiness (std of hourly changes on event hours, sim / NWM): S 0.66, X 0.17.

## Reading

- **Decision rule:** X beats S on nMAE beyond the seed noise overall, in rain and in snow basins (mixed is
  borderline). KGE drops by ≤ 0.02 there. In arid basins KGE drops by 0.20, which fails the rule.
- **Mechanism:** X wins on nMAE by smoothing.
  - Xinanjiang sends little water to the fast surface path. The hydrographs lose NWM's short storm spikes:
    flashiness falls from 0.66 to 0.17, and in some catchments to 0.
  - The main peak arrives later and lower (`hydrographs.png`).
  - Most of the gain is on base-flow hours.
  - nMAE rewards this because spikes are short and costly to miss.
  - So X fits the NWM target "on average" by emulating its storm response less.
- **Arid basins:** the opposite of the card's prediction. Big-storm volume falls further (S 0.44 → X 0.33 of NWM
  in rain-fed basins), and KGE collapses. Xinanjiang doesn't fix the arid storm failure (F2.13).
- **Recommendation:** don't adopt Xinanjiang as the default. The nMAE gain comes at the cost of the storm
  response that parity with NWM needs. It stays available in the kernel (`surface_water_partitioning_scheme`
  in the .ini). Will decides.
- **Side note:** nMAE alone can be gamed by smoothing. The scorecard should keep a flashiness / peak check
  next to nMAE (D0.7 already keeps nRMSE as a peak flag).
