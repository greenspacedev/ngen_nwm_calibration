# Scorecard v0: sweep-44 (B-dev + B-confirm), M1 vs M2 vs uncalibrated, T1

Produced 2026-12-02 on benchmac by `scripts/scorecard.py` at commit 338ca26 (branch `scorecard`),
from a git clone in ~/cal/scorecard/repo (run script ~/cal/scorecard/run.sh):

- uncalibrated: `runs/sweep-{gage}` with template parameters
- M1: `runs/sweep-{gage}/best_params.csv` (sweep default, 1 seed)
- M2: `~/cal/rerun_all13/all13_500x3/{gage}/best_params.csv` on the sweep run's bundle (all 13, best of 3)

Checks: M1 equals the sweep's own `eval_kernel_valid.csv` exactly (1905 of 1905 catchments); M2 equals the
full C model's held-out KGE (`all13_500x3/eval/*/per_catchment.csv`) to a median of 7e-8 (max 0.012).
08202700 (Seco Ck) is a sweep basin outside the 11-30 dev/confirm split, so it is not included.

Files: `summary.md` (the table), `scorecard.json`, `per_catchment.csv` (read with dtype={"gage": str}).
