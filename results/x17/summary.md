# X1.7: grouped calibration of the surface part (held-out WY2020-21)

7 run-3 basins x 4 arms x 3 seeds, M4 objective, 500 DDS its per catchment, Rust `cfe-calib cluster`.
Means over seeds of medians. nMAE: lower is better (vs NWM qSfcLatRunoff + qBucket). Flagged = surface
depth < 0.1x or > 5x the basin median. Bounds = share of the 13 params within 2% of a range limit.

Flagged catchments: Sipsey AL 1/31, Greenbrier WV 11/58, Vermont 4/30, Illinois 0/34, Provo UT 7/53, Chehalis WA 0/19, Susie Ck NV 1/67

## Catchment nMAE (all)

| Arm | Sipsey AL | Greenbrier WV | Vermont | Illinois | Provo UT | Chehalis WA | Susie Ck NV | median |
|---|---|---|---|---|---|---|---|---|
| c: per catchment | 0.510 | 0.614 | 0.568 | 0.711 | 0.310 | 0.293 | 1.108 | 0.568 |
| m, loose cut 0.05x/10x | 0.508 | 0.631 | 0.571 | 0.711 | 0.314 | 0.293 | 1.117 | 0.571 |
| m: flagged members only | 0.508 | 0.646 | 0.573 | 0.711 | 0.318 | 0.293 | 1.117 | 0.573 |
| m, tight cut 0.2x/3x | 0.508 | 0.686 | 0.556 | 0.711 | 0.315 | 0.286 | 1.095 | 0.556 |
| a+c: clusters around flagged | 0.512 | 0.825 | 0.621 | 0.711 | 0.324 | 0.293 | 1.121 | 0.621 |
| w: flagged 50/50 | 0.512 | 0.638 | 0.572 | 0.711 | 0.319 | 0.293 | 1.109 | 0.572 |
| a: clusters everywhere | 0.705 | 1.064 | 0.677 | 0.906 | 0.335 | 0.365 | 1.004 | 0.705 |

## Catchment nMAE (flagged)

| Arm | Sipsey AL | Greenbrier WV | Vermont | Illinois | Provo UT | Chehalis WA | Susie Ck NV | median |
|---|---|---|---|---|---|---|---|---|
| c: per catchment | 1.467 | 0.902 | 0.680 |  | 0.313 |  | 0.804 | 0.804 |
| m, loose cut 0.05x/10x | 4.613 | 3.664 | 0.709 |  | 0.341 |  | 0.890 | 0.890 |
| m: flagged members only | 4.613 | 4.679 | 0.982 |  | 0.343 |  | 0.890 | 0.982 |
| m, tight cut 0.2x/3x | 4.613 | 4.827 | 0.985 |  | 0.341 |  | 0.860 | 0.985 |
| a+c: clusters around flagged | 3.939 | 4.498 | 0.674 |  | 0.361 |  | 0.824 | 0.824 |
| w: flagged 50/50 | 1.381 | 0.809 | 0.573 |  | 0.336 |  | 0.860 | 0.809 |
| a: clusters everywhere | 3.939 | 4.498 | 0.674 |  | 0.361 |  | 0.824 | 0.824 |

## Catchment nMAE (unflagged)

| Arm | Sipsey AL | Greenbrier WV | Vermont | Illinois | Provo UT | Chehalis WA | Susie Ck NV | median |
|---|---|---|---|---|---|---|---|---|
| c: per catchment | 0.508 | 0.606 | 0.534 | 0.711 | 0.310 | 0.293 | 1.114 | 0.534 |
| m, loose cut 0.05x/10x | 0.507 | 0.606 | 0.537 | 0.711 | 0.311 | 0.293 | 1.121 | 0.537 |
| m: flagged members only | 0.507 | 0.612 | 0.518 | 0.711 | 0.314 | 0.293 | 1.121 | 0.518 |
| m, tight cut 0.2x/3x | 0.507 | 0.644 | 0.501 | 0.711 | 0.310 | 0.286 | 1.099 | 0.507 |
| a+c: clusters around flagged | 0.509 | 0.743 | 0.590 | 0.711 | 0.320 | 0.293 | 1.122 | 0.590 |
| w: flagged 50/50 | 0.507 | 0.624 | 0.570 | 0.711 | 0.318 | 0.293 | 1.112 | 0.570 |
| a: clusters everywhere | 0.702 | 0.896 | 0.681 | 0.906 | 0.338 | 0.365 | 1.005 | 0.702 |

