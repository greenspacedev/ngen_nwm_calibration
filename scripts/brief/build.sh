#!/bin/bash
# Build the brief: figures, tables, facts and the PDF, all from synced sweep runs.
# usage: scripts/brief/build.sh <synced results folder> <sweep basin list csv> <out folder> [--sync]
#   --sync  first pull the latest run results from the Mac (sync_sweep.sh)
set -euo pipefail
ROOT=${1:?results folder}; LIST=${2:?sweep basin list}; OUT=${3:?out folder}
HERE=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$OUT"
[ "${4:-}" = "--sync" ] && "$HERE/sync_sweep.sh" "$ROOT"
PY=(uv run --with matplotlib python)
"${PY[@]}" "$HERE/fig_kge_by_class.py" "$ROOT" --sweep-csv "$LIST" --out "$OUT/fig_kge_by_class"
"${PY[@]}" "$HERE/fig_kge_vs_runoff.py" "$ROOT" --sweep-csv "$LIST" --out "$OUT/fig_kge_vs_runoff"
"${PY[@]}" "$HERE/fig_params_by_class.py" "$ROOT" --sweep-csv "$LIST" --out "$OUT/fig_params_by_class"
"${PY[@]}" "$HERE/fig_screening.py" --root "$ROOT" --names "$LIST" --out "$OUT/fig_screening"
uv run python "$HERE/make_tables.py" "$ROOT" --sweep-csv "$LIST" --out "$OUT/tables" > /dev/null
uv run python "$HERE/facts.py" "$ROOT" --sweep-csv "$LIST" --out "$OUT/facts" > /dev/null
cp "$HERE/brief.typ" "$OUT/brief.typ"
uv run --no-project --with typst python -c "import typst, sys; typst.compile(sys.argv[1] + '/brief.typ', output=sys.argv[1] + '/brief.pdf', root=sys.argv[1])" "$OUT"
echo "built $OUT/brief.pdf"
