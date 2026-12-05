# X0.7 sensitivity: exact NWM split instead of the Eckhardt filter

Mask: an hour is base-flow dominant when NWM's qBucket is ≥ 90% (also 80%) of the catchment's T2 target
(qSfcLatRunoff + qBucket), read from the cached NWM CHRTOUT subsets on benchmac (`extract_bucket_mac.py`,
using scripts/calibrate.py `load_target`; it reproduces the bundle target exactly, with median difference 0).
`make_masks.py` writes baseflow-mask-1 files with the same headers as the Eckhardt masks. The tables are from
`scripts/scorecard.py baseflow` on X0.7's scored series, with `--sensitivity` for the threshold-0.8 NWM mask
and the Eckhardt mask.

Result (held-out WY2020–21, 44 basins, 1,651 catchments): by NWM's definition, 97% of hours are base-flow
dominant. NWM surface runoff shows up only in short storm bursts. Of M4's nMAE gain over M2, 85% is on those
hours (Eckhardt mask: 50%). Event hours under the NWM definition carry a very high per-hour error
(nMAE·win 2.1), which neither objective changes much.
