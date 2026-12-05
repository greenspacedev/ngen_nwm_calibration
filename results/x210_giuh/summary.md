# X2.10: calibrated GIUH time scale under M4 (kernel only)

Kernel: `giuh_scale` (rust/cfe-core/src/giuh.rs, student run x210-giuh-scale) stretches the GIUH time axis by exact
integration of the cumulative GIUH and keeps the volume. 1.0 is byte-identical to C CFE (unit tests; score CSVs on
02014000 and 10321590 identical to the previous binary).

Design:
- Basins: benchmac, 24 B-dev basins, t2m4 bundles, real surface form m (components on the Mac for every basin).
- Objective: M4, 500 iterations, seeds 1–3, best seed per catchment.
- Arms: M4r (13 parameters); M4rb (M4r seeds 4–6, for the seed noise); G (13 + giuh_scale in [0.25, 4], log).
- Check: M4r reproduces the stored t2m4 seed-1 parameters exactly (max diff 0.0 on 03180500).
- Code: runner `scripts/experiments/X2.10/run.py`, queue `queue_mac.sh`, analysis `analyze.py`.

Every T2 bundle catchment has the same 3-hour GIUH ordinates [0.55, 0.25, 0.2], so the hydrofabric gives no
per-catchment surface timing at all.

Held-out WY2020–21, QA-passing catchments, paired basin-median diff vs M4r [90% CI] (full tables in `tables.md`):

| subset | basins | nMAE | KGE | log NSE | nMAE event h | nMAE base-flow h | flashiness |
|---|---|---|---|---|---|---|---|
| seed noise (M4rb) | 24 | −0.001 [−0.007, +0.001] | +0.003 | +0.020 | −0.004 | −0.002 | −0.000 |
| G, all | 24 | −0.000 [−0.009, +0.002] | +0.003 | −0.012 | −0.001 | −0.000 | −0.006 |
| G, rain | 8 | −0.008 [−0.016, +0.001] | −0.006 | +0.003 | −0.008 | −0.008 | −0.013 |
| G, mixed | 4 | +0.009 [−0.001, +0.043] | +0.003 | −0.056 | +0.015 | +0.007 | −0.192 |
| G, snow | 5 | +0.002 | +0.010 | −0.007 | +0.002 | +0.001 | −0.097 |
| G, arid | 7 | −0.006 [−0.018, +0.030] | +0.024 | −0.020 | −0.006 | +0.008 | +0.110 |

Median flashiness ratio: M4r 0.66, G 0.79 (unpaired medians; the paired median diff is ~0).

Fitted giuh_scale (1,018 catchments) is spread over the whole range and bimodal: 48% below 0.5, 24% in 0.5–2,
29% above 2; 3% pegged at the lower bound, 10% at the upper. The class medians are 0.43–0.82.

## Reading
- **Prediction failed:** event-hour nMAE didn't improve by ≥ 0.02 in rain or mixed basins. Rain −0.008 has a CI
  that crosses 0; mixed got worse.
- **Decision rule:** G doesn't beat M4r beyond the seed noise in any class. Not adopted.
- **Identifiability:** the scale is poorly identified. Half the catchments want a faster response, and many push
  to "much slower". With a 3-hour GIUH and hourly steps, the scale mostly trades against Kn / the Nash cascade
  and the surface fraction, so it adds a dimension without information.
- **What it rules out:** muted storm hydrographs (F2.13) are not fixed by surface timing under nMAE. Together
  with X3.20 (F3.28) and X2.9 (F2.15), storm shape under M4 is limited by the objective, not by the GIUH
  or the runoff scheme. Q0.14 (a flashiness guard) is the lever to test.
- **Kernel:** the giuh_scale parameter stays in the kernel (default 1.0, no effect unless listed in [params.CFE]).
