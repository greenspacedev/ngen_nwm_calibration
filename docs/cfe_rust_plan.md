# Rust CFE calibration kernel: plan (2026-11-24)

Goal: when the VM returns (~2026-12-01; same spec as before: 24 vCPU AMD EPYC 7532 with AVX2,
121 GiB RAM, storage growing to ~20 TB), we can set up quickly and start VPU calibration runs.
The Rust CFE kernel is required for that: it is what makes stage 2 (CFE vs NWM flow + ET)
affordable at 800k catchments. Companion to `docs/calibration_strategy.md`.

## 1. Why: the compute picture on the 24-vCPU VM

Estimates for CONUS (800k catchments, 200 DDS iterations, 3 simulated years per iteration,
stage 1 on ~25% of catchments). Per-catchment costs are measured on the laptop with bmi-driver;
the scenario totals are arithmetic.

| Scenario | Core-hours | Wall time on 24 vCPU |
|---|---|---|
| A. Today's tooling (bmi-driver + Python DDS, ~0.4 core-s per catchment-iteration incl. Docker/CSV overhead) | ~22,000 | ~38 days |
| B. Same, overhead removed (large batches; ~0.13 core-s) | ~7,200 | ~12.5 days |
| C. Stage 2 on the Rust kernel over saved Noah outputs | ~1,100–2,000 | ~2–3.5 days |

Stage 2 is ~80% of A and B: it runs on every catchment, and each iteration re-runs Noah (60–70% of
the physics) although Noah's parameters are fixed in that stage. At 500 iterations (stage 2b), A and B
grow by ~2.5× in stage 2. In C, stage 1 (Noah, still on bmi-driver) and data prep dominate.

## 2. What the kernel replaces

Today, per stage-2 iteration: write a realization JSON → start a Docker container → bmi-driver runs
Noah + CFE for every catchment → one CSV per catchment → Python reads the CSVs and scores →
DDS proposes the next set.

With the kernel:
1. Run Noah once per catchment (bmi-driver, stage-1 or table parameters) and save its two outputs
   that feed CFE: `QINSUR` (→ CFE `atmosphere_water__liquid_equivalent_precipitation_rate`) and
   `EVAPOTRANS` (→ `water_potential_evaporation_flux`). Verified in the realization's
   `variables_names_map`. SLOTH supplies ice fractions of 0, so frozen-soil coupling is off.
2. One Rust process loads a block of catchments (forcing, NWM targets, ranges) into memory and runs
   DDS for all of them: CFE step loop → streaming objective → next candidate. There are no files,
   containers or JSON inside the loop.

## 3. Scope of the port

CFE's physics is ~1,000 lines of C (`src/cfe.c` 700, `conceptual_reservoir.c`, `nash_cascade.c`,
`giuh.c`); the BMI wrapper is another 3,700 (`bmi_cfe.c`). Only the configuration NGIAB uses is
ported: every catchment in all six basins runs `surface_water_partitioning_scheme=Schaake`,
`surface_runoff_scheme=GIUH`.

In version 1:
- `cfe()` time step in the same order as the C: ET from rainfall → ET from soil (above wilting point)
  → soil deficit → Schaake partitioning → infiltration cap → percolation/lateral fluxes
  (`conceptual_reservoir_flux_calc`) → groundwater cap → baseflow → GIUH convolution → Nash
  subsurface cascade → `Q_OUT`.
- Derived quantities from initialization (`init_soil_reservoir`, `bmi_cfe.c:3163`): wilting-point
  storage, max soil storage, soil `coeff_primary = satdk·slop·Δt`, field-capacity threshold from
  `alpha_fc`, `coeff_secondary = K_lf`, Schaake constant `refkdt·satdk/2e-6`, initial storages from
  `soil_storage` and `gw_storage` fractions.
- What changes when a parameter is set through `set_value` during calibration. That includes the
  known quirk that `max_gw_storage` doesn't rescale the initial groundwater storage. Replicate it by
  default for equivalence; offer a flag to fix it.
