#!/bin/bash
# X0.4 re-baseline on T2 (G1), benchmac, 2026-12-04 night: B-dev + B-confirm (44 basins), from ~/cal/ngencal-t2
# (branch t2-freeze). Arms, run in this order so the most important finishes first:
#   t2m4    [T2 · M4]      T2 targets, nMAE + volume band objective (candidate method)
#   t2m2    [T2 · M2]      T2 targets, the 12-02 re-baseline's method: T2 vs T1 on the same method
#   t2k2m4  [T2+k2 · M4]   X1.9 shadow arm (k² targets; tracked, not reported)
# Per basin: ngencal run -> scorecard (arm, plus "uncalibrated" once on the t2m4 bundle) -> delete the run's
# work/ (and bundle/ except for t2m4 while ~ stays under KEEP_GB). Stops (resumably) if ~ passes STOP_GB.
# T1 · M2 from the 12-02 re-baseline (~/cal/rebaseline/score/M2) is linked in as arm T1-M2 for the report.
# Rerunning skips finished basin x arm pairs (score_valid.csv present).
cd ~/cal/ngencal-t2
W=~/cal/ngencal/workspace
O=~/cal/t2run
UV=~/.local/bin/uv
K=rust/target/release/cfe-calib
THREADS=${THREADS:-12}
STOP_GB=${STOP_GB:-99}
KEEP_GB=${KEEP_GB:-96}
mkdir -p $O/logs $O/score
[ -e $O/score/T1-M2 ] || ln -s ~/cal/rebaseline/score/M2 $O/score/T1-M2
GAGES=$($UV run python -c "import tomllib;s=tomllib.load(open('ngencal/benchmarks/sets.toml','rb'));print(' '.join(s['B-dev']['gages']+s['B-confirm']['gages']))")
home_gb() { du -sk ~ 2>/dev/null | awk '{printf "%d", $1/1048576}'; }
echo "start $(date) commit $(git rev-parse --short HEAD) gages $(echo $GAGES | wc -w) home $(home_gb) GB"
for arm in t2m4 t2m2 t2k2m4; do
  case $arm in
    t2m4)   M=ngencal/methods/M4.toml; X="--t2" ;;
    t2m2)   M=ngencal/methods/M2.toml; X="--t2" ;;
    t2k2m4) M=ngencal/methods/M4.toml; X="--t2 --targets k2" ;;
  esac
  for g in $GAGES; do
    [ -f $O/score/$arm/$g/score_valid.csv ] && continue
    if [ "$(home_gb)" -ge "$STOP_GB" ]; then echo "STOP before $arm $g: home $(home_gb) GB >= $STOP_GB"; exit 2; fi
    t0=$(date +%s)
    $UV run ngencal basin $g --name $arm-$g --workspace $W --threads $THREADS --method $M $X > $O/logs/$arm-$g.log 2>&1 \
      || { echo "$arm $g RUN FAILED ($(tail -1 $O/logs/$arm-$g.log))"; continue; }
    $UV run python scripts/scorecard.py score --arm "$arm=$W/runs/$arm-{gage}" --gages $g --kernel $K --out $O/score --threads $THREADS >> $O/logs/$arm-$g.score.log 2>&1
    [ $arm = t2m4 ] && $UV run python scripts/scorecard.py score --arm "uncalibrated-T2=$W/runs/$arm-{gage}" --uncalibrated --gages $g --kernel $K --out $O/score --threads $THREADS >> $O/logs/$arm-$g.score.log 2>&1
    if [ -f $O/score/$arm/$g/score_valid.csv ]; then
      rm -rf $W/runs/$arm-$g/work
      if [ $arm != t2m4 ] || [ "$(home_gb)" -ge "$KEEP_GB" ]; then rm -rf $W/runs/$arm-$g/bundle; fi
    else
      echo "$arm $g SCORE MISSING, kept work/ and bundle/"
    fi
    echo "$arm $g $(grep -E '^\s+held-out' $O/logs/$arm-$g.log | tail -1 | sed 's/^ *//') ($(( $(date +%s)-t0 ))s, home $(home_gb) GB)"
  done
  $UV run python scripts/scorecard.py report $O/score --ref T1-M2 --out $O/report > $O/logs/report.log 2>&1 && echo "report after $arm $(date)"
done
echo "ALL DONE $(date); home $(home_gb) GB"
