#!/bin/bash
# X2.8 ceiling study (G2) on benchmac: B-dev (24 basins), T2 targets, from ~/cal/ngencal-t2. Run it after the
# X0.4 queue (needs ~/cal/t2run/score/t2m4 for the card). Arms:
#   ceil    [T2 · C1]   M4's objective and window, 2000 iterations x 5 seeds, widened ranges
#   oracle  [T2 · C1o]  the same, calibrated on the held-out years (WY2020-21) themselves
# Per basin: run -> scorecard -> delete work/, bundle/, stage1 outputs (non-csv), surface/components.f64.
# Stops (resumably) if ~ passes STOP_GB; rerunning skips finished basin x arm pairs. Then the ceiling card.
cd ~/cal/ngencal-t2
W=~/cal/ngencal/workspace
O=~/cal/x28
UV=~/.local/bin/uv
K=rust/target/release/cfe-calib
THREADS=${THREADS:-12}
STOP_GB=${STOP_GB:-98}
mkdir -p $O/logs $O/score
# ngencal calibrates with this binary as built (it never rebuilds it): stop if the kernel source is newer,
# e.g. a pull brought cluster.rs's non-finite-term fix (ec42c40) but nobody ran cargo build --release
STALE=$(find rust/cfe-calib rust/cfe-core \( -name '*.rs' -o -name 'Cargo.toml' \) -newer $K -print 2>/dev/null | head -3)
if [ ! -x $K ] || [ -n "$STALE" ]; then echo "STOP: $K missing or older than: $STALE (cd rust && cargo build --release -p cfe-calib)"; exit 3; fi
GAGES=$($UV run python -c "import tomllib;s=tomllib.load(open('ngencal/benchmarks/sets.toml','rb'));print(' '.join(s['B-dev']['gages']))")
home_gb() { du -sk ~ 2>/dev/null | awk '{printf "%d", $1/1048576}'; }
echo "start $(date) commit $(git rev-parse --short HEAD) gages $(echo $GAGES | wc -w) home $(home_gb) GB"
for arm in ceil oracle; do
  case $arm in
    ceil)   M=ngencal/methods/C1.toml ;;
    oracle) M=ngencal/methods/C1o.toml ;;
  esac
  for g in $GAGES; do
    [ -f $O/score/$arm/$g/info.json ] && continue  # scorecard.py score writes info.json last
    if [ "$(home_gb)" -ge "$STOP_GB" ]; then echo "STOP before $arm $g: home $(home_gb) GB >= $STOP_GB"; exit 2; fi
    t0=$(date +%s)
    $UV run ngencal basin $g --name x28$arm-$g --workspace $W --threads $THREADS --method $M --t2 > $O/logs/$arm-$g.log 2>&1 \
      || { echo "$arm $g RUN FAILED ($(tail -1 $O/logs/$arm-$g.log))"; continue; }
    $UV run python scripts/scorecard.py score --arm "$arm=$W/runs/x28$arm-{gage}" --gages $g --kernel $K --out $O/score --threads $THREADS >> $O/logs/$arm-$g.score.log 2>&1
    R=$W/runs/x28$arm-$g
    if [ -f $O/score/$arm/$g/info.json ]; then
      rm -rf $R/work $R/bundle $R/surface/components.f64
      [ -d $R/stage1 ] && find $R/stage1 -type f ! -name '*.csv' -delete
    else
      echo "$arm $g SCORE MISSING, kept work/ and bundle/"
    fi
    echo "$arm $g $(grep -E '^\s+held-out' $O/logs/$arm-$g.log | tail -1 | sed 's/^ *//') ($(( $(date +%s)-t0 ))s, home $(home_gb) GB)"
  done
done
$UV run python scripts/ceiling_card.py --m4 ~/cal/t2run/score/t2m4 --ceil $O/score/ceil --oracle $O/score/oracle \
  --ranges ngencal/methods/C1.toml --out $O/card > $O/logs/card.log 2>&1 && echo "card: $O/card/card.md"
echo "ALL DONE $(date); home $(home_gb) GB"
