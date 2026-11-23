# Where calibration time goes, and how to cut it (laptop, 2026-11-23)

Machine: AMD Ryzen 5 7640U, 6 cores / 12 threads, on AC, `performance` profile.
Image: `awiciroh/ngiab` v2.1.0 (ngen aebd1ee; models built `-DCMAKE_BUILD_TYPE=Release`, no `-march`).
Basin: Provo (gage-10154200), 53 catchments, 5 years hourly (43,824 steps), baseline parameters.
Scripts: `profiling/profile_components.py` (A-F), `profiling/Dockerfile` (valgrind),
`profiling/bmi-driver.Dockerfile` (G). Raw output: `results.json`, `D_*`, `G_*` in this folder.

## Headline

**Noah and CFE aren't slow; ngen's glue around them is.** Under callgrind, Noah's physics is ~5.5%
of instructions and CFE's under 2%; over 90% is ngen re-querying BMI metadata by name, string
conversion between C and Fortran, setting values by name, and forcing reads, every timestep.
Josh's `bmi-driver` runs the same model libraries **8x faster on one core and 8.6x faster in
parallel**, with outputs matching ngen to ~3 parts per million (the precision of its CSV output).

## Measurements

### A. One catchment, 5 years, by component (median of 3)

| Configuration | ngen simulation time | Adds |
|---|---:|---|
| SLOTH only (framework floor) | 0.31 s | |
| SLOTH + CFE | 0.70 s | CFE ~0.39 s |
| Noah only | 1.40 s | Noah ~1.1 s |
| Full model, `Q_OUT` output only | 1.70 s | |
| Full model, all CFE outputs | 2.10 s | +0.40 s (24%) for output |
| Full model, no catchment output | 1.62 s | |

Initialization: 0.09 s. Python interpreter start (ngen is built with Python even when no Python
model is used): ~9% of a 1-year run's instructions, ~2% of 5 years.

### B. Fixed cost per process

1-day run: 0.32 s wall (init 0.09 s, simulation 0.007 s); an empty container is 0.20 s.
**Per-process startup is not a problem**, including the Fortran text-file reads, at multi-year runs.

### C. Parallel scaling (one 53-catchment iteration, per-catchment `ngen-serial` pool)

| Processes | Wall | Core-s per catchment |
|---:|---:|---:|
| 1 | 96.0 s | 1.81 |
| 2 | 50.1 s | 1.89 |
| 3 | 35.7 s | 2.02 |
| 6 | 19.9 s | 2.25 |
| 9 | 19.1 s | 3.24 |
| 12 | 17.5 s | 3.96 |

Near-linear up to the 6 physical cores; hyperthreads add ~12%. The pool is close to optimal on
this CPU; the work per catchment is what needs to shrink.

### D. Callgrind, full model, 1 year (instructions, inclusive)

| Where | Share |
|---|---:|
| `Bmi_Module_Formulation::do_bmi_sets_with_full_refetch` (per-step input plumbing) | 70.6% |
| BMI metadata queries per step: Fortran `GetVarType` 10.2%, `GetVarUnits` 8.5%, `GetVarNbytes` 2.8%, `GetVarItemsize` 1.9%; C/C++ adapters ~5%; models' own `get_var_*` ~4% | ~32% |
| `SetValue` by name (Fortran 10.4%, C 2.6%) | 13% |
| NetCDF forcing reads | 10.4% |
| `get_bmi_output_var_name` | 4.6% |
| Unit conversion | 2.2% |
| **Noah physics** (`noahowp_update` -> `solve_noahowp`) | **5.5%** |
| Exclusive top: Fortran `len_trim` 19.3%, `memcmp`/`strcmp`/string compare/`select case` ~14%, `malloc`/`free` ~11% | |

Variable metadata (type, units, size) never changes during a run, but ngen asks for it by name for
every input of every module every hour. Noah's BMI answers with `select case` over trimmed
strings, and each call converts the name between C and Fortran strings.

### E. Simulated vs scored years

Calibrating on WY2018-2019 still simulated through 2021. Stopping at the end of scoring:
**17.2 s -> 11.0 s per iteration (-36%)**, identical scores (checked: per-catchment KGE equal).
Now the default in `calibrate.py` (`stop_at_score_end`, on).

### F. MPI with the forcing cache on

`ngen-parallel`, 12 ranks: 17.4 s, the same as the per-catchment pool (17.5 s).

### G. bmi-driver (joshcu/bmi-driver e91fbc2, same model libraries, same realization)

| | ngen | bmi-driver | Speedup |
|---|---:|---:|---:|
| 53 catchments x 5 yr, 1 core | 87.2 s | 10.9 s | 8.0x |
| same, parallel (ngen pool 12 / bmi-driver -j 12) | 17.2 s | 2.0 s | 8.6x |
| same, bmi-driver -j 6 | | 2.3 s | |

Q_OUT agreement over 53 catchments x 43,824 hours: max relative difference 3.3e-6, volume
difference < 4e-6, correlation 1.000. bmi-driver writes 4 significant digits; that rounding is
the whole difference.

Limits for calibration today: one parameter set for all catchments (no per-catchment
`model_params`), and array-valued `model_params` are dropped. CFE's parameters can still be set
per catchment through each catchment's `.ini` (bmi-driver fills `{{id}}` in `init_config`).
Noah's SCAMAX/HVT come from Noah's tables, so per-catchment values need either a small
bmi-driver feature or a per-catchment parameter table directory.

## What each improvement is worth

Per catchment per 5 simulated years, one physical core: ngen 1.8 s; bmi-driver 0.21 s.

| Change | Effect | Status |
|---|---|---|
| Don't simulate past the scoring window | -36% to -40% per iteration | done, verified |
| Write only `Q_OUT` | avoids +24% | done |
| ~150 instead of 200 DDS iterations | -25% (44/53 catchments within 0.02 KGE of final by 150) | config choice |
| bmi-driver instead of ngen for the catchment models | 8-8.6x | needs per-catchment params (CFE via .ini works now) |
| Two-stage (Noah fixed, then CFE only from cached Noah outputs) | Noah is ~60% of ngen time; with bmi-driver CFE-only is a fraction of a second per catchment-5yr | matches the "Noah first, then CFE" plan |
| Cache BMI metadata in ngen (query once at init) | likely 1.5-2x for ngen itself (~1/3 of instructions are metadata queries; bmi-driver's 8x is the ceiling for a lean driver) | ngen change; upstream conversation |
| Skip Python interpreter start in ngen | ~2% at 5 yr | build option |
| Compiler flags (`-march=native`) | little: physics is <10% of time | not worth it now |

Rough CONUS cost (800k catchments, 150 iterations, 3 simulated years):
ngen ~36,000 core-hours; bmi-driver ~4,200 core-hours. Laptop-core numbers; the VM's EPYC cores
will differ.