## Catchment KGE (all)

| Arm | Sipsey AL | Greenbrier WV | Vermont | Illinois | Provo UT | Chehalis WA | Susie Ck NV | median |
|---|---|---|---|---|---|---|---|---|
| c: per catchment | 0.756 | 0.409 | 0.449 | 0.719 | 0.761 | 0.790 | -0.368 | 0.719 |
| m, loose cut 0.05x/10x | 0.756 | 0.418 | 0.437 | 0.719 | 0.749 | 0.790 | -0.340 | 0.719 |
| m: flagged members only | 0.756 | 0.407 | 0.419 | 0.719 | 0.753 | 0.790 | -0.340 | 0.719 |
| m, tight cut 0.2x/3x | 0.756 | 0.377 | 0.427 | 0.719 | 0.748 | 0.816 | -0.345 | 0.719 |
| a+c: clusters around flagged | 0.738 | 0.079 | 0.258 | 0.719 | 0.737 | 0.790 | -0.335 | 0.719 |
| w: flagged 50/50 | 0.750 | 0.364 | 0.349 | 0.719 | 0.750 | 0.790 | -0.334 | 0.719 |
| a: clusters everywhere | 0.443 | -0.003 | 0.106 | 0.459 | 0.712 | 0.691 | -0.333 | 0.443 |

## Cluster nMAE

| Arm | Sipsey AL | Greenbrier WV | Vermont | Illinois | Provo UT | Chehalis WA | Susie Ck NV | median |
|---|---|---|---|---|---|---|---|---|
| c: per catchment | 0.389 | 0.443 | 0.354 | 0.581 | 0.258 | 0.247 | 1.003 | 0.389 |
| m, loose cut 0.05x/10x | 0.389 | 0.437 | 0.354 | 0.581 | 0.256 | 0.247 | 1.003 | 0.389 |
| m: flagged members only | 0.389 | 0.445 | 0.360 | 0.581 | 0.262 | 0.247 | 1.003 | 0.389 |
| m, tight cut 0.2x/3x | 0.389 | 0.438 | 0.355 | 0.581 | 0.257 | 0.240 | 0.995 | 0.389 |
| a+c: clusters around flagged | 0.383 | 0.438 | 0.355 | 0.581 | 0.270 | 0.247 | 1.003 | 0.383 |
| w: flagged 50/50 | 0.389 | 0.450 | 0.356 | 0.581 | 0.268 | 0.247 | 1.003 | 0.389 |
| a: clusters everywhere | 0.395 | 0.432 | 0.358 | 0.623 | 0.288 | 0.235 | 0.886 | 0.395 |

## Basin-sum nMAE

| Arm | Sipsey AL | Greenbrier WV | Vermont | Illinois | Provo UT | Chehalis WA | Susie Ck NV | median |
|---|---|---|---|---|---|---|---|---|
| c: per catchment | 0.341 | 0.395 | 0.326 | 0.537 | 0.227 | 0.221 | 0.965 | 0.341 |
| m, loose cut 0.05x/10x | 0.338 | 0.391 | 0.321 | 0.537 | 0.226 | 0.221 | 0.948 | 0.338 |
| m: flagged members only | 0.338 | 0.396 | 0.314 | 0.537 | 0.224 | 0.221 | 0.948 | 0.338 |
| m, tight cut 0.2x/3x | 0.338 | 0.389 | 0.316 | 0.537 | 0.224 | 0.215 | 0.915 | 0.338 |
| a+c: clusters around flagged | 0.337 | 0.389 | 0.312 | 0.537 | 0.239 | 0.221 | 0.941 | 0.337 |
| w: flagged 50/50 | 0.339 | 0.404 | 0.315 | 0.537 | 0.229 | 0.221 | 0.944 | 0.339 |
| a: clusters everywhere | 0.340 | 0.392 | 0.323 | 0.557 | 0.265 | 0.219 | 0.915 | 0.340 |

