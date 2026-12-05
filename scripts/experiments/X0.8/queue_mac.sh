#!/bin/zsh
# X0.8 on benchmac: 24 B-dev basins, arms F1, F3 (flash band) x seeds 1-3; M4r from X2.10 (~/cal/x210)
set -u
cd ~/cal/ngencal-x210
R=~/cal/ngencal/workspace/runs; W=~/cal/x08/work; O=~/cal/x08/scored; PY=~/micromamba/envs/ngencal/bin/python
K=rust/target/release/cfe-calib
G=$($PY -c "import tomllib;print(','.join(tomllib.load(open('ngencal/benchmarks/sets.toml','rb'))['B-dev']['gages']))")
echo "start $(date)"
# bit-identity: the new kernel with the band off reproduces X2.10's M4r seed 1 on one basin
$PY scripts/experiments/X0.8/run.py prep --src "$R/t2m4-{gage}" --gages $G --masks ~/cal/surface_rebuild --comp-from "$R/t2m4-{gage}/surface" --work $W
$PY scripts/experiments/X0.8/run.py run --work $W --kernel $K --arms M4r --seeds 1 --threads 14 --gages 03180500
cmp $W/03180500/runs/M4r_seed1/p1/best_params.csv ~/cal/x210/work/03180500/runs/M4r_seed1/p1/best_params.csv && echo "IDENTITY OK" || echo "IDENTITY DIFFERS"
$PY scripts/experiments/X0.8/run.py run --work $W --kernel $K --arms F1,F3 --seeds 1,2,3 --threads 14 --gages $G
$PY scripts/experiments/X0.8/run.py pick --work $W --arms F1,F3 --seeds 1,2,3
for a in F1 F3; do
  ~/.local/bin/uv run python scripts/scorecard.py score --gages $G --kernel $K --out $O --threads 14 --series \
     --bundle-from "$R/t2m4-{gage}" --arm "$a=$W/arms/$a/{gage}"
done
echo "ALL DONE $(date)"
