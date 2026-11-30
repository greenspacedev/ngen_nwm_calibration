# Rust CFE kernel: results

Plan: `docs/cfe_rust_plan.md`. Reference and phase 0–1 results: `rust/validation/REFERENCE.md`.
Decisions: `rust/DECISIONS.md`.

## Phase 2: streaming objectives and batch runner (2026-11-26)

**Objective replay** (`replay.txt`): every candidate of every Python stage-2 history in `runs/`
(11 runs: stage2 ×6 basins, stage2b ×3, stage2c PET multiplier, stage2d total ET; 168,421 rows)
was re-scored by `cfe-calib replay --csv-emulation` and compared with the Python `kge`,
`flow_kge`, `et_ratio` (and `et_noah_mm`).
- `--csv-emulation` rounds Q_OUT, ACTUAL_ET, QINSUR and SNEQV to 9 decimals, as the Python harness
  read them from bmi-driver's CSV.
- Pass criterion: |difference| ≤ 1e-10, set in advance.

| Run | Rows | Max \|Δ\| (kge / flow_kge) | et_ratio, et_noah_mm |
|---|---|---|---|
| stage2_02450250 | 6,231 | 2.4e-12 | identical |
| stage2_03180500 | 11,658 | 5.6e-11 | identical |
| stage2_04296000 | 6,030 | 1.6e-12 | identical |
| stage2_05592050 | 6,834 | 4.4e-13 | identical |
| stage2_10154200 | 10,653 | 1.5e-13 | identical |
| stage2_12020000 | 3,819 | 6.3e-13 | identical |
| stage2b_03180500 | 29,058 | 3.1e-11 | identical |
| stage2b_10154200 | 26,553 | 2.8e-13 | identical |
| stage2b_12020000 | 9,519 | 7.0e-13 | identical |
| stage2c_03180500 (PET multiplier) | 29,058 | 5.6e-11 (on KGE ≈ −248) | identical |
| stage2d_03180500 (ET scope total) | 29,058 | 5.6e-11 | identical |

All 168,421 rows pass. The model outputs behind them are bit-identical to C (phase 1). The
remaining differences come from summation order (NumPy pairwise vs streaming).

Without CSV emulation (exact f64 model output), the kernel's scores differ from the Python ones by
up to 5e-4 in KGE and 0.43 mm in Noah's ET losses. That is the quantization noise the CSV round trip
added to the Python objective; the kernel doesn't have it.

**Throughput** (`bench_laptop.txt`): Provo stage-2 bundle, 53 catchments × 200 random candidates,
3 simulated years (26,280 steps) per evaluation, `kge_et`. Laptop: Ryzen 5 7640U, 6 cores /
12 threads, on AC, `performance` profile.

| Threads | Wall | Catchment-iterations/s | Core-ms per catchment-iteration |
|---|---|---|---|
| 1 | 7.11 s | 1,491 | 0.67 |
| 6 | 1.34 s | 7,911 | 0.76 |
| 12 | 1.24 s | 8,545 | 1.40 (SMT) |

So about 0.7 ms per catchment-iteration against the plan's ≤ 10 ms target, and ~130 ms of physics
per catchment-iteration in bmi-driver today. On the laptop, 20k catchments × 200 iterations would
take about 8 minutes, without counting the Noah pass or data preparation.

## Phase 3: DDS and CLI, parity on six basins (2026-11-26)

`cfe-calib calibrate <calibrate.py config> --bundle <bundle> --name <run>` runs stage 2 from the
existing configs and writes calibrate.py's files (`history.csv`, `best_params.csv` with the fixed
Noah columns, `best_realization.json`, `config.toml`, `run.log`, plus `checkpoint/` for
`--resume`).
- The same history.csv and best_params.csv, byte for byte, with 1 or 12 threads, block size 7 or
  512, and after a resume from partial checkpoints.
- Iteration 0 reproduces calibrate.py's initial values exactly.

**Parity** (`parity.csv`, `parity_verdict.csv`; rule fixed beforehand as decision 12 in
`rust/DECISIONS.md`):
- Runs: Python seeds 1 (existing) and 2 (new, `runs/py_stage2_s2_<g>`) against Rust seeds 1–5
  (`runs/rust_stage2_<g>_s<k>`).
