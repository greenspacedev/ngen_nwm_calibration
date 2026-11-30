#!/bin/bash
# Copy the small result files of every sweep run (and each basin's target QA table) from the Mac.
# usage: scripts/brief/sync_sweep.sh <local results folder>
set -euo pipefail
OUT=${1:?usage: sync_sweep.sh <local results folder>}
mkdir -p "$OUT/_targets"
rsync -a --prune-empty-dirs --include='*/' \
  --include='state.json' --include='classify.json' --include='eval.json' --include='eval*.csv' \
  --include='summary.json' --include='summary.md' --include='best_params.csv' --include='baseline_swe.csv' \
  --include='screen/sensitivity_*.csv' --include='screen/selected.txt' --exclude='*' \
  --exclude='work/' --exclude='bundle/' \
  benchmac:cal/ngencal/workspace/runs/sweep-'*' "$OUT/"
for d in "$OUT"/sweep-*; do
  g=${d##*/sweep-}
  [ -f "$OUT/_targets/$g/target_check.csv" ] && continue
  mkdir -p "$OUT/_targets/$g"
  scp -q "benchmac:cal/ngencal/workspace/data/nwm/gage-${g}_WY2017-2021/target_check.csv" "$OUT/_targets/$g/" || echo "no target_check for $g"
done
echo "$(ls -d "$OUT"/sweep-* | wc -l) runs in $OUT"
