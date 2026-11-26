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
