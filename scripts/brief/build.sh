#!/bin/bash
# Build the brief: figures, tables, facts and the PDF.
# usage: scripts/brief/build.sh <synced sweep results> <sweep basin list csv> <out folder> <variant dir>
#   <variant dir>: the all-13 run (synced), with variant/ (best params per basin), eval/ (rerun_eval.py)
#   and tests/ (test1_summary.csv, test2_summary.csv). Its results replace the sweep's calibrated ones
#   (overlay_variant.py); baselines, classes, targets and NWM-vs-USGS come from the sweep.
set -euo pipefail
ROOT=${1:?results folder}; LIST=${2:?sweep basin list}; OUT=${3:?out folder}; VAR=${4:?variant dir}
HERE=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$OUT"
RES="$OUT/results_variant"
PY=(uv run --no-project --with matplotlib,pandas,numpy python)
"${PY[@]}" "$HERE/overlay_variant.py" "$ROOT" --variant "$VAR/variant" --eval "$VAR/eval" --out "$RES"
"${PY[@]}" "$HERE/fig_kge_by_class.py" "$RES" --sweep-csv "$LIST" --usgs none --out "$OUT/fig_kge_by_class"
"${PY[@]}" "$HERE/fig_kge_vs_runoff.py" "$RES" --sweep-csv "$LIST" --out "$OUT/fig_kge_vs_runoff"
"${PY[@]}" "$HERE/fig_params_by_class.py" "$RES" --sweep-csv "$LIST" --out "$OUT/fig_params_by_class"
"${PY[@]}" "$HERE/fig_param_tests.py" --test1 "$VAR/tests/test1_summary.csv" --test2 "$VAR/tests/test2_summary.csv" \
  --out "$OUT/fig_param_tests"
"${PY[@]}" "$HERE/make_tables.py" "$RES" --sweep-csv "$LIST" --out "$OUT/tables" > /dev/null
"${PY[@]}" "$HERE/facts.py" "$RES" --sweep-csv "$LIST" --out "$OUT/facts" > /dev/null
cp "$HERE/brief.typ" "$OUT/brief.typ"
uv run --no-project --with typst python -c "import typst, sys; typst.compile(sys.argv[1] + '/brief.typ', output=sys.argv[1] + '/brief.pdf', root=sys.argv[1])" "$OUT"
echo "built $OUT/brief.pdf"