## Basin-sum volume ratio

| Arm | Sipsey AL | Greenbrier WV | Vermont | Illinois | Provo UT | Chehalis WA | Susie Ck NV | median |
|---|---|---|---|---|---|---|---|---|
| c: per catchment | 0.880 | 0.834 | 0.850 | 0.832 | 0.885 | 1.015 | 0.504 | 0.850 |
| m, loose cut 0.05x/10x | 0.890 | 0.881 | 0.865 | 0.832 | 0.886 | 1.015 | 0.547 | 0.881 |
| m: flagged members only | 0.890 | 0.897 | 0.872 | 0.832 | 0.883 | 1.015 | 0.547 | 0.883 |
| m, tight cut 0.2x/3x | 0.890 | 0.919 | 0.899 | 0.832 | 0.875 | 1.014 | 0.531 | 0.890 |
| a+c: clusters around flagged | 0.883 | 0.942 | 0.887 | 0.832 | 0.842 | 1.015 | 0.560 | 0.883 |
| w: flagged 50/50 | 0.875 | 0.855 | 0.858 | 0.832 | 0.866 | 1.015 | 0.547 | 0.858 |
| a: clusters everywhere | 0.871 | 0.971 | 0.876 | 0.878 | 0.775 | 1.004 | 0.718 | 0.876 |

## ET ratio (all)

| Arm | Sipsey AL | Greenbrier WV | Vermont | Illinois | Provo UT | Chehalis WA | Susie Ck NV | median |
|---|---|---|---|---|---|---|---|---|
| c: per catchment | 1.160 | 1.365 | 1.197 | 1.120 | 0.814 | 1.220 | 0.772 | 1.160 |
| m, loose cut 0.05x/10x | 1.156 | 1.220 | 1.144 | 1.120 | 0.817 | 1.220 | 0.767 | 1.144 |
| m: flagged members only | 1.156 | 1.185 | 1.117 | 1.120 | 0.818 | 1.220 | 0.767 | 1.120 |
| m, tight cut 0.2x/3x | 1.156 | 1.031 | 1.068 | 1.120 | 0.826 | 1.224 | 0.765 | 1.068 |
| a+c: clusters around flagged | 1.159 | 1.079 | 1.071 | 1.120 | 0.849 | 1.220 | 0.767 | 1.079 |
| w: flagged 50/50 | 1.160 | 1.278 | 1.165 | 1.120 | 0.838 | 1.220 | 0.767 | 1.160 |
| a: clusters everywhere | 1.161 | 1.030 | 1.075 | 1.067 | 0.892 | 1.263 | 0.758 | 1.067 |

## ET ratio (flagged)

| Arm | Sipsey AL | Greenbrier WV | Vermont | Illinois | Provo UT | Chehalis WA | Susie Ck NV | median |
|---|---|---|---|---|---|---|---|---|
| c: per catchment | 1.308 | 1.624 | 1.184 |  | 0.794 |  | 0.745 | 1.184 |
| m, loose cut 0.05x/10x | 1.061 | 0.925 | 0.954 |  | 0.816 |  | 0.758 | 0.925 |
| m: flagged members only | 1.061 | 0.898 | 0.957 |  | 0.819 |  | 0.758 | 0.898 |
| m, tight cut 0.2x/3x | 1.061 | 0.890 | 0.989 |  | 0.819 |  | 0.744 | 0.890 |
| a+c: clusters around flagged | 1.147 | 1.052 | 1.034 |  | 0.863 |  | 0.748 | 1.034 |
| w: flagged 50/50 | 1.308 | 1.631 | 1.082 |  | 0.842 |  | 0.745 | 1.082 |
| a: clusters everywhere | 1.147 | 1.052 | 1.034 |  | 0.863 |  | 0.748 | 1.034 |

