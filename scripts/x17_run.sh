#!/usr/bin/env bash
# X1.7: 7 run-3 basins x 4 arms (c, a, ac, w) x 3 seeds with cfe-calib cluster. Run from the repo root.
# Inputs: runs/x17/in_<gage>/ (scripts/surface_groups.py + lambda_<arm>.csv). Outputs: runs/x17/<arm>_s<seed>_<gage>/.
set -euo pipefail
BIN=${BIN:-rust/target/release/cfe-calib}
CFG=${CFG:-config/x17/x17.toml}
jobs=()
for g in 02450250 03180500 04296000 05592050 10154200 12020000 10321590; do
  for arm in c a ac w; do
    for s in 1 2 3; do jobs+=("$g $arm $s"); done
  done
done
printf '%s\n' "${jobs[@]}" | xargs -P 4 -L 1 bash -c '
  g=$0 arm=$1 s=$2
  "$BIN" cluster "$CFG" --bundle runs/bundles/stage2_$g --inputs runs/x17/in_$g \
    --lambdas runs/x17/in_$g/lambda_$arm.csv --out runs/x17/${arm}_s${s}_$g --seed $s --threads 3 --heldout-start 2019-10-01 --heldout-end "2021-09-30 23:00"'