- Metric: medians of per-catchment held-out (WY2020–21) flow KGE vs NWM and CFE ET / NWM ET,
  flagged targets excluded.
- Rule: per basin, |mean(Rust) − mean(Python)| ≤ max(0.02, Python seed spread, 2 × SD of the Rust seeds).

| Basin | KGE Python s1 / s2 | KGE Rust mean ± sd | diff (allowed) | ET ratio Python s1 / s2 | ET ratio Rust mean ± sd | diff (allowed) | Parity |
|---|---|---|---|---|---|---|---|
| Provo UT | 0.802 / 0.793 | 0.803 ± 0.004 | +0.006 (0.020) | 0.842 / 0.856 | 0.846 ± 0.008 | −0.003 (0.020) | yes |
| Black R VT | 0.536 / 0.517 | 0.507 ± 0.005 | −0.019 (0.020) | 1.090 / 1.139 | 1.113 ± 0.011 | −0.002 (0.049) | yes (close) |
| Chehalis WA | 0.768 / 0.785 | 0.767 ± 0.026 | −0.010 (0.053) | 1.069 / 1.082 | 1.088 ± 0.007 | +0.012 (0.020) | yes |
| Greenbrier WV | 0.575 / 0.554 | 0.576 ± 0.008 | +0.011 (0.021) | 1.245 / 1.252 | 1.241 ± 0.021 | −0.008 (0.041) | yes |
| Robinson Ck IL | 0.746 / 0.750 | 0.749 ± 0.004 | +0.001 (0.020) | 1.079 / 1.081 | 1.084 ± 0.006 | +0.004 (0.020) | yes |
| Sipsey AL | 0.811 / 0.818 | 0.811 ± 0.004 | −0.004 (0.020) | 1.065 / 1.064 | 1.076 ± 0.007 | +0.011 (0.020) | yes |

Black River VT is the closest call. Python seed 1 (0.536) sits above Python seed 2 (0.517) and
above all five Rust seeds (0.500–0.511). Five Rust seeds and two Python seeds can't tell a small
real difference from a lucky Python seed 1. More Python seeds there (~4 min each) would settle it.

**evaluate.py works on the Rust output** (`runs/rust_stage2_<g>_s1/eval/`, ngen + t-route, all six
basins, exit 0).
- Its held-out catchment medians equal the kernel's (`score`) to three decimals, for both the
  Python and the Rust parameter sets.
- Outlet KGE, validation (`outlet_kge.txt`):

| Gage | Python s1 vs NWM | Rust s1 vs NWM | Python s1 vs USGS | Rust s1 vs USGS |
|---|---|---|---|---|
| 10154200 | 0.820 | 0.828 | 0.755 | 0.764 |
| 04296000 | 0.739 | 0.770 | 0.483 | 0.491 |
| 12020000 | 0.801 | 0.781 | 0.557 | 0.565 |
| 03180500 | 0.770 | 0.775 | 0.742 | 0.744 |
| 05592050 | 0.743 | 0.757 | 0.569 | 0.608 |
| 02450250 | 0.772 | 0.768 | 0.736 | 0.729 |

**Timing** (laptop, AC, `performance` profile, 12 threads, nothing else running; stage 2,
200 iterations):

| Basin | Catchments | Python calibrate.py (bmi-driver), wall | Rust `cfe-calib calibrate`, wall |
|---|---|---|---|
| Provo UT | 53 | 5.9 min | 1.5 s |
| Black R VT | 30 | 3.7 min | 0.9 s |
| Chehalis WA | 19 | 2.7 min | 0.7 s |
| Greenbrier WV | 58 | 6.3 min | 1.8 s |
| Robinson Ck IL | 34 | 4.1 min | 1.0 s |
| Sipsey AL | 31 | 3.8 min | 0.8 s |

That is 0.12–0.17 ms wall per catchment-iteration on 12 threads, about 1.4 core-ms. The Rust column
leaves out the one-time Noah pass (phase 4; on bmi-driver, ~0.3 core-s per catchment for 5 years)
and the bundle build (1.4 s for Provo). Small basins underuse 12 threads (19–58 catchments), so
VPU-scale throughput is better measured with `bench` (phase 2: 8,545 catchment-iterations/s).
