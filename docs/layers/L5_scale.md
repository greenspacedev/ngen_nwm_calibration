---
layer: 5
name: Scale
question: Can we run ~828k catchments reproducibly?
done_when: A CONUS run from one tagged commit, every run with a manifest, on the VM.
---

# Layer 5: Scale, pipeline and tooling

Tools: `ngencal` (basin / VPU CLI), the Rust CFE kernel (`rust/`, `cfe-calib`), the bmi-driver fork for Noah
and the full model, and the native engine (macOS and Linux). Kernel implementation decisions live in
[`rust/DECISIONS.md`](../../rust/DECISIONS.md) (student account); the plan is in [`cfe_rust_plan.md`](../cfe_rust_plan.md),
the CLI design in [`cli_plan.md`](../cli_plan.md), and phase 4 notes in [`notes_for_phase4.md`](../notes_for_phase4.md).

## Threads

| ID | Thread | Status | Next step | Links |
|---|---|---|---|---|
| Q5.1 | `ngencal vpu` (whole-VPU calibration) | done | merged (PR #6); still to add: stage 1, USGS and classify_v2 in VPU mode | F5.3, X5.2, X5.3 |
| Q5.2 | Rust kernel phase 4 (bulk data prep, VPU driver) | running | student account, branch `cfe-rust` | F5.1 |
| Q5.3 | Benchmark VM | done | rebuilt 2026-12-03 (24 vCPU EPYC 7532, 119 GiB, 856 GB /data); CPU type `host` since 2026-12-04 (ngiab-prep needs AVX); reproduces the Mac (F5.8); down since 2026-12-04 ~20:30 UTC (waiting on it: VPU 06 / 09 on T2, CONUS target means, X3.16's runs, Jemez diagnosis); next: VPU timing (X5.5) | F5.8, X5.6 |
| Q5.4 | Forcing prep cost and reliability | open | VPU 09 prep took 2 h 11 m, 19.6 GB; ngiab-prep hangs, hence a watchdog | F5.4 |
| Q5.5 | Run manifests and method versions (methodology §2) | done | merged (PR #13); the Mac runs from the clone `~/cal/ngencal-main` (checked 2026-12-02: tag and commit recorded) | D0.4 |
| Q5.6 | QC map tool / OmniMap merge | decide | share it, and merge into Josh's OmniMap (D5.3) | X1.4 |
| Q5.7 | Native engine | done | default on macOS and Linux; Docker optional | F5.6, D5.2 |
| Q5.8 | ngen NetCDF forcing bug, upstream report | open | Will to raise with Josh before filing upstream | F5.5, D5.4 |

## Findings

| ID | Finding | Label | Tags | Evidence | Status |
|---|---|---|---|---|---|
| F5.1 | The Rust CFE kernel is bit-for-bit with C CFE on 11,925 golden catchment-runs: 0.67 core-ms per catchment-iteration, vs ~130 ms per iteration in bmi-driver. Stage 2 is at parity with calibrate.py on six basins. | E | six basins | `results/cfe_rust/README.md` | current |
| F5.2 | ngen's per-step BMI glue is > 90% of instructions (physics < 10%). bmi-driver is 8–8.6× faster and matches ngen to 1.8e-6 (forked for per-catchment params). | E | Provo | profiling 2026-11-23; greenspacedev/bmi-driver | current |
| F5.3 | VPU 06: 14,167 catchments, 73 min on 16 cores, held-out 0.19 → 0.78 (12,719 pass QA). VPU 09: 11,134 catchments, calibration 48 min, −2.43 → 0.30 (8,041 pass QA). | E | T1 · M2 · B-region | `results/vpu06/README.md`; `runs/vpu09_mac/` | current |
| F5.4 | Joined 5-yr forcing is ~25 GB (VPU 06) and 19.6 GB (VPU 09); VPU 09's raw AORC cache is ~5.5 GB/week, so it preps in 1-month pieces. Kernel bundles are ~3.9 GB per 2,000-catchment block. | E | B-region | recaps 2026-11-30, 2026-12-01 | current |
| F5.5 | With `enable_cache: false` (the NGIAB default), ngen reads the wrong catchment's forcing rows whenever a process holds a subset of the file (all MPI runs). Came in with CIROH-UA/ngen PR #40. | E | | `docs/ngen-netcdf-forcing-bug.txt` | current |
| F5.6 | The native engine is bit-identical to Docker on Linux. macOS is not bit-identical (median KGE diff ~5e-5) and needs `-ffp-contract=off` on Noah and CFE. | E | | `engine/build_native.sh`; PR #1, #4 | current |
| F5.7 | Stage 1 dominates a basin's compute: Noah ~27 ms per catchment-year plus ~0.14 s per launch. Noah-only runs with f64 output take 0.39 → 0.31 s per iteration, same search path. | E | Black R VT | strategy history 2026-11-30 | current |
| F5.8 | The VM reproduces the Mac: Greenbrier 03180500 (T1 · M2 · B-dev, 4c9afbe) gives held-out 0.031 → 0.563 vs 0.566 on benchmac. Calibration years (0.704), ET/NWM (1.292), outlet vs USGS (0.74) and seeds (0.44–0.47) are identical. 5m48 end to end on 24 threads: prep 2m15, targets 1m07, snow 2m03, calibrate 11 s. ngiab-prep needs AVX: it dies with SIGILL on the generic QEMU CPU. | E | Greenbrier | `runs/m2rb-03180500` (VM and benchmac); `vm-setup/README.md` | current |

## Experiments

| ID | Experiment | Status | Date | Result |
|---|---|---|---|---|
| X5.1 | Profiling; bmi-driver fork with per-catchment params | done | 2026-11-23 | F5.2 |
| X5.2 | VPU 06 full region (blockwise kernel, benchmac) | done | 2026-11-30 | F5.3 |
| X5.3 | VPU 09 through `ngencal vpu` (first end-to-end CLI run) | done | 2026-12-01 | F5.3, F1.10 |
| X5.4 | Rust kernel phases 0–3 and parity test | done | 2026-11-26 | F5.1 |
| X5.5 | VM timing of a VPU (sets the budget, D3.3) | planned | | VM ready (Q5.3) |
| X5.6 | VM repro: Greenbrier 03180500 M2 at 4c9afbe vs benchmac | done | 2026-12-04 | F5.8 |

## Decisions

| ID | Decision | Status | Who | Date |
|---|---|---|---|---|
| D5.1 | The Rust CFE kernel is required for production (CONUS ≈ 38 days without it on 24 vCPU, 2–3.5 days with it) | made | Will | 2026-11-24 |
| D5.2 | Native engine is the default setup on macOS and Linux; Docker optional | made | Will | 2026-12-01 |
| D5.3 | Share the QC map and merge it into OmniMap | pending | Will | |
| D5.4 | Always `enable_cache: true` for NetCDF forcing | made | Will | 2026-11-23 |
| D5.5 | The repo is public; only tooling and related files go up | made | Will | 2026-12-01 |

## Detail

### Scaling path and compute (carried from the strategy doc §5, with the vpu-cli rows)


| Step | Catchments | Purpose |
|---|---|---|
| 6 test basins (done) | 225 | method works on held-out years [E] |
| 6 basins, two-stage (done) | 225 | ET near NWM and no perpetual snow, at a cost in flow KGE [E: `results/two_stage/summary.md`]; stage 2b testing whether warm start + tolerance recovers it |
| 44 basins, all 13 params x 3 seeds (done) | 1,668 | method across classes; arid fails [E: 2026-11-30 status rows] |
| VPU 06 Tennessee (done) | 14,167 | first full region: held-out 0.19 → 0.78, 73 min on 16 cores [E: `results/vpu06/README.md`] |
| VPU 09 Souris-Red-Rainy (next, `ngencal vpu 09`) | 11,204 | cold prairie, low runoff: class rules and target QA outside the humid east; no stage 1 snow yet |
| More VPUs (on the VM) | 10-85k each | extend region by region; VPU 16 waits on an arid strategy |
| CONUS | ~800k | production |

Compute estimates (bmi-driver ~0.2 s per catchment-5yr; core counts are laptop-core equivalents) [P, arithmetic only]:
- **Single-stage, 200 iterations, 5 yr:** 800k x 200 x 0.2 s = ~8,900 core-h. Stopping at the score end (3 simulated years) and using 150 iterations brings it to ~4,000 core-h. That matches the progress report's ~4,200 core-h.
- **One VPU (20k):** ~220 core-h for 5 yr / 200 iterations. That matches the "~200 core-hours" in the next-steps recap.
- **Two-stage with the Rust CFE kernel:**
  - Noah is ~60-70% of cost. Running it once per catchment (plus stage-1 DDS on the snow subset only) removes most of the cost.
  - The CFE stage at 10-100x faster becomes tens to a few hundred core-h for CONUS.
  - Expected total: well under 1,000 core-h, dominated by stage 1 on snowy catchments. This is unmeasured; the snow fraction of CONUS is unknown.
- **Storage for saved Noah outputs:** 2 vars x 43,824 h x 4 B ≈ 0.35 MB per catchment for 5 yr, so ~0.3 TB for CONUS (more for 10+ yr). This fits the 20 TB VM.
- **The bottleneck at CONUS is probably data prep, not model runs:** NWM extraction aligned to zarr chunks, AORC subsetting, and the crosswalk. The Sipsey AORC download alone took ~25 min.

Where the Rust CFE kernel fits [P]:
- It goes after stage 1 and the saved-Noah step. It runs K parameter sets x N catchments per call, with DDS in-process.
- Validate it against C CFE through bmi-driver outputs on the six basins before using it on the VPU.
- Until then, the VPU can run on bmi-driver, which is affordable at ~220 core-h.

