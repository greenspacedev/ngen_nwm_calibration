#!/bin/bash
# Copy the small result files of every sweep run (and each basin's target QA table) from the machine
# that ran the sweep.
# usage: scripts/brief/sync_sweep.sh <remote workspace> <local results folder>
#   <remote workspace>: the ngencal workspace as an rsync source, e.g. host:path/to/workspace
#                       (a local path also works)
set -euo pipefail
SRC=${1:?usage: sync_sweep.sh <remote workspace> <local results folder>}
OUT=${2:?usage: sync_sweep.sh <remote workspace> <local results folder>}
mkdir -p "$OUT/_targets"
rsync -a --prune-empty-dirs \
  --include='/sweep-*/' --exclude='/*' --exclude='work/' --exclude='bundle/' --include='*/' \
  --include='state.json' --include='classify.json' --include='eval.json' --include='eval*.csv' \
  --include='summary.json' --include='summary.md' --include='best_params.csv' --include='baseline_swe.csv' \
  --include='screen/sensitivity_*.csv' --include='screen/selected.txt' --exclude='*' \
  "$SRC/runs/" "$OUT/"
for d in "$OUT"/sweep-*; do
  g=${d##*/sweep-}
  [ -f "$OUT/_targets/$g/target_check.csv" ] && continue
  mkdir -p "$OUT/_targets/$g"
  rsync -a "$SRC/data/nwm/gage-${g}_WY2017-2021/target_check.csv" "$OUT/_targets/$g/" || echo "no target_check for $g"
done
echo "$(ls -d "$OUT"/sweep-* | wc -l) runs in $OUT"
