#!/bin/bash
# VPU 06 overnight: wait for forcing prep -> realization + joined 5-yr forcing -> NWM targets ->
# blockwise calibration (all 13 CFE params, 500 x best of 3 seeds) -> evaluation. Resumable steps.
export CAL_NATIVE_ENGINE=$(cd ~/.ngencal/engine && pwd -P)
PY=~/micromamba/envs/ngencal/bin/python; CLI=~/micromamba/envs/prep/bin/cli; P=~/ngiab_preprocess_output
cd ~/cal/vpu06/repo
log() { echo "$(date +%H:%M:%S) $*" >> ~/cal/vpu06/full.log; }
fail() { log "FAILED: $*"; exit 1; }
gb() { du -sg ~ 2>/dev/null | cut -f1; }
log "start; waiting for forcing prep (~ $(gb) GB)"
until grep -q "PREP DONE" ~/cal/vpu06/prep.log; do grep -q STOP ~/cal/vpu06/prep.log && fail "prep stopped"; sleep 60; done
n=$(ls ~/cal/vpu06/prep_logs/*.log | wc -l); ok=$(for f in ~/cal/vpu06/prep_logs/*.log; do tail -1 $f; done | grep -c "^exit 0")
[ "$n" -eq 20 ] && [ "$ok" -eq 20 ] || fail "prep: $ok of $n quarters ok"
if [ ! -f $P/vpu06_5yr/forcings/forcings.nc ]; then
  log "realization (~ $(gb) GB)"
  $CLI --vpu 06 -s -r --start 2016-10-01 --end 2021-10-01 -o vpu06_5yr > ~/cal/vpu06/realization.log 2>&1 || fail realization
  mkdir -p $P/vpu06_5yr/forcings
  pieces=$(ls -d $P/vpu06_20*-*-01 | sort | sed "s|$|/forcings/forcings.nc|")
  log "join forcings"
  $PY scripts/concat_forcings.py $P/vpu06_5yr/forcings/forcings.tmp.nc $pieces > ~/cal/vpu06/concat.log 2>&1 || fail concat
  mv $P/vpu06_5yr/forcings/forcings.tmp.nc $P/vpu06_5yr/forcings/forcings.nc
  log "$(tail -1 ~/cal/vpu06/concat.log)"
fi
rm -rf $P/vpu06_20*-*-01  # quarter pieces, now in the joined file
[ -e basins/vpu06 ] || ln -s $P/vpu06_5yr basins/vpu06
$PY -c "import sys; sys.path.insert(0,\"scripts\"); import calibrate as C; from pathlib import Path; C.localize_work(Path(\"basins/vpu06\"))" || fail localize
log "NWM targets (~ $(gb) GB)"
[ -f runs/region_vpu06/region.json ] || $PY scripts/fetch_nwm_vpu.py region runs/region_vpu06 --basin basins/vpu06 > ~/cal/vpu06/region.log 2>&1 || fail region
$PY scripts/fetch_nwm_vpu.py pull-flow runs/region_vpu06 --threads 16 > ~/cal/vpu06/pullflow.log 2>&1 || fail pull-flow
$PY scripts/fetch_nwm_vpu.py pull-land runs/region_vpu06 --threads 16 > ~/cal/vpu06/pullland.log 2>&1 || fail pull-land
log "targets pulled (~ $(gb) GB)"
[ -f runs/work_vpu06/vpu_run.json ] || $PY rust/validation/vpu_run.py init runs/vpu06.toml runs/work_vpu06 --region runs/region_vpu06 --block 2000 --name vpu06 >> ~/cal/vpu06/full.log 2>&1 || fail init
$PY rust/validation/vpu_blockwise.py runs/work_vpu06 --seeds 3 --valid-start 2019-10-01 --valid-end "2021-09-30 23:00" --procs 16 --threads 16 >> ~/cal/vpu06/full.log 2>&1 || fail blockwise
log "ALL DONE (~ $(gb) GB)"
