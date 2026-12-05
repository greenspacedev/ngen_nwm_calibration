# X1.7: grouped calibration of the surface part (held-out WY2020-21)

7 run-3 basins x 4 arms x 3 seeds, M4 objective, 500 DDS its per catchment, Rust `cfe-calib cluster`.
Means over seeds of medians. nMAE: lower is better (vs NWM qSfcLatRunoff + qBucket). Flagged = surface
depth < 0.1x or > 5x the basin median. Bounds = share of the 13 params within 2% of a range limit.

Flagged catchments: Sipsey AL 1/31, Greenbrier WV 11/58, Vermont 4/30, Illinois 0/34, Provo UT 7/53, Chehalis WA 0/19, Susie Ck NV 1/67

## Catchment nMAE (all)

| Arm | Sipsey AL | Greenbrier WV | Vermont | Illinois | Provo UT | Chehalis WA | Susie Ck NV | median |
|---|---|---|---|---|---|---|---|---|
| c: per catchment | 0.532 | 0.614 | 0.568 | 0.711 | 0.343 | 0.293 | 1.108 | 0.568 |
| m: flagged members only | 0.533 | 0.646 | 0.573 | 0.711 | 0.331 | 0.293 | 1.117 | 0.573 |
| a+c: clusters around flagged | 0.544 | 0.825 | 0.621 | 0.711 | 0.349 | 0.293 | 1.121 | 0.621 |
| w: flagged 50/50 | 0.542 | 0.638 | 0.572 | 0.711 | 0.338 | 0.293 | 1.109 | 0.572 |
| a: clusters everywhere | 0.700 | 1.064 | 0.677 | 0.906 | 0.354 | 0.365 | 1.004 | 0.700 |

## Catchment nMAE (flagged)

| Arm | Sipsey AL | Greenbrier WV | Vermont | Illinois | Provo UT | Chehalis WA | Susie Ck NV | median |
|---|---|---|---|---|---|---|---|---|
| c: per catchment | 1.404 | 0.902 | 0.680 |  | 0.363 |  | 0.804 | 0.804 |
| m: flagged members only | 4.468 | 4.679 | 0.982 |  | 0.333 |  | 0.890 | 0.982 |
| a+c: clusters around flagged | 4.157 | 4.498 | 0.674 |  | 0.383 |  | 0.824 | 0.824 |
| w: flagged 50/50 | 1.776 | 0.809 | 0.573 |  | 0.320 |  | 0.860 | 0.809 |
| a: clusters everywhere | 4.157 | 4.498 | 0.674 |  | 0.383 |  | 0.824 | 0.824 |

## Catchment nMAE (unflagged)

| Arm | Sipsey AL | Greenbrier WV | Vermont | Illinois | Provo UT | Chehalis WA | Susie Ck NV | median |
|---|---|---|---|---|---|---|---|---|
| c: per catchment | 0.528 | 0.606 | 0.534 | 0.711 | 0.341 | 0.293 | 1.114 | 0.534 |
| m: flagged members only | 0.529 | 0.612 | 0.518 | 0.711 | 0.331 | 0.293 | 1.121 | 0.529 |
| a+c: clusters around flagged | 0.539 | 0.743 | 0.590 | 0.711 | 0.347 | 0.293 | 1.122 | 0.590 |
| w: flagged 50/50 | 0.537 | 0.624 | 0.570 | 0.711 | 0.341 | 0.293 | 1.112 | 0.570 |
| a: clusters everywhere | 0.692 | 0.896 | 0.681 | 0.906 | 0.355 | 0.365 | 1.005 | 0.692 |

## Catchment KGE (all)

