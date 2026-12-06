#!/bin/zsh
# X2.12 on benchmac: oracle with M2's objective (C1oK) vs the X2.8 oracle (C1o), 24 B-dev basins, T2.
# Waits for X3.23 (queue_x323.sh) to finish. Per basin: ngencal basin --method C1oK, then the scorecard on the
# t2m4 bundle (valid = WY2020-21 = the oracle's own years) with --series; then this run's work/, bundle/ and
# components.f64 are deleted (as X2.8 did). C1o (params kept in runs/x28oracle-<gage>) and M4 (t2m4) are scored
# the same way; base-flow masks for the t2m4 bundles; analyze.py C1o vs C1oK and t2m4.
set -u
while pgrep -f "x322/queue_x323.sh" >/dev/null; do sleep 60; done
cd ~/cal/ngencal-x321
R=~/cal/ngencal/workspace/runs; W=~/cal/ngencal/workspace; O=~/cal/x212; PY=~/micromamba/envs/ngencal/bin/python
K=rust/target/release/cfe-calib; UV=~/.local/bin/uv
mkdir -p $O/logs $O/score
home_gb() { du -sk ~ 2>/dev/null | awk '{printf "%d", $1/1048576}'; }
G=$($PY -c "import tomllib;print(' '.join(tomllib.load(open('ngencal/benchmarks/sets.toml','rb'))['B-dev']['gages']))")
echo "start $(date) commit $(git rev-parse --short HEAD) home $(home_gb) GB"
for g in ${=G}; do
  [ -f $O/score/C1oK/$g/info.json ] && continue
  if [ "$(home_gb)" -ge 96 ]; then echo "STOP before $g: home $(home_gb) GB"; exit 2; fi
  t0=$(date +%s)
  .venv/bin/ngencal basin $g --name x212oK-$g --workspace $W --threads 14 --method ngencal/methods/C1oK.toml --t2 \
     > $O/logs/C1oK-$g.log 2>&1 || { echo "C1oK $g RUN FAILED ($(tail -1 $O/logs/C1oK-$g.log))"; continue; }
  $UV run python scripts/scorecard.py score --arm "C1oK=$R/x212oK-{gage}" --bundle-from "$R/t2m4-{gage}" --gages $g \
     --kernel $K --out $O/score --threads 14 --series >> $O/logs/C1oK-$g.score.log 2>&1
  if [ -f $O/score/C1oK/$g/info.json ]; then
    rm -rf $R/x212oK-$g/work $R/x212oK-$g/bundle $R/x212oK-$g/surface/components.f64
  else echo "C1oK $g SCORE MISSING, kept work/ and bundle/"; fi
  echo "C1oK $g done ($(( $(date +%s)-t0 ))s, home $(home_gb) GB)"
done
GC=${G// /,}
$UV run python scripts/scorecard.py score --arm "C1o=$R/x28oracle-{gage}" --bundle-from "$R/t2m4-{gage}" --gages $GC \
   --kernel $K --out $O/score --threads 14 --series > $O/logs/C1o.score.log 2>&1 || echo "score C1o failed"
$UV run python scripts/scorecard.py score --arm "t2m4=$R/t2m4-{gage}" --gages $GC \
   --kernel $K --out $O/score --threads 14 --series > $O/logs/t2m4.score.log 2>&1 || echo "score t2m4 failed"
$PY scripts/baseflow_flags.py make --runs "$R/t2m4-{gage}" --gages $GC --out $O/masks > $O/logs/masks.log 2>&1 || echo "masks failed"
$UV run --with tabulate python scripts/experiments/X2.10/analyze.py --scored $O/score --masks $O/masks --ref C1o \
   --arms C1oK,t2m4 --out $O/tables.md > $O/logs/analyze.log 2>&1 || echo "analysis failed"
echo "ALL DONE $(date); home $(home_gb) GB"
