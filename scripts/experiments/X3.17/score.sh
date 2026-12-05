#!/usr/bin/env bash
# X3.17 scoring: every arm on the t2m4 bundles, calibration + held-out windows, with per-catchment series
# for the base-flow / event split (X0.7). QA flags from the Mac's t2m4 scorecard (target_check isn't here).
#   score.sh <main checkout> <work dir> <scored out dir> <kernel>
set -eu
MAIN=$1; WORK=$2; OUT=$3; K=$4
G=01052500,01510000,08378500,02014000,02092500,02312200,03180500,03340800,04197100,05592050,07145700
T2="$MAIN/runs/x04_t2/t2m4-{gage}"
SC=(uv run --no-project --python 3.12 --with numpy --with pandas python scripts/scorecard.py score
    --gages $G --kernel "$K" --out "$OUT" --threads 4 --series --bundle-from "$T2" --qa-from "$MAIN/runs/x04_t2/score/t2m4/{gage}")
"${SC[@]}" --arm "M4=$T2"
for s in 1 2 3; do "${SC[@]}" --arm "M4s$s=$T2/calibrate/seed$s"; done
for a in M4r M4rb PP PPc; do "${SC[@]}" --arm "$a=$WORK/arms/$a/{gage}"; done
