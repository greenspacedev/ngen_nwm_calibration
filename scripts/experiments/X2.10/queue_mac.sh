#!/bin/zsh
# X2.10 full run on benchmac: 24 B-dev basins, M4r vs G (giuh_scale), seeds 1-3, M4r seeds 4-6, then pick + score.
set -u
cd ~/cal/ngencal-x210
R=~/cal/ngencal/workspace/runs; W=~/cal/x210/work; O=~/cal/x210/scored; PY=~/micromamba/envs/ngencal/bin/python
K=rust/target/release/cfe-calib
G=$($PY -c "import tomllib;print(','.join(tomllib.load(open('ngencal/benchmarks/sets.toml','rb'))['B-dev']['gages']))")
echo "start $(date) gages $G"
$PY scripts/experiments/X2.10/run.py prep --src "$R/t2m4-{gage}" --gages $G --masks ~/cal/surface_rebuild --comp-from "$R/t2m4-{gage}/surface" --work $W
$PY scripts/experiments/X2.10/run.py run --work $W --kernel $K --arms M4r,G --seeds 1,2,3 --threads 14 --gages $G
$PY scripts/experiments/X2.10/run.py run --work $W --kernel $K --arms M4r --seeds 4,5,6 --threads 14 --gages $G
$PY scripts/experiments/X2.10/run.py pick --work $W --arms M4r,G --seeds 1,2,3
$PY scripts/experiments/X2.10/run.py pick --work $W --arms M4r --seeds 4,5,6 --name M4rb
for a in M4r M4rb G; do
  ~/.local/bin/uv run python scripts/scorecard.py score --gages $G --kernel $K --out $O --threads 14 --series \
     --bundle-from "$R/t2m4-{gage}" --arm "$a=$W/arms/$a/{gage}"
done
echo "ALL DONE $(date)"
