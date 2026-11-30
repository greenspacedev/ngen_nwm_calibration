# Run 3: target options (a)/(b) and arid tests

Rust cfe-calib (DDS, kge_et, ET band 10%, 500 its, cold start), 3 seeds; then every run's best
parameters rerun per catchment with the distributed C CFE (native engine) and scored at three
scales against the UNSCALED NWM target. Lumped variants give each member its cluster's (or the
basin's) parameter set. Held-out = the two water years not calibrated on (WY2020-21 except swap).
Means over seeds of medians over catchments / clusters.

Runs evaluated: ref 21, budget 21, clusters 21, basin 21, swap 21

## Held-out catchment flow KGE vs NWM (median)

| Variant | Sipsey AL | Greenbrier WV | Vermont | Illinois | Provo UT | Chehalis WA | Susie Ck NV |
|---|---|---|---|---|---|---|---|
| ref: per catchment, NWM targets | 0.836 | 0.467 | 0.542 | 0.770 | 0.834 | 0.804 | -0.590 |
| (b) per catchment, budget-scaled targets | 0.723 | 0.109 | 0.291 | 0.606 | 0.814 | 0.802 | -0.768 |
| (a) one set per upstream cluster | 0.748 | 0.212 | 0.413 | 0.657 | 0.788 | 0.741 | -1.072 |
| one set per basin | 0.714 | 0.207 | 0.333 | 0.650 | 0.687 | 0.803 | -4.145 |
| ref, windows swapped | 0.830 | 0.488 | 0.500 | 0.736 | 0.804 | 0.672 | -0.232 |

## Held-out: share of catchments with KGE > 0

| Variant | Sipsey AL | Greenbrier WV | Vermont | Illinois | Provo UT | Chehalis WA | Susie Ck NV |
|---|---|---|---|---|---|---|---|
| ref: per catchment, NWM targets | 97% | 79% | 94% | 100% | 98% | 100% | 1% |
| (b) per catchment, budget-scaled targets | 94% | 55% | 72% | 88% | 98% | 100% | 1% |
| (a) one set per upstream cluster | 94% | 60% | 67% | 91% | 98% | 100% | 5% |
| one set per basin | 94% | 60% | 66% | 91% | 96% | 100% | 3% |
| ref, windows swapped | 97% | 81% | 86% | 100% | 96% | 100% | 24% |

## Held-out cluster daily KGE vs summed NWM (median over clusters)

Same upstream clusters for every variant, so this compares like with like.

| Variant | Sipsey AL | Greenbrier WV | Vermont | Illinois | Provo UT | Chehalis WA | Susie Ck NV |
|---|---|---|---|---|---|---|---|
| ref: per catchment, NWM targets | 0.885 | 0.782 | 0.747 | 0.811 | 0.890 | 0.832 | -0.520 |
| (b) per catchment, budget-scaled targets | 0.868 | 0.761 | 0.755 | 0.790 | 0.871 | 0.792 | -0.586 |
| (a) one set per upstream cluster | 0.853 | 0.801 | 0.775 | 0.790 | 0.881 | 0.807 | -0.462 |
| one set per basin | 0.823 | 0.755 | 0.748 | 0.768 | 0.756 | 0.798 | -1.430 |
| ref, windows swapped | 0.908 | 0.797 | 0.756 | 0.821 | 0.855 | 0.751 | 0.044 |

## Held-out cluster volume ratio vs NWM (median)

| Variant | Sipsey AL | Greenbrier WV | Vermont | Illinois | Provo UT | Chehalis WA | Susie Ck NV |
|---|---|---|---|---|---|---|---|
| ref: per catchment, NWM targets | 0.98 | 0.89 | 0.88 | 0.95 | 0.97 | 0.99 | 0.62 |
| (b) per catchment, budget-scaled targets | 1.01 | 1.00 | 1.01 | 0.96 | 0.95 | 0.98 | 0.70 |
| (a) one set per upstream cluster | 1.05 | 0.99 | 0.96 | 0.96 | 1.02 | 0.99 | 0.52 |
| one set per basin | 1.04 | 1.00 | 1.03 | 1.00 | 1.20 | 0.98 | 0.79 |
| ref, windows swapped | 0.96 | 0.84 | 0.88 | 1.01 | 0.90 | 1.05 | 0.41 |

