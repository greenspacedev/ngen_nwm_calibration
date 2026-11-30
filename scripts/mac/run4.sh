#!/bin/zsh
# Run 4: Rust calibration of config/run4/*.toml on the 10-yr bundles, then distributed evaluation. Writes under ~/cal/cfe-rust only.
cd ~/cal/repo2 || exit 1
B=~/cal/cfe-rust; X=$B/rust/target/release/cfe-calib; L=$B/runs/run4_logs; mkdir -p $L
date "+%F %T start" > $L/run4.log
for c in config/run4/*.toml; do
  n=$(basename $c .toml); v=${n%%_*}; g=${n##*_}
  bd=$B/bundles/run4_${v}_$g; [ $v = ref ] && bd=$B/bundles/stage2_${g}_10yr
  [ -d $bd ] || { echo "$n no bundle $bd" >> $L/run4.log; continue; }
  [ -f $B/runs/run4_$n/best_params.csv ] && continue
  $X calibrate $c --bundle $bd --out-root $B/runs --name run4_$n --threads 16 2>&1 | grep -E "^done:|rror" | sed "s/^/$n /" >> $L/run4.log
done
date "+%F %T calibrated" >> $L/run4.log
CAL_NATIVE_ENGINE=$HOME/cal/engine ~/micromamba/envs/cal/bin/python scripts/eval_run3.py --bundles $B/bundles --work $B/eval_work \
  --windows "2012-10-01 00:00,2019-09-30 23:00;2019-10-01 00:00,2021-09-30 23:00" $B/runs/run4_*_s*_* >> $L/run4.log 2>&1
date "+%F %T evaluated" >> $L/run4.log
echo RUN4DONE >> $L/run4.log