- Carried-over state that looks like a bug but must match: `flux_perc_m` from the *previous*
  step is compared with the soil deficit (`cfe.c:189`). The groundwater-overflow `printf` becomes a counter.
- Mass-balance accumulators, used for acceptance checks.
- A **PET multiplier** parameter (default 1.0, exactly equal to the C when 1.0). It's the next
  candidate parameter in the strategy doc; building it in costs one multiply.

Not in version 1: Xinanjiang, Nash surface runoff (and its retention-depth ET), frozen-soil
coupling, soil-moisture-profile output, the ngen BMI wrapper.

## 4. Architecture

A Cargo workspace in this repo, `rust/`, versioned with the calibration code it serves:

```text
rust/
  cfe-core/    params, derived params, state, step(); no I/O; no allocation in step(); f64
  cfe-calib/   batch runner + DDS + objectives + CLI
    - reads the same TOML config schema as scripts/calibrate.py
      (target, objective kge | kge_et, et_weight, et_tolerance, et_scope, ranges incl. log, init_from, fixed)
    - et_scope = "total" adds Noah's losses to CFE ET: P - QINSUR - dSWE over the scoring window.
      These come from the forcing and the saved Noah outputs, so they are constant per catchment and
      can be computed once before the DDS loop (see calibrate.py load_precip / kge_et)
    - rayon over catchments; per catchment the DDS loop runs sequentially in memory
    - objectives computed while streaming (sums, squares, cross-products, ET totals), so no
      time × catchment × candidate output array is stored
    - writes best_params.csv and history.csv in the formats calibrate.py writes, so
      evaluate.py and summarize scripts keep working
  validation/  golden-data generator (bmi-driver binary output) and comparison tests
```

Choices:
- **Rust CLI first, Python bindings later.** One static binary is the simplest thing to deploy on the
  VM, and the DDS logic is small (~100 lines in calibrate.py). PyO3 can come later for notebooks.
- **Array-of-structs per catchment, threads across catchments.** The step is branchy and cheap, so
  this layout is enough at first. Revisit SIMD only if profiling says so.
- **Numerics:** f64, the C's order of operations, no fast-math. Rust doesn't fuse multiply-adds unless
  asked. `exp`/`pow` go to the same glibc libm on Linux, so bit-for-bit is a realistic target.
- **Memory:** forcing for 20k catchments × 26k hours × 2 variables × 8 B ≈ 8.4 GB, which fits in
  121 GiB. Larger VPUs run in catchment blocks.

## 5. Validation

1. **Freeze the reference:** CFE at the commit in the NGIAB image (`external/cfe`) and the
   bmi-driver fork at `24bd5b8`. Document bmi-driver's unit conversions for the two inputs and copy
   their exact arithmetic. Seen in its log: QINSUR m/s → mm h-1 is `× 3600000.0000000005`, a
   computed factor, not the literal 3.6e6.
2. **Golden data:** bmi-driver runs with *binary* output (the CSV path loses precision)
   [Phase 0 finding: all of bmi-driver's binary writers (NetCDF, Zarr, Parquet) store f32, so the fork got a
   lossless `output_format = "f64"` (branch `f64-output`); see `rust/validation/REFERENCE.md`.] for the six
   basins. Parameter sets: baseline, calib15, stage 2, plus ~50 random draws per catchment across the
   ranges, including the edges that DDS finds (Kn = 0, Klf = 0, maxsmc high, Cgw high). Every step's
   `Q_OUT`, `ACTUAL_ET` and storages.
3. **Bit-for-bit target** on every variable and step. If not reached, report the first differing step
   and variable, and require max relative difference ≤ 1e-12.
4. **Edge cases:** soil full / overflow back to runoff, groundwater at capacity, zero rain, PET greater
   than available storage, exponents ≠ 1.
5. **Objective replay:** feed the candidates from an existing Python `history.csv` (e.g.
   `runs/stage2_10154200`) to the kernel and require the same `kge` / `flow_kge` / `et_ratio` per row.
   This validates the objectives without having to reproduce NumPy's random stream.
