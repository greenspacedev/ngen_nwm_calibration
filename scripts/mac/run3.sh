#!/bin/zsh
# Run 3: Rust calibration of config/run3/*.toml, then distributed evaluation. Writes under ~/cal/cfe-rust only.
cd ~/cal/repo2 || exit 1
B=~/cal/cfe-rust; X=$B/rust/target/release/cfe-calib; L=$B/runs/run3_logs; mkdir -p $L
date "+%F %T start" > $L/run3.log
for c in config/run3/*.toml; do
  n=$(basename $c .toml); v=${n%%_*}; g=${n##*_}
  bd=$B/bundles/run3_${v}_$g; [ $v = ref ] && bd=$B/bundles/stage2_$g
  [ -f $B/runs/run3_$n/best_params.csv ] && continue
  $X calibrate $c --bundle $bd --out-root $B/runs --name run3_$n --threads 16 2>&1 | grep -E "^done:|rror" | sed "s/^/$n /" >> $L/run3.log
done
date "+%F %T calibrated" >> $L/run3.log
CAL_NATIVE_ENGINE=$HOME/cal/engine ~/micromamba/envs/cal/bin/python scripts/eval_run3.py --bundles $B/bundles --work $B/eval_work $B/runs/run3_*_s*_* >> $L/run3.log 2>&1
date "+%F %T evaluated" >> $L/run3.log
echo RUN3DONE >> $L/run3.log