## Held-out catchment ET ratio vs NWM (median)

| Variant | Sipsey AL | Greenbrier WV | Vermont | Illinois | Provo UT | Chehalis WA | Susie Ck NV |
|---|---|---|---|---|---|---|---|
| ref: per catchment, NWM targets | 1.06 | 1.30 | 1.19 | 1.08 | 0.76 | 1.19 | 0.78 |
| (b) per catchment, budget-scaled targets | 1.04 | 1.02 | 0.97 | 1.04 | 0.76 | 1.20 | 0.77 |
| (a) one set per upstream cluster | 1.02 | 1.03 | 1.02 | 1.05 | 0.71 | 1.18 | 0.77 |
| one set per basin | 1.03 | 1.04 | 0.95 | 1.03 | 0.57 | 1.18 | 0.75 |
| ref, windows swapped | 1.03 | 1.34 | 1.13 | 1.04 | 0.87 | 1.06 | 0.87 |

## Calibration-window catchment flow KGE vs NWM (median)

| Variant | Sipsey AL | Greenbrier WV | Vermont | Illinois | Provo UT | Chehalis WA | Susie Ck NV |
|---|---|---|---|---|---|---|---|
| ref: per catchment, NWM targets | 0.853 | 0.570 | 0.578 | 0.754 | 0.907 | 0.812 | 0.225 |
| (b) per catchment, budget-scaled targets | 0.747 | 0.092 | 0.303 | 0.578 | 0.860 | 0.749 | 0.075 |
| (a) one set per upstream cluster | 0.748 | 0.197 | 0.416 | 0.660 | 0.812 | 0.735 | -0.203 |
| one set per basin | 0.741 | 0.189 | 0.336 | 0.624 | 0.767 | 0.775 | -0.434 |
| ref, windows swapped | 0.857 | 0.502 | 0.606 | 0.799 | 0.880 | 0.846 | -0.227 |

## Budget variant: held-out catchment KGE vs its own scaled targets

| Variant | Sipsey AL | Greenbrier WV | Vermont | Illinois | Provo UT | Chehalis WA | Susie Ck NV |
|---|---|---|---|---|---|---|---|
| (b) per catchment, budget-scaled targets | 0.837 | 0.662 | 0.667 | 0.779 | 0.828 | 0.840 | -0.704 |

## Held-out basin total (unrouted), daily KGE vs USGS

| Variant | Sipsey AL | Greenbrier WV | Vermont | Illinois | Provo UT | Chehalis WA | Susie Ck NV |
|---|---|---|---|---|---|---|---|
| ref: per catchment, NWM targets | 0.767 | 0.735 | 0.448 | 0.543 | 0.812 | 0.185 | -2.818 |
| (b) per catchment, budget-scaled targets | 0.760 | 0.691 | 0.509 | 0.535 | 0.802 | 0.186 | -3.015 |
| (a) one set per upstream cluster | 0.751 | 0.739 | 0.510 | 0.538 | 0.835 | 0.179 | -2.718 |
| one set per basin | 0.705 | 0.708 | 0.524 | 0.474 | 0.824 | 0.190 | -2.593 |
| ref, windows swapped | 0.866 | 0.666 | 0.478 | 0.665 | 0.687 | 0.246 | -0.173 |
| NWM itself vs USGS (WY2020-21) | 0.848 | 0.855 | 0.580 | 0.640 | 0.843 | 0.208 | -0.090 |
| NWM itself vs USGS (WY2018-19) | 0.914 | 0.807 | 0.571 | 0.649 | 0.750 | 0.169 | 0.355 |

## Held-out basin total (unrouted), monthly KGE vs USGS

