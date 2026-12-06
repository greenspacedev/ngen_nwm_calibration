# X2.12: can CFE make NWM's storm peaks when the objective asks for them? (Q2.10, objective vs structure)

Design:
- benchmac, 24 B-dev basins, T2, surface form m.
- C1o = the X2.8 oracle: 2000 iterations × 5 seeds, widened ranges, calibrated **and** scored on WY2020–21.
  Its objective is M4's (nMAE + volume band + ET band).
- C1oK = the same oracle with M2's objective (hourly KGE + ET band; `ngencal/methods/C1oK.toml`).
- t2m4 = production M4 (calibrated WY2018–19), for reference.
- All three scored on WY2020–21 from the t2m4 bundles (`--bundle-from`, `--series`), compared with
  `scripts/experiments/X2.10/analyze.py`. Queue `scripts/experiments/X2.12/queue_mac.sh`.
- flash = std of hourly changes on event hours, sim ÷ NWM (1 = as flashy as NWM).
- big = big-storm volume, sim ÷ NWM.

## Medians (`tables.md`)

| arm | nMAE | KGE | event nMAE | base-flow nMAE | flash | big |
|---|---|---|---|---|---|---|
| C1o (nMAE oracle) | 0.489 | 0.56 | 0.81 | 0.17 | 0.48 | 0.74 |
| C1oK (KGE oracle) | 0.626 | 0.72 | 0.95 | 0.34 | 0.67 | 0.91 |
| t2m4 (production) | 0.543 | 0.50 | 0.99 | 0.27 | 0.66 | 0.74 |

Flash by class, C1o → C1oK: rain 0.52 → 0.70, snow 0.48 → 0.58, mixed 0.69 → 0.84,
arid rain-fed 0.32 → 0.61, arid snowmelt 0.32 → 0.84.

## C1oK vs C1o, paired basin-median diff [90% CI]

| subset | basins | nMAE | KGE | event nMAE | base-flow nMAE | flash | big |
|---|---|---|---|---|---|---|---|
| all | 24 | +0.108 [+0.083, +0.192] | +0.129 | +0.102 [+0.048, +0.184] | +0.112 | +0.186 | +0.139 [+0.104, +0.245] |
| rain | 8 | +0.107 | +0.144 | +0.102 [+0.037, +0.143] | +0.157 | +0.077 | +0.120 |
| snow | 5 | +0.057 | +0.088 | +0.048 [−0.035, +0.085] | +0.059 | +0.158 | +0.103 |
| mixed | 4 | +0.134 | +0.109 | +0.138 | +0.124 | +0.166 | +0.096 |
| arid | 7 | +0.260 | +0.341 | +0.213 | +0.286 | +0.269 | +0.247 |

## Reading

- **KGE buys storm volume, not storm shape.** With KGE as the objective, the oracle's big-storm volume goes from
  0.74 to 0.91 of NWM and flashiness rises (rain basins 0.52 → 0.70). But the event-hour error gets *worse*
  (+0.10 overall, CI above 0 in rain basins). The extra peak water lands at the wrong hours or in the wrong shape.
- **Humid flashiness stays well below NWM** even for an oracle that fits the scoring years with 10,000 runs:
  rain 0.70, snow 0.58. CFE can't reproduce NWM's event shape in humid basins by changing what the calibration
  rewards. The humid storm gap is mostly structure, not the objective.
- **The KGE oracle pays for it in base flow.** Base-flow nMAE doubles (0.17 → 0.34) and log-NSE drops (0.50 → −0.19):
  to raise the peaks, parameters move water out of the slow part.
- **Arid:** KGE raises KGE a lot (+0.34) while nMAE gets much worse (+0.26): the two objectives pull hardest against each other there.

## Caveats

- Both oracles are in-sample (calibrated on the scoring years): this bounds what parameters can do, not what
  transfers.
- Class subsets have 2–8 basins; arid snowmelt is 2 basins.
- Flash ratios are medians of per-catchment ratios; mixed-class values swing widely (t2m4 1.18).
