#!/bin/zsh
# X3.23 on benchmac: window follow-up on the X3.22 long bundles (t2m4L-<gage>), WY2021 held out.
# Arms B2 (WY2019-20), C3 (WY2018-20), L5 (WY2016-20), L9 (WY2012-20), seeds 1-3; reference A2 / A2b from X3.22.
set -u
cd ~/cal/ngencal-x321
R=~/cal/ngencal/workspace/runs; W=~/cal/x323; O=~/cal/x322/scored; PY=~/micromamba/envs/ngencal/bin/python
K=rust/target/release/cfe-calib
G=$($PY -c "import tomllib;print(','.join(tomllib.load(open('ngencal/benchmarks/sets.toml','rb'))['B-dev']['gages']))")
mkdir -p $W; echo "start $(date)"
for A in B2 C3 L5 L9; do
  X322_ARM=$A $PY scripts/experiments/X3.22/run.py prep --src "$R/t2m4L-{gage}" --gages $G --masks $W \
     --comp-from "$R/t2m4L-{gage}/surface" --work $W/$A > $W/prep_$A.log 2>&1 || { echo "prep $A failed"; exit 1; }
  X322_ARM=$A $PY scripts/experiments/X3.22/run.py run --work $W/$A --kernel $K --arms $A --seeds 1,2,3 --threads 14 --gages $G \
     || { echo "run $A failed"; exit 1; }
  X322_ARM=$A $PY scripts/experiments/X3.22/run.py pick --work $W/$A --arms $A --seeds 1,2,3
  ~/.local/bin/uv run python scripts/scorecard.py score --gages $G --kernel $K --out $O --threads 14 --series \
     --bundle-from "$R/t2m4L-{gage}" --arm "$A=$W/$A/arms/$A/{gage}" || echo "score $A failed"
  echo "$A done $(date +%H:%M)"
done
mkdir -p ~/cal/x323/analysis
~/.local/bin/uv run --with tabulate python scripts/experiments/X2.10/analyze.py --scored $O --masks ~/cal/x322/masks \
   --ref A2 --arms A2b,B2,C3,L5,L9 --out ~/cal/x323/analysis/tables_wy21.md --from 2020-10-01 > ~/cal/x323/analysis/wy21.log 2>&1 \
   || echo "analysis failed"
echo "ALL DONE $(date)"; du -sh ~ | cut -f1