6. **Calibration parity:** stage 2 on the six basins with the Rust DDS. Held-out catchment KGE and ET
   ratio within the run-to-run noise of the Python version (different random streams), and timing
   reported.

## 6. Phases

| Phase | Work | Done when | Effort |
|---|---|---|---|
| 0 | Freeze references; unit-conversion notes; golden-data generator with binary output | golden files and checksums for six basins | ~0.5 day |
| 1 | `cfe-core` single-catchment step and initialization | bit-for-bit on golden data, edge-case tests pass | 1–2 days |
| 2 | Batch runner + streaming objectives | objective replay matches; throughput measured on the laptop | ~1 day |
| 3 | DDS + CLI on the existing TOML configs; csv outputs | parity run on six basins; `evaluate.py` works on its output | 1–2 days |
| 4 | Per-VPU data path: Noah pass (bmi-driver, Noah outputs only, binary) → arrays; NWM flow + ET targets per catchment block | a full basin runs end to end from raw inputs | ~1 day |
| 5 | VM packaging: static binary / image, a step in `vm-setup/README.md`, benchmark on 24 vCPU | VM benchmark recorded; VPU run can start | ~0.5 day |
| 6 (later) | PET-multiplier experiments, Xinanjiang/Nash, ngen BMI wrapper (bmi-rs), PyO3 | as needed | — |

About 5–7 working days for phases 0–5. Phases 0–3 don't need the VM, so they can be done before it
returns. Phase 5 is the first thing to run once it's up.

## 7. Performance targets

- CFE is a few hundred floating-point operations per step. Target ≤ 10 ms per catchment-iteration for
  3 simulated years on one core, against ~130 ms of physics plus overhead today in bmi-driver. That's
  ≥ 10× for stage 2 before counting the Noah run it skips.
- Stage 2 for one VPU (20k catchments × 200 iterations) at 10 ms is ~11 core-hours: under 30 minutes on 24 vCPU.
- Measure on the laptop in phase 2 and on the VM in phase 5, and update section 1 and the strategy doc.
- **Measured on the laptop (2026-11-26, phase 2):** 0.67 core-ms per catchment-iteration (3 simulated
  years, `kge_et`, single thread), 8,545 catchment-iterations/s on 12 threads (6 cores). That is
  ~15× under the 10 ms target. At that rate, stage 2 for one VPU (20k × 200) is ~1 core-hour, and
  for CONUS (800k × 200) ~30 core-hours, plus the one-time Noah pass. VM numbers: phase 5.

## 8. Ready-on-VM checklist (beyond the kernel)

These run in parallel with the kernel work and are needed for a VPU run:
- `vm-setup/README.md` (13 steps, never run end to end) plus the admin requests list.
- Images: `ngiab-bmidriver-fork:24bd5b8` (`engine/`) for stage 1 and the Noah pass; `awiciroh/ngiab`
  for evaluation; the Rust kernel binary.
- **Bulk VPU data prep: the biggest gap.** Today each basin is preprocessed separately (Provo: 5.2 min
  for 53 catchments, ~6 s each, ~55 days at CONUS scale). Needed: a VPU-level NGIAB preprocess (gpkg
  subset + AORC forcing), and chunk-aligned bulk pulls of NWM CHRTOUT (flow targets) and LDASOUT
  (land targets; one CONUS pass is ~80 GB). Pick the first VPU now.
- Results sync off the VM (`pull-results.sh`) and resumable runs (calibrate.py already resumes; the
  Rust CLI should checkpoint per catchment block).

## 9. Risks

- **Bit-for-bit may fail** on a libm difference or a hidden float order in the BMI wrapper. The
  fallback is the 1e-12 tolerance plus the replay test.
- **Noah outputs saved as text lose precision.** Use bmi-driver's binary output for golden data and
  for the production Noah pass.