| Arm | Sipsey AL | Greenbrier WV | Vermont | Illinois | Provo UT | Chehalis WA | Susie Ck NV | median |
|---|---|---|---|---|---|---|---|---|
| c: per catchment | 0.768 | 0.409 | 0.449 | 0.719 | 0.731 | 0.790 | -0.368 | 0.719 |
| m: flagged members only | 0.768 | 0.407 | 0.419 | 0.719 | 0.744 | 0.790 | -0.340 | 0.719 |
| a+c: clusters around flagged | 0.755 | 0.079 | 0.258 | 0.719 | 0.719 | 0.790 | -0.335 | 0.719 |
| w: flagged 50/50 | 0.763 | 0.364 | 0.349 | 0.719 | 0.739 | 0.790 | -0.334 | 0.719 |
| a: clusters everywhere | 0.439 | -0.003 | 0.106 | 0.459 | 0.682 | 0.691 | -0.333 | 0.439 |

## Cluster nMAE

| Arm | Sipsey AL | Greenbrier WV | Vermont | Illinois | Provo UT | Chehalis WA | Susie Ck NV | median |
|---|---|---|---|---|---|---|---|---|
| c: per catchment | 0.395 | 0.443 | 0.354 | 0.581 | 0.264 | 0.247 | 1.003 | 0.395 |
| m: flagged members only | 0.397 | 0.445 | 0.360 | 0.581 | 0.265 | 0.247 | 1.003 | 0.397 |
| a+c: clusters around flagged | 0.404 | 0.438 | 0.355 | 0.581 | 0.286 | 0.247 | 1.003 | 0.404 |
| w: flagged 50/50 | 0.407 | 0.450 | 0.356 | 0.581 | 0.277 | 0.247 | 1.003 | 0.407 |
| a: clusters everywhere | 0.412 | 0.432 | 0.358 | 0.623 | 0.322 | 0.235 | 0.886 | 0.412 |

## Basin-sum nMAE

| Arm | Sipsey AL | Greenbrier WV | Vermont | Illinois | Provo UT | Chehalis WA | Susie Ck NV | median |
|---|---|---|---|---|---|---|---|---|
| c: per catchment | 0.339 | 0.395 | 0.326 | 0.537 | 0.238 | 0.221 | 0.965 | 0.339 |
| m: flagged members only | 0.337 | 0.396 | 0.314 | 0.537 | 0.231 | 0.221 | 0.948 | 0.337 |
| a+c: clusters around flagged | 0.338 | 0.389 | 0.312 | 0.537 | 0.256 | 0.221 | 0.941 | 0.338 |
| w: flagged 50/50 | 0.336 | 0.404 | 0.315 | 0.537 | 0.241 | 0.221 | 0.944 | 0.336 |
| a: clusters everywhere | 0.354 | 0.392 | 0.323 | 0.557 | 0.295 | 0.219 | 0.915 | 0.354 |

## Basin-sum volume ratio

| Arm | Sipsey AL | Greenbrier WV | Vermont | Illinois | Provo UT | Chehalis WA | Susie Ck NV | median |
|---|---|---|---|---|---|---|---|---|
| c: per catchment | 0.872 | 0.834 | 0.850 | 0.832 | 0.839 | 1.015 | 0.504 | 0.839 |
| m: flagged members only | 0.882 | 0.897 | 0.872 | 0.832 | 0.846 | 1.015 | 0.547 | 0.872 |
| a+c: clusters around flagged | 0.876 | 0.942 | 0.887 | 0.832 | 0.796 | 1.015 | 0.560 | 0.876 |
| w: flagged 50/50 | 0.871 | 0.855 | 0.858 | 0.832 | 0.824 | 1.015 | 0.547 | 0.855 |
| a: clusters everywhere | 0.867 | 0.971 | 0.876 | 0.878 | 0.739 | 1.004 | 0.718 | 0.876 |

## ET ratio (all)

| Arm | Sipsey AL | Greenbrier WV | Vermont | Illinois | Provo UT | Chehalis WA | Susie Ck NV | median |
|---|---|---|---|---|---|---|---|---|
| c: per catchment | 1.169 | 1.365 | 1.197 | 1.120 | 0.867 | 1.220 | 0.772 | 1.169 |
| m: flagged members only | 1.167 | 1.185 | 1.117 | 1.120 | 0.842 | 1.220 | 0.767 | 1.120 |
| a+c: clusters around flagged | 1.167 | 1.079 | 1.071 | 1.120 | 0.869 | 1.220 | 0.767 | 1.079 |
| w: flagged 50/50 | 1.169 | 1.278 | 1.165 | 1.120 | 0.851 | 1.220 | 0.767 | 1.165 |
| a: clusters everywhere | 1.156 | 1.030 | 1.075 | 1.067 | 0.919 | 1.263 | 0.758 | 1.067 |

