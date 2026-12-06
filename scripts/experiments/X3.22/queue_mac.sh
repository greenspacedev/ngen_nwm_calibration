#!/bin/zsh
# X3.22 on benchmac: calibration-window arms on the long M4L bundles (t2m4L-<gage>, built by ~/cal/x322/build.sh,
# whose own calibration is arm L8 = WY2012-19). Here: A2 (WY2018-19, seeds 1-6; 4-6 = seed noise as A2b) and
# L4 (WY2016-19, seeds 1-3); then score A2, A2b, L4 and L8 on the held-out years. 24 B-dev basins, M4, form m.
set -u
cd ~/cal/ngencal-x321
R=~/cal/ngencal/workspace/runs; W=~/cal/x322; O=~/cal/x322/scored; PY=~/micromamba/envs/ngencal/bin/python
K=rust/target/release/cfe-calib
G=$($PY -c "import tomllib;print(','.join(tomllib.load(open('ngencal/benchmarks/sets.toml','rb'))['B-dev']['gages']))")
echo "start $(date)"
for g in ${(s:,:)G}; do
  [ -f $R/t2m4L-$g/best_params.csv ] || { echo "missing L8 build for $g: stop"; exit 1; }
done
for A in A2 L4; do
  X322_ARM=$A $PY scripts/experiments/X3.22/run.py prep --src "$R/t2m4L-{gage}" --gages $G --masks $W \
     --comp-from "$R/t2m4L-{gage}/surface" --work $W/$A > $W/prep_$A.log 2>&1 || { echo "prep $A failed"; exit 1; }
  S=1,2,3; [ $A = A2 ] && S=1,2,3,4,5,6
  X322_ARM=$A $PY scripts/experiments/X3.22/run.py run --work $W/$A --kernel $K --arms $A --seeds $S --threads 14 --gages $G \
     || { echo "run $A failed"; exit 1; }
  X322_ARM=$A $PY scripts/experiments/X3.22/run.py pick --work $W/$A --arms $A --seeds 1,2,3
  echo "$A done $(date +%H:%M)"
done
X322_ARM=A2 $PY scripts/experiments/X3.22/run.py pick --work $W/A2 --arms A2 --seeds 4,5,6 --name A2b
for a in A2 A2b L4; do
  d=$W/${a:0:2}
  ~/.local/bin/uv run python scripts/scorecard.py score --gages $G --kernel $K --out $O --threads 14 --series \
     --bundle-from "$R/t2m4L-{gage}" --arm "$a=$d/arms/$a/{gage}" || echo "score $a failed"
done
~/.local/bin/uv run python scripts/scorecard.py score --gages $G --kernel $K --out $O --threads 14 --series \
   --bundle-from "$R/t2m4L-{gage}" --arm "L8=$R/t2m4L-{gage}" || echo "score L8 failed"
echo "ALL DONE $(date)"; du -sh ~ | cut -f1
