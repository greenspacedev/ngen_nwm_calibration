#!/bin/zsh
# X3.21 on benchmac: calibration window arms A (WY18-19), B (WY19-20), C (WY18-20); 24 B-dev basins; M4, form m
set -u
cd ~/cal/ngencal-x321
R=~/cal/ngencal/workspace/runs; W=~/cal/x321; O=~/cal/x321/scored; PY=~/micromamba/envs/ngencal/bin/python
K=rust/target/release/cfe-calib
G=$($PY -c "import tomllib;print(','.join(tomllib.load(open('ngencal/benchmarks/sets.toml','rb'))['B-dev']['gages']))")
echo "start $(date)"
rm -rf $W/A $W/B
for A in A B C; do
  X321_ARM=$A $PY scripts/experiments/X3.21/run.py prep --src "$R/t2m4-{gage}" --gages $G --masks ~/cal/surface_rebuild --comp-from "$R/t2m4-{gage}/surface" --work $W/$A > $W/prep_$A.log 2>&1 || { echo "prep $A failed"; exit 1; }
  S=1,2,3; [ $A = A ] && S=1,2,3,4,5,6
  X321_ARM=$A $PY scripts/experiments/X3.21/run.py run --work $W/$A --kernel $K --arms $A --seeds $S --threads 14 --gages $G
  X321_ARM=$A $PY scripts/experiments/X3.21/run.py pick --work $W/$A --arms $A --seeds 1,2,3
done
X321_ARM=A $PY scripts/experiments/X3.21/run.py pick --work $W/A --arms A --seeds 4,5,6 --name Ab
for a in A Ab B C; do
  d=$W/${a:0:1}
  ~/.local/bin/uv run python scripts/scorecard.py score --gages $G --kernel $K --out $O --threads 14 --series \
     --bundle-from "$R/t2m4-{gage}" --arm "$a=$d/arms/$a/{gage}"
done
echo "ALL DONE $(date)"