## ET ratio (flagged)

| Arm | Sipsey AL | Greenbrier WV | Vermont | Illinois | Provo UT | Chehalis WA | Susie Ck NV | median |
|---|---|---|---|---|---|---|---|---|
| c: per catchment | 1.308 | 1.624 | 1.184 |  | 0.965 |  | 0.745 | 1.184 |
| m: flagged members only | 1.070 | 0.898 | 0.957 |  | 0.826 |  | 0.758 | 0.898 |
| a+c: clusters around flagged | 1.137 | 1.052 | 1.034 |  | 0.807 |  | 0.748 | 1.034 |
| w: flagged 50/50 | 1.308 | 1.631 | 1.082 |  | 0.801 |  | 0.745 | 1.082 |
| a: clusters everywhere | 1.137 | 1.052 | 1.034 |  | 0.807 |  | 0.748 | 1.034 |

## Params at bounds (all)

| Arm | Sipsey AL | Greenbrier WV | Vermont | Illinois | Provo UT | Chehalis WA | Susie Ck NV | median |
|---|---|---|---|---|---|---|---|---|
| c: per catchment | 0.111 | 0.177 | 0.172 | 0.192 | 0.175 | 0.148 | 0.119 | 0.172 |
| m: flagged members only | 0.108 | 0.152 | 0.155 | 0.192 | 0.153 | 0.148 | 0.131 | 0.152 |
| a+c: clusters around flagged | 0.110 | 0.162 | 0.153 | 0.192 | 0.159 | 0.148 | 0.141 | 0.153 |
| w: flagged 50/50 | 0.116 | 0.159 | 0.163 | 0.192 | 0.154 | 0.148 | 0.140 | 0.154 |
| a: clusters everywhere | 0.090 | 0.160 | 0.168 | 0.127 | 0.139 | 0.130 | 0.150 | 0.139 |

## Params at bounds (flagged)

| Arm | Sipsey AL | Greenbrier WV | Vermont | Illinois | Provo UT | Chehalis WA | Susie Ck NV | median |
|---|---|---|---|---|---|---|---|---|
| c: per catchment | 0.256 | 0.235 | 0.186 |  | 0.198 |  | 0.256 | 0.235 |
| m: flagged members only | 0.128 | 0.142 | 0.147 |  | 0.103 |  | 0.256 | 0.142 |
| a+c: clusters around flagged | 0.128 | 0.166 | 0.179 |  | 0.150 |  | 0.231 | 0.166 |
| w: flagged 50/50 | 0.359 | 0.203 | 0.224 |  | 0.125 |  | 0.282 | 0.224 |
| a: clusters everywhere | 0.128 | 0.166 | 0.179 |  | 0.150 |  | 0.231 | 0.166 |

## Params at bounds (starved < 0.1x)

| Arm | Sipsey AL | Greenbrier WV | Vermont | Illinois | Provo UT | Chehalis WA | Susie Ck NV | median |
|---|---|---|---|---|---|---|---|---|
| c: per catchment | 0.256 | 0.251 | 0.167 |  | 0.192 |  | 0.256 | 0.251 |
| m: flagged members only | 0.128 | 0.134 | 0.090 |  | 0.107 |  | 0.256 | 0.128 |
| a+c: clusters around flagged | 0.128 | 0.171 | 0.167 |  | 0.162 |  | 0.231 | 0.167 |
| w: flagged 50/50 | 0.359 | 0.225 | 0.244 |  | 0.128 |  | 0.282 | 0.244 |
| a: clusters everywhere | 0.128 | 0.171 | 0.167 |  | 0.162 |  | 0.231 | 0.167 |

