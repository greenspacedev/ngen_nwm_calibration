#!/bin/bash
# VPU 06 forcing prep, one quarter-year per ngiab-prep run (raw AORC cache ~21 GB each, deleted after).
# Resumable: quarters whose log ends with "exit 0" are skipped. Stops if ~ exceeds 145 GB.
cd ~/cal/vpu06; mkdir -p prep_logs
CLI=~/micromamba/envs/prep/bin/cli
log() { echo "$(date +%H:%M:%S) $*" >> prep.log; }
for y in 2016 2017 2018 2019 2020; do
 for q in "$y-10-01 $((y+1))-01-01" "$((y+1))-01-01 $((y+1))-04-01" "$((y+1))-04-01 $((y+1))-07-01" "$((y+1))-07-01 $((y+1))-10-01"; do
  set -- $q; tag=vpu06_$1
  if [ -f prep_logs/$tag.log ] && tail -1 prep_logs/$tag.log | grep -q "^exit 0"; then continue; fi
  used=$(du -sg ~ 2>/dev/null | cut -f1); if [ "$used" -gt 145 ]; then log "STOP: ~ at ${used} GB"; exit 1; fi
  rm -rf ~/ngiab_preprocess_output/$tag; log "start $tag (~ ${used} GB)"
  for try in 1 2 3; do  # watchdog: a quarter takes ~2.5 min; ngiab-prep has hung at "Saving to disk"
   rm -rf ~/ngiab_preprocess_output/$tag
   $CLI --vpu 06 -s -f --source aorc --start $1 --end $2 -o $tag > prep_logs/$tag.log 2>&1 &
   pid=$!; t=0
   while kill -0 $pid 2>/dev/null && [ $t -lt 900 ]; do sleep 10; t=$((t+10)); done
   if kill -0 $pid 2>/dev/null; then pkill -TERM -P $pid; kill -TERM $pid; sleep 5; pkill -KILL -P $pid; kill -KILL $pid 2>/dev/null
    wait $pid 2>/dev/null; log "HUNG $tag try $try; killed after ${t}s"; continue; fi
   wait $pid; rc=$?; echo "exit $rc" >> prep_logs/$tag.log; [ $rc -eq 0 ] && break
  done
  rm -f ~/ngiab_preprocess_output/$tag/forcings/raw_gridded_data.nc
  log "done $tag $(tail -1 prep_logs/$tag.log)"
 done
done
log "PREP DONE"
