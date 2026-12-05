# X3.20: stiffer volume band under M4 (from F2.13)

11 humid B-dev basins (as X3.17), kernel only, t2m4 bundles, form m as in X3.17's M4r, 3 seeds × 500
iterations, best seed per catchment. Arms: M4r (tolerance 0.10, weight 1; X3.17's run), V05 (tolerance 0.05),
V3 (weight 3). Seed noise: M4rb (M4r seeds 4–6). Held-out WY2020–21, QA-passing catchments. Storms are runs of
≥ 12 event hours in the X0.7 mask; "big" is sim/NWM volume of the top quartile of storms.

Medians:

| arm | nMAE | KGE | log NSE | calib volume | held-out volume | event volume (share of total) | big storms |
|---|---|---|---|---|---|---|---|
| M4r | 0.504 | 0.558 | 0.431 | −9.6% | −10.2% | −12.8% | 0.727 |
| M4rb (seed noise) | 0.511 | 0.560 | 0.436 | −9.8% | −9.5% | −12.8% | 0.727 |
| V05 | 0.498 | 0.560 | 0.416 | −7.3% | −7.9% | −11.6% | 0.739 |
| V3 | 0.516 | 0.565 | 0.415 | −9.6% | −8.4% | −11.3% | 0.742 |

Paired basin-median diff vs M4r [90% bootstrap CI]:

| arm | nMAE | KGE | log NSE | event volume | big storms |
|---|---|---|---|---|---|
| M4rb | −0.001 [−0.003, +0.011] | +0.001 | +0.002 | −0.002 | −0.001 |
| V05 | +0.000 [−0.000, +0.002] | +0.000 | −0.002 | +0.001 [+0.000, +0.018] | +0.000 |
| V3 | +0.010 [+0.000, +0.029] | +0.010 | −0.016 [−0.031, −0.005] | +0.013 [+0.000, +0.028] | +0.019 [+0.000, +0.036] |

Not adopted:
- A 5% band barely moves the solution; the band term is weak near its edge.
- Weight 3 recovers 1–2% of storm volume, but held-out nMAE gets worse by 0.010 and log NSE drops by 0.016.

Under nMAE, storm volume trades directly against error. The storm shortfall in humid basins (big storms ~0.73
of NWM) isn't something a volume band can buy back cheaply. Scripts: `run.py` (drives
scripts/experiments/X3.17/pingpong.py with two extra arms), `cmp.py`; raw output `output.txt`.
