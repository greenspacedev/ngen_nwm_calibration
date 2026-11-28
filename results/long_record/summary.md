# Run 4: 10-year record (WY2013-19 calibration, WY2020-21 held out)

Rust cfe-calib (DDS, kge_et, ET band 10%, 500 its, cold start), 3 seeds; then every run's best
parameters rerun per catchment with the distributed C CFE (native engine) and scored at three
scales against the UNSCALED NWM target. Lumped variants give each member its cluster's (or the
basin's) parameter set. Held-out = the two water years not calibrated on (WY2020-21 except swap).
Means over seeds of medians over catchments / clusters.

Runs evaluated: ref 9, budget 9, clusters 9, basin 9

## Held-out catchment flow KGE vs NWM (median)

| Variant | Greenbrier WV | Provo UT | Susie Ck NV |
|---|---|---|---|
| ref: per catchment, NWM targets | 0.422 | 0.820 | -1.486 |
| (b) per catchment, budget-scaled targets | -0.056 | 0.806 | -1.458 |
| (a) one set per upstream cluster | 0.172 | 0.702 | -1.916 |
| one set per basin | 0.153 | 0.410 | -4.487 |

## Held-out: share of catchments with KGE > 0

| Variant | Greenbrier WV | Provo UT | Susie Ck NV |
|---|---|---|---|
| ref: per catchment, NWM targets | 75% | 98% | 3% |
| (b) per catchment, budget-scaled targets | 48% | 98% | 3% |
| (a) one set per upstream cluster | 59% | 97% | 2% |
| one set per basin | 56% | 89% | 4% |

## Held-out cluster daily KGE vs summed NWM (median over clusters)

Same upstream clusters for every variant, so this compares like with like.

| Variant | Greenbrier WV | Provo UT | Susie Ck NV |
|---|---|---|---|
| ref: per catchment, NWM targets | 0.777 | 0.894 | -0.927 |
| (b) per catchment, budget-scaled targets | 0.752 | 0.913 | -0.801 |
| (a) one set per upstream cluster | 0.792 | 0.774 | -0.437 |
| one set per basin | 0.789 | 0.507 | -1.739 |

## Held-out cluster volume ratio vs NWM (median)

| Variant | Greenbrier WV | Provo UT | Susie Ck NV |
|---|---|---|---|
| ref: per catchment, NWM targets | 0.91 | 1.03 | 0.73 |
| (b) per catchment, budget-scaled targets | 1.07 | 1.01 | 0.63 |
| (a) one set per upstream cluster | 1.03 | 1.15 | 0.42 |
| one set per basin | 1.06 | 1.35 | 0.80 |

## Held-out catchment ET ratio vs NWM (median)

| Variant | Greenbrier WV | Provo UT | Susie Ck NV |
|---|---|---|---|
| ref: per catchment, NWM targets | 1.28 | 0.70 | 0.76 |
| (b) per catchment, budget-scaled targets | 0.91 | 0.70 | 0.76 |
| (a) one set per upstream cluster | 0.97 | 0.60 | 0.76 |
| one set per basin | 0.93 | 0.41 | 0.77 |

## Calibration-window catchment flow KGE vs NWM (median)

| Variant | Greenbrier WV | Provo UT | Susie Ck NV |
|---|---|---|---|
| ref: per catchment, NWM targets | 0.550 | 0.872 | 0.282 |
| (b) per catchment, budget-scaled targets | 0.137 | 0.831 | 0.160 |
| (a) one set per upstream cluster | 0.231 | 0.749 | 0.137 |
| one set per basin | 0.202 | 0.648 | 0.091 |

## Budget variant: held-out catchment KGE vs its own scaled targets

| Variant | Greenbrier WV | Provo UT | Susie Ck NV |
|---|---|---|---|
| (b) per catchment, budget-scaled targets | 0.649 | 0.832 | -1.374 |

## Held-out basin total (unrouted), daily KGE vs USGS

| Variant | Greenbrier WV | Provo UT | Susie Ck NV |
|---|---|---|---|
| ref: per catchment, NWM targets | 0.724 | 0.890 | -2.575 |
| (b) per catchment, budget-scaled targets | 0.641 | 0.889 | -2.726 |
| (a) one set per upstream cluster | 0.714 | 0.835 | -1.913 |
| one set per basin | 0.711 | 0.625 | -2.913 |
| NWM itself vs USGS (WY2020-21) | 0.855 | 0.843 | -0.090 |

## Held-out basin total (unrouted), monthly KGE vs USGS

| Variant | Greenbrier WV | Provo UT | Susie Ck NV |
|---|---|---|---|
| ref: per catchment, NWM targets | 0.410 | 0.921 | 0.419 |
| (b) per catchment, budget-scaled targets | 0.377 | 0.919 | 0.399 |
| (a) one set per upstream cluster | 0.395 | 0.835 | 0.388 |
| one set per basin | 0.385 | 0.614 | 0.152 |
| NWM itself vs USGS (WY2020-21) | 0.683 | 0.873 | 0.216 |


## Run 4 vs run 3 (same held-out years WY2020-21)

Run 3 calibrated on WY2018-19 (5-yr record); run 4 on WY2013-19 (10-yr record). Same variants,
objective, 500 its, 3 seeds. Held-out catchment flow KGE vs NWM, mean of seed medians
(seed range in brackets for ref):

| Variant | Greenbrier WV 5yr / 10yr | Provo UT 5yr / 10yr | Susie Ck NV 5yr / 10yr |
|---|---|---|---|
| ref | 0.467 [0.46-0.49] / 0.422 [0.42-0.43] | 0.834 / 0.820 | -0.59 [-0.61..-0.58] / -1.49 [-1.74..-1.05] |
| (b) budget-scaled | 0.109 / -0.056 | 0.814 / 0.806 | -0.77 / -1.46 |
| (a) clusters | 0.212 / 0.172 | 0.788 / 0.702 | -1.07 / -1.92 |
| one set per basin | 0.207 / 0.153 | 0.687 / 0.410 | -4.15 / -4.49 |

Held-out cluster daily KGE, ref: Greenbrier 0.78 / 0.78, Provo 0.89 / 0.89, Susie -0.52 / -0.93;
clusters variant at Susie -0.46 / -0.44. Calibration-window scores rise at Susie (ref 0.23 -> 0.28,
clusters -0.20 -> 0.14) because the longer window spans wet and dry years.

## Reading

- **A longer record does not help held-out skill.** Every variant in every basin is equal or worse
  on WY2020-21 with 7 calibration years than with 2, and the drops at Greenbrier and Susie are
  outside the seed range.
- **Arid (open question 8):** the longer record makes Susie Ck worse per catchment (-0.59 -> -1.49).
  [H] Seven mostly wetter years fit parameters to average conditions; the held-out drought (a third
  of normal flow) is further from that than WY2018-19 was. Basin monthly KGE vs USGS stays ~0.4
  (above NWM's 0.22), so the basin-scale picture is unchanged. "Longer record" is ruled out as the
  arid fix; basin-scale acceptance or regionalization remain.
- **Lumped variants lose more with the long record** (Provo basin-set 0.69 -> 0.41): one parameter
  set spread over more varied years fits each catchment worse.
- Practical: the 10-yr runs cost ~2x per iteration; for calibration windows, 2-3 recent years are
  enough here. Spin-up (WY2012) is still needed.
