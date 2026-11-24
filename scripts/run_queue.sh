#!/bin/bash
# Run scripts/run_basin.py for each gage in turn, waiting for its ngiab-prep output to finish.
# Usage: scripts/run_queue.sh GAGE [GAGE ...]   (from the repo root)
cd "$(dirname "$0")/.."
LOGDIR=data/basin_search/prep_logs
for g in "$@"; do
  if [ ! -d "basins/gage-${g}_5yr" ]; then
    echo "$(date +%H:%M) waiting for prep of $g"
    until grep -q "All operations completed" "$LOGDIR/prep_$g.log" 2>/dev/null; do
      if grep -qE "Traceback|ERROR" "$LOGDIR/prep_$g.log" 2>/dev/null; then echo "$(date +%H:%M) prep of $g failed; skipping"; continue 2; fi
      sleep 30
    done
  fi
  echo "$(date +%H:%M) running $g"
  uv run -q --no-project --with "pandas,numpy,xarray,netcdf4,zarr>=3,s3fs,dask,dataretrieval" \
     python -I scripts/run_basin.py "$g" 2>&1 | grep -v -iE "warning|stddev" | grep -E "^\[$g\]|Error|Traceback"
done
echo "$(date +%H:%M) queue done"
