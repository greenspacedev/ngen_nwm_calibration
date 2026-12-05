# D1.7 check: lake inflow added to VPU 09 targets (2026-12-04)

Mean-level test of `scripts/lake_targets.py`'s rule on VPU 09 (T1 + orphans crosswalk,
`crosswalk_with_orphans.csv`, `reach_means_with_orphans.csv`, WY2017-2021 means). Per lake: added =
max(0, outflow - inflow - lake-reach qlat) x in-region share of its reach length (storage ~0 over 5
years), as one pseudo-reach shared among the catchments holding the lake's reaches. Then
`scripts/qc_accumulate.py` before and after: accumulated NextGen target vs NWM streamflow per flowpath.

- 320 lakes have reaches in VPU 09; 235 add water, 46.4 m3/s in all (85 have residual <= 0 and add nothing).
- Flowpaths with NWM Q > 1 m3/s: ratio outside 0.9-1.1 drops from 592 to 267 of 1,636; median ratio 0.964 -> 0.999.
- The 1,066 of those whose accumulation changes: median 0.929 -> 1.003; within 0.9-1.1 563 -> 888;
  below 0.9 481 -> 99; above 1.1 22 -> 79.
  - Outlets below a lake (985): in band 546 -> 833, above 1.1 18 -> 60.
  - Outlets inside a lake (81, lake reaches; NWM streamflow there is not a clean comparison): median 0.691 -> 1.035.
- Overshoots (79 > 1.1, 39 > 1.2, max 1.54): lakes with a negative residual add nothing rather than
  removing water, so water added upstream can exceed NWM below a losing lake. Not corrected (a target
  can't go negative); flagged here.

Hourly path tested end to end on three VPU 09 lakes (7142570, 7047577, 6658551; 48 catchments,
Oct-Nov 2017): added volume equals the lakes' residual, pseudo-reach weights sum to 1, no NaN or
negative values.