| Variant | Sipsey AL | Greenbrier WV | Vermont | Illinois | Provo UT | Chehalis WA | Susie Ck NV |
|---|---|---|---|---|---|---|---|
| ref: per catchment, NWM targets | 0.896 | 0.419 | 0.325 | 0.729 | 0.840 | 0.257 | 0.376 |
| (b) per catchment, budget-scaled targets | 0.895 | 0.403 | 0.374 | 0.764 | 0.827 | 0.263 | 0.339 |
| (a) one set per upstream cluster | 0.891 | 0.415 | 0.377 | 0.776 | 0.866 | 0.261 | 0.394 |
| one set per basin | 0.886 | 0.421 | 0.391 | 0.765 | 0.843 | 0.263 | 0.435 |
| ref, windows swapped | 0.858 | 0.547 | 0.398 | 0.668 | 0.708 | 0.251 | -0.178 |
| NWM itself vs USGS (WY2020-21) | 0.972 | 0.683 | 0.431 | 0.905 | 0.873 | 0.231 | 0.216 |
| NWM itself vs USGS (WY2018-19) | 0.955 | 0.750 | 0.535 | 0.811 | 0.774 | 0.190 | 0.322 |

## Arid test 1: swap the windows (catchment flow KGE vs NWM, median)

| Basin | ref: calib WY18-19 | ref: held-out WY20-21 | swap: calib WY20-21 | swap: held-out WY18-19 |
|---|---|---|---|---|
| Sipsey AL | 0.853 | 0.836 | 0.857 | 0.830 |
| Greenbrier WV | 0.570 | 0.467 | 0.502 | 0.488 |
| Vermont | 0.578 | 0.542 | 0.606 | 0.500 |
| Illinois | 0.754 | 0.770 | 0.799 | 0.736 |
| Provo UT | 0.907 | 0.834 | 0.880 | 0.804 |
| Chehalis WA | 0.812 | 0.804 | 0.846 | 0.672 |
| Susie Ck NV | 0.225 | -0.590 | -0.227 | -0.232 |


## Reading

Pipeline check: the ref variant repeats run 1's 500-iteration setup with the Rust kernel; held-out
medians agree with the Python run within seed spread (Greenbrier 0.467 vs 0.480, Vermont 0.542 vs
0.538, Susie Ck -0.59 vs -0.63, others within 0.01).

- **Per catchment vs NWM, ref wins everywhere**, as it must: it is the only variant that optimizes that score.
- **(b) budget-scaled targets** fix ET where the targets fail the budget check (Greenbrier ET 1.30 -> 1.02,
  Vermont 1.19 -> 0.97) and fit their own targets well (Greenbrier 0.66), but drift far from NWM per catchment
  (Greenbrier 0.47 -> 0.11, Vermont 0.54 -> 0.29) and gain nothing at cluster scale. Same as the Greenbrier-only test.
- **(a) clusters** also fix ET (Greenbrier 1.03, Vermont 1.02) and close cluster volumes (0.96-0.99 vs ref 0.88-0.89),
  and they give the best cluster-scale flow in exactly the two budget-failing basins (Greenbrier 0.80 vs 0.78,
  Vermont 0.78 vs 0.75). Elsewhere they cost 0.01-0.04 at cluster scale and 0.05-0.1 per catchment.
  This prototype calibrates a lumped cluster and then rerun members, so a true grouped calibration should do at least as well.
- **One set per basin** is worse almost everywhere (Provo 0.69 per catchment, ET 0.57); not a general rule.
- **Arid test 1 (swap)**: at Susie Ck, calibrating ON the drought years only reaches -0.23 on those same years
  (ref reaches 0.23 on its wet calibration years). CFE can't match NWM's per-catchment drought response even when
  fit to it, so the drought failure is not just extrapolation from wet years. Other basins are roughly symmetric.
- **Arid test 3 (one set for Susie Ck)** gives the best basin monthly KGE vs USGS in the drought (0.44 vs ref 0.38, NWM 0.22)
  but catchment KGE -4.1: it fits the outlet volume, not the catchments.
- **Basin total vs the USGS gauge** (unrouted sums): no calibrated variant beats NWM itself, as expected when
  NWM is the target. (a) is at or above ref in 4 of 6 non-arid basins (Vermont monthly 0.38 vs 0.33, Illinois 0.78
  vs 0.73, Provo 0.87 vs 0.84), so grouping does not cost gauge skill.
- [H] For question 11: grouping (a) looks better than rescaling (b). It keeps NWM parity at the scale where NWM's targets
  close their budget, and fixes ET. Worth building properly (shared parameters, summed distributed sim in the objective).
  For question 8: run 4 (10-yr record) tests whether more years help; the swap result suggests they may not, by themselves.