## Params at bounds (all)

| Arm | Sipsey AL | Greenbrier WV | Vermont | Illinois | Provo UT | Chehalis WA | Susie Ck NV | median |
|---|---|---|---|---|---|---|---|---|
| c: per catchment | 0.103 | 0.177 | 0.172 | 0.192 | 0.114 | 0.148 | 0.119 | 0.148 |
| m, loose cut 0.05x/10x | 0.105 | 0.160 | 0.161 | 0.192 | 0.118 | 0.148 | 0.131 | 0.148 |
| m: flagged members only | 0.105 | 0.152 | 0.155 | 0.192 | 0.118 | 0.148 | 0.131 | 0.148 |
| m, tight cut 0.2x/3x | 0.105 | 0.145 | 0.151 | 0.192 | 0.124 | 0.143 | 0.141 | 0.143 |
| a+c: clusters around flagged | 0.099 | 0.162 | 0.153 | 0.192 | 0.124 | 0.148 | 0.141 | 0.148 |
| w: flagged 50/50 | 0.106 | 0.159 | 0.163 | 0.192 | 0.125 | 0.148 | 0.140 | 0.148 |
| a: clusters everywhere | 0.089 | 0.160 | 0.168 | 0.127 | 0.131 | 0.130 | 0.150 | 0.131 |

## Params at bounds (flagged)

| Arm | Sipsey AL | Greenbrier WV | Vermont | Illinois | Provo UT | Chehalis WA | Susie Ck NV | median |
|---|---|---|---|---|---|---|---|---|
| c: per catchment | 0.256 | 0.235 | 0.186 |  | 0.154 |  | 0.256 | 0.235 |
| m, loose cut 0.05x/10x | 0.077 | 0.166 | 0.141 |  | 0.158 |  | 0.256 | 0.158 |
| m: flagged members only | 0.077 | 0.142 | 0.147 |  | 0.139 |  | 0.256 | 0.142 |
| m, tight cut 0.2x/3x | 0.077 | 0.152 | 0.128 |  | 0.150 |  | 0.179 | 0.150 |
| a+c: clusters around flagged | 0.103 | 0.166 | 0.179 |  | 0.147 |  | 0.231 | 0.166 |
| w: flagged 50/50 | 0.231 | 0.203 | 0.224 |  | 0.165 |  | 0.282 | 0.224 |
| a: clusters everywhere | 0.103 | 0.166 | 0.179 |  | 0.147 |  | 0.231 | 0.166 |

## Params at bounds (starved < 0.1x)

| Arm | Sipsey AL | Greenbrier WV | Vermont | Illinois | Provo UT | Chehalis WA | Susie Ck NV | median |
|---|---|---|---|---|---|---|---|---|
| c: per catchment | 0.256 | 0.251 | 0.167 |  | 0.141 |  | 0.256 | 0.251 |
| m, loose cut 0.05x/10x | 0.077 | 0.165 | 0.077 |  | 0.145 |  | 0.256 | 0.145 |
| m: flagged members only | 0.077 | 0.134 | 0.090 |  | 0.154 |  | 0.256 | 0.134 |
| m, tight cut 0.2x/3x | 0.077 | 0.145 | 0.090 |  | 0.167 |  | 0.179 | 0.145 |
| a+c: clusters around flagged | 0.103 | 0.171 | 0.167 |  | 0.154 |  | 0.231 | 0.167 |
| w: flagged 50/50 | 0.231 | 0.225 | 0.244 |  | 0.162 |  | 0.282 | 0.231 |
| a: clusters everywhere | 0.103 | 0.171 | 0.167 |  | 0.154 |  | 0.231 | 0.167 |