- **Upstream CFE changes** (Fred Ogden's snow update is coming). Pin the version and port deltas on
  purpose, with the golden tests rerun.
- **Stage 1 stays on bmi-driver** (~1,000–1,400 core-hours at CONUS). That's acceptable. A Noah port
  remains out of scope unless measurements say otherwise (see the 2026-11-23 review of the Rust plan).

## 10. Decisions (settled by Will, 2026-11-25)

1. Location: `rust/` in this repo.
2. Interface: a Rust CLI first. Python bindings only if measurements later justify them.
3. The PET multiplier is in version 1, with a default of 1.0 so the kernel stays equivalent to C CFE.
4. `max_gw_storage` quirk: replicate it by default, with a flag that enables the fix.
5. First VPU for the scale-up run: VPU 16 (Great Basin; contains the Provo test basin, gage 10154200).

## 11. Handoff to the implementing agent

This plan will be implemented by a separate agent session with no memory of the work that produced it.
Everything it needs is in this repo; start here.

**Read first, in this order:** `~/code/BYU Hydroinformatics/AGENT_CONTEXT.md` (local, not in the
repo: Will's preferences, sharing the laptop with another Claude account, project background); this file; `README.md` (layout, known issues);
`docs/calibration_strategy.md` (why two stages, what the objectives are); `scripts/calibrate.py`
(the Python harness the kernel must match: `ParamSpace`, `dds_candidates`, `kge_matrix`, `kge_et`,
`initial_values`, `write_realization`, `load_target`, `load_land`); `external/cfe/src/cfe.c`,
`conceptual_reservoir.c`, `nash_cascade.c`, `giuh.c`, and `init_soil_reservoir` / `set_value` in
`bmi_cfe.c`.

**Environment (the laptop; the VM gets the same once it's back):**
- Python is run with `uv run --no-project --with "pandas,numpy,xarray,netcdf4" python ...` (there is no
  system `python`). Scripts locate the repo relative to themselves.
- Docker images: `ngiab-bmidriver-fork:24bd5b8` (built from `engine/bmi-driver-fork.Dockerfile`; the fork
  source is `../bmi-driver`, branch `per-catchment-params`) and `awiciroh/ngiab`. The data must be mounted
  at `/ngen/ngen/data` or the ngiab image segfaults.
- Data (not in git): `basins/gage-<id>_5yr/` NGIAB folders, `data/nwm/gage-<id>/` targets (CHRTOUT flow
  `nwm_chrtout_*.nc` + `crosswalk.csv`, land `nwm_ldasout_*.nc`), `runs/<name>/` outputs. Six basins:
  10154200, 04296000, 12020000, 03180500, 05592050, 02450250.
- A reference run to replay against: `runs/stage2_10154200/` (`config.toml`, `history.csv` with
  `kge`, `flow_kge`, `et_ratio` per candidate, `best_params.csv`). Stage 1 values it held fixed:
  `runs/stage1_10154200/best_params.csv`.
- To generate a reference CFE run for any parameter set: `write_realization(...)` + `run_model(...)` from
  `calibrate.py` with `output_variables` such as `["Q_OUT", "ACTUAL_ET", "QINSUR", "EVAPOTRANS"]`. Output
  lands in `<work>/outputs/bmi-driver/<cat>.csv`, which is text; phase 0 needs a binary output path
  (bmi-driver has zarr/parquet output features; its NetCDF output crashes with more than one worker).

**Rules:**
- Work on a new branch off this one; commit as `greenspacedev <212764128+greenspacedev@users.noreply.github.com>`;
  never push to main.
- Don't modify or delete anything under `runs/` that you didn't create; write new runs under new names.
- `scripts/calibrate.py` stays the reference implementation. Change it only to add output hooks the
  validation needs, and say so in the commit.
- Report results honestly: if bit-for-bit fails, report the first differing step and variable rather
  than loosening the tolerance quietly.

**Decisions in section 10:** settled; follow them as written.

**Done when:** phases 0–3 meet their acceptance criteria in section 6. The agent reports per-catchment
timing on the laptop and leaves the phase 4–5 VM steps as a checklist.

## 12. Status (2026-11-26) and the phase 4–5 checklist

Phases 0–3 are done on branch `cfe-rust`. Results: `results/cfe_rust/README.md`; reference
semantics: `rust/validation/REFERENCE.md`; decisions taken overnight, and how to revert each:
`rust/DECISIONS.md`.

### Phase 4: per-VPU data path (checklist)

- [ ] **Noah-only pass.** Drop CFE from the realization (SLOTH + Noah only) and keep
      `output_variables = ["QINSUR", "EVAPOTRANS", "SNEQV"]` with `output_format = "f64"`.
      - This needs the bmi-driver fork's `f64-output` branch (86d6b46, pushed 2026-11-26) and an
        image built from it. Decide whether f64 output goes into the production image or stays a
        separate tag.
      - Check that the Noah-only QINSUR/EVAPOTRANS are bit-identical to the coupled run's (compare
        with `runs/golden_cfe_v1/*/baseline/run`). They should be: bmi-driver runs Noah over the
        whole period before CFE.
- [ ] **Bundles from the Noah pass.** `rust/validation/make_bundle.py <config> <noah_dir> <out>`
      already takes any Noah output folder.
      - At VPU scale, write one bundle per catchment block: 20k catchments × 43,825 steps × 6 f64
        series is ~42 GB, so use ~2,000 catchments per bundle (~4 GB).
      - `cfe-calib calibrate` runs one bundle per call and checkpoints per catchment block.
      - Optionally store only up to `score_end` for calibration.
- [ ] **VPU targets.** Build a VPU crosswalk and do chunk-aligned bulk pulls of NWM CHRTOUT
      (flow) and LDASOUT (ET). `load_target` / `load_land` should then read the VPU files; the
      bundle format doesn't change.
      - In progress (2026-11-26): `scripts/fetch_nwm_vpu.py` (region → pull-flow → pull-land →
        extract) and `scripts/compare_nwm_extract.py`. Extract writes the per-basin folder format,
        so no reader changes. VPU 16: 34,401 catchments, 94,900 NWM reaches (4 not in the zarr),
        25 of 93 CHRTOUT reach chunks and 9 LDASOUT tiles over 66 time chunks; ~30 GB flow +
        ~40 GB land to download.
      - Test on Provo (`runs/vpu_targets_test/10154200/region`): flow pulled 66/66; land paused at
        28/66 when the laptop went offline. Resume with `pull-land` (it skips finished chunks),
        then `extract --basin basins/gage-10154200_5yr` and compare with `data/nwm/gage-10154200`.
      - Not yet validated. Then Black R VT (split reach) and the full VPU 16 pull, here or on the VM.
- [ ] **Noah parameters.** The bundle records the config's `fixed_params`, and `calibrate` refuses
      a mismatch. For two-stage runs, make the stage-2 bundle from a Noah pass with the stage-1
      `best_params.csv`.
- [x] **GW quirk check.** VPU 16 `.ini` files with `max_gw_storage > 0.2 m` would trigger the
      upward-percolation quirk at the 0.01 m lower bound. `cfe-calib calibrate` logs a WARNING with
      the count. Decided (Will, 2026-11-26): keep the C behaviour as the default, with the warning;
      `--fix-gw-init` stays available.
- [ ] **Done when:** one basin runs end to end from raw inputs (Noah pass → bundle → calibrate →
      `evaluate.py`).

### Phase 5: VM packaging (checklist)

- [ ] Build `cfe-calib` against glibc, not static musl: musl's libm would change the bits. Build
      inside the Rocky 9 image (`cargo build --release -p cfe-calib`, Rust 1.97 works; see
      `rust/README.md`) and copy the binary, or build on the VM.
- [ ] Rerun `cargo test --release --workspace` and the `golden` binary on the VM. Both must pass
      bit for bit, which verifies the VM's libm.
- [ ] Add a `vm-setup/README.md` step: install rustup user-local, build, run the tests.
- [ ] Benchmark on the 24 vCPU VM with `cfe-calib bench --bundle <bundle> --config <cfg>
      --candidates 200` at 1, 12 and 24 threads. Record the result in sections 1 and 7 and in the
      strategy doc.
- [ ] Then the VPU 16 run: stage 1 on bmi-driver, Noah pass, bundles, `cfe-calib calibrate` per
      bundle, `evaluate.py` on held-out years.
