#!/bin/bash
# optimizer bake-off on the 44 sweep basins (stage2_all, kernel only); started by Claude 2026-12-02
cd ~/cal/optim/repo
PY=~/cal/ngencal/.venv/bin/python
V() { name=$1; shift; echo "== $name $(date)"; nice -n 10 $PY scripts/variant_sweep.py --runs ~/cal/ngencal/workspace/runs --glob "sweep-*" \
  --base stage2_all --cfe-calib ~/cal/optim/repo/rust/target/release/cfe-calib --threads 12 --prune --out ~/cal/optim/results --variant $name "$@" > ~/cal/optim/logs/$name.log 2>&1; tail -1 ~/cal/optim/logs/$name.log; }
mkdir -p ~/cal/optim/logs
# equal budget to the brief default (500 x 3 seeds = 1503 evaluations)
V dds_1503         --iterations 1502
V nsga2_p50_1503   --iterations 1502 --set optimizer=nsga2 --set pop_size=50
V nsga2_p20_1503   --iterations 1502 --set optimizer=nsga2 --set pop_size=20
V nsga2mo_p50_1503 --iterations 1502 --set optimizer=nsga2_mo --set pop_size=50
V padds_1503       --iterations 1502 --set optimizer=padds
# seed noise floor
V dds_1503_s2       --iterations 1502 --seed-start 2
V nsga2_p50_1503_s2 --iterations 1502 --set optimizer=nsga2 --set pop_size=50 --seed-start 2
# large budget, where population methods should catch up
V dds_10000          --iterations 9999
V nsga2_p100_10000   --iterations 9999 --set optimizer=nsga2 --set pop_size=100
V nsga2mo_p100_10000 --iterations 9999 --set optimizer=nsga2_mo --set pop_size=100
echo "ALL DONE $(date)"
