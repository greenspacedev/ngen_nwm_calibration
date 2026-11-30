# Frozen reference for the Rust CFE kernel (phase 0)

What the Rust kernel must reproduce bit for bit, and how the golden data were made.
Recorded 2026-11-25. Plan: `docs/cfe_rust_plan.md`.

## 1. Versions

| Item | Value |
|---|---|
| CFE source | NOAA-OWP/cfe `a349a95` (`external/cfe`, the commit in the awiciroh/ngiab v2.1.0 image) |
| CFE library | `/dmod/shared_libs/libcfebmi.so.1.0.0`, sha256 `1fbb791c9a2ac80f81efee812ef5b4b6f47502c149b6a146ff5a8dad960b7c43` |
| Noah library | `/dmod/shared_libs/libsurfacebmi.so`, sha256 `25c4a284b70b21f6e126f254267ed9af7dea434c166e1214f539176838fee496` |
| SLOTH library | `libslothmodel.so.1.0.0`, sha256 `53127f59076561cf31e5c2f112c7550b81d965f23aac1b054cad39569fd9382b` |
| Calibration image | `ngiab-bmidriver-fork:24bd5b8` (`sha256:d6909c23…`), bmi-driver fork `24bd5b8` |
| Golden-data image | `ngiab-bmidriver-fork:f64-86d6b46` (`sha256:67d9d480…`): the image above with bmi-driver rebuilt from fork branch `f64-output` @ `86d6b46` (`engine/bmi-driver-f64.Dockerfile`, `rust/validation/build_image.sh`). Same model libraries (hashes above checked in both images). |
| Image OS / libc | Rocky Linux 9.7, glibc 2.34 (laptop host: Ubuntu glibc 2.39) |
| CFE compiler | GCC 11.5.0 (Red Hat 11.5.0-11). `objdump`: 0 FMA (`vfmadd`) and 0 AVX scalar instructions; scalar SSE2 only. So no fused multiply-adds to match. |
| libm calls from CFE | `exp`, `pow`, `fmin` (dynamic, glibc) |

`f64-86d6b46` vs `24bd5b8` on the Chehalis baseline (19 catchments, CSV output, same
realization): the CSV files are byte-identical, and the f64 output rounded to 9 decimals equals
the CSV exactly. The rebuild changed only the output path.

## 2. How bmi-driver couples Noah and CFE

- Each location runs its models one after another, each over the **whole period**: SLOTH, then
  Noah for every step, then CFE for every step, reading Noah's stored outputs
  (`runner.rs: run`, `run_model`). Every model gets `num_steps + 1` updates, and outputs are
  recorded after each update, so a 5-year run (43,824 h) has 43,825 values per variable.
- CFE step k reads Noah output k (same 3600 s step: `resample_value` indexes `round(t / dt)`).
- Per step: set inputs, `update()`, then read outputs.
- `model_params` are applied after `initialize`, in sorted key order (`config.rs: param_values`),
  with `set_value`. String values parse with Rust `str::parse::<f64>`; JSON numbers parse with
  serde_json 1.0.145's default parser (no `float_roundtrip` feature). The golden realizations
  write every parameter as a repr string, so the models get exactly the values in `params.json`.

## 3. Unit conversions (exact arithmetic)

| CFE input | Source | bmi-driver | CFE |
|---|---|---|---|
| `atmosphere_water__liquid_equivalent_precipitation_rate` [mm h-1] | Noah `QINSUR` [m/s] | `v * 3600000.0000000005 + 0.0` (`scale = (1/1) / (0.001/3600)`, computed, not the literal 3.6e6) | `Update`: `aorc.precip_kg_per_m2 / 1000`, then `*= time_step_fraction` (1.0) |
| `water_potential_evaporation_flux` [m s-1] | Noah `EVAPOTRANS` [m/s] | none (passed as is) | `cfe()`: `potential_et_m_per_s * time_step_size` (int 3600 → 3600.0) |
| `ice_fraction_schaake`, `ice_fraction_xinanjiang`, `soil_moisture_profile` | SLOTH constants 0.0 | none | Schaake ice fraction forced to 0 when `is_sft_coupled` is off (it is) |

So per step: `rain_m = (QINSUR * 3600000.0000000005 + 0.0) / 1000 * 1.0`, `pet_m = EVAPOTRANS * 3600.0`.

## 4. CFE details that set the arithmetic

- **Config read** (`read_init_config_cfe`): `key=value[units]`; values parse with `strtod`
  (correctly rounded, same as Rust `parse`). NGIAB `.ini` keys used: `soil_params.{depth,b,satdk,
  satpsi,slop,smcmax,wltsmc,expon,expon_secondary}`, `max_gw_storage`, `Cgw`, `expon`,
  `gw_storage`, `alpha_fc`, `soil_storage`, `K_nash_subsurface`, `K_lf`,
  `nash_storage_subsurface`, `giuh_ordinates`, `refkdt`. All basins: `Schaake`, `GIUH`,
  2 Nash reservoirs, no root-zone AET, no SFT coupling.
- **At read time:** `gw.storage_m = gw_storage * max_gw_storage(ini)`;
  Schaake constant `refkdt * satdk / 0.000002`.
- **`init_soil_reservoir`** (`bmi_cfe.c:3163`), run in `Initialize` and again by `set_value` of
  `maxsmc, alpha_fc, wltsmc, b, slope, satpsi, Klf, satdk`. It recomputes everything below from
  the current parameters, so the end state does not depend on `set_value` order:
  - `Omega = (alpha_fc * 101325) / 9810 - 0.5` (int macros promote to double; left to right)
  - `lower = pow(Omega, 1 - 1/b) / (1 - 1/b)`, `upper = pow(Omega + D, 1 - 1/b) / (1 - 1/b)`
  - `wilting_point_m = wltsmc * D`; `storage_max_m = smcmax * D`
  - `coeff_primary = satdk * slop * 3600` (int time_step_size)
  - `storage_threshold_primary_m = smcmax * pow(1/satpsi, -1/b) * (upper - lower)`;
    the secondary threshold equals it; `coeff_secondary = K_lf`
  - `soil.storage_m = soil_storage * smcmax * D` (soil storage is reset)
- **`set_value("refkdt" | "satdk")`** recomputes the Schaake constant.
- **`set_value("max_gw_storage")`** changes `storage_max_m` only. The rescale branch tests the name
  `"storage_max_m"`, which never matches, so the initial groundwater storage stays
  `gw_storage * max_gw_storage(ini)`. This is the known quirk; replicate by default.
- `Kn` → `K_nash_subsurface`, `Cgw` → `gw.coeff_primary`, `expon` → `gw.exponent_primary`: plain copies.
- **GW reservoir:** exponential, `coeff_primary * (exp(expon * S / Smax) - 1.0)`.
- **Soil reservoir:** two outlets, exponents from the `.ini` (1.0 in all basins).
- **Time step `cfe()`** (`cfe.c`): ET from rain → ET from soil (if `storage > wilting_point`) →
  deficit `smcmax * D - storage` → Schaake (only if rain > 0) → `deficit < infiltration` cap →
  **previous step's** `flux_perc_m > deficit` cap (`cfe.c:189`) → add infiltration → soil fluxes →
  GW deficit cap on percolation → GW flux (capped at storage, with a `printf`) → GIUH → Nash
  subsurface → `Q_OUT = direct + nash + gw`.
- **Note:** with Schaake, `infiltration = P * Ic / (P + Ic)` and `Ic = deficit * (1 - e^-k)`, so
  `infiltration < deficit` whenever the deficit is positive. The cap at `cfe.c:161` (which sets
  storage to the maximum and then adds the infiltration again at `:202`) only fires if storage is
  already above the maximum. In the golden data no catchment's soil storage ever exceeds
  `smcmax * D`, including the edge draws with `slope = 0`. Keep the code path as written.
- **Outputs as BMI names:**
  - `Q_OUT`, `DIRECT_RUNOFF` = `GIUH_RUNOFF`, `NASH_LATERAL_RUNOFF`, `DEEP_GW_TO_CHANNEL_FLUX`
  - `SOIL_TO_GW_FLUX` (the post-cap `flux_perc_m`), `INFILTRATION_EXCESS`, `RAIN_RATE` (rain input before ET from rain: `cfe()` takes it by value)
  - `ACTUAL_ET`, `POTENTIAL_ET`, `SOIL_STORAGE`, `GW_STORAGE`
  - `SOIL_STORAGE_CHANGE` (from the start of the step to after the lateral flux)
  - `NWM_PONDED_DEPTH` (sum of the GIUH queue after the step)

## 5. Golden data

Generator: `rust/validation/make_golden.py` (uses `write_realization` from `scripts/calibrate.py`,
which is unchanged). Data: `runs/golden_cfe_v1/` (14 GB, not in git). Checksums in git:
`rust/validation/golden_manifest.csv` (one sha256 per basin, set and run, over its per-catchment
file hashes). Per-file and per-column hashes: `runs/golden_cfe_v1/manifest_{files,columns}.csv`.

| Set | Parameters | Period | Variables |
|---|---|---|---|
| `baseline` | template realization | WY2017–2021, 43,825 values | 14 CFE outputs + QINSUR, EVAPOTRANS, SNEQV |
| `calib15` | `runs/calib15_<gage>/best_params.csv` (13 CFE + Noah SCAMAX, HVT) | same | same |
| `stage2` | `runs/stage2_<gage>/best_params.csv` (13 CFE + stage-1 Noah where set) | same | same |
| `random/d000–d039` | Noah at template; CFE uniform over the stage-2 ranges (log10 for satdk, Cgw), seed `[20261125, gage]` | to score_end 2019-09-30 23:00, 26,280 values | Q_OUT, ACTUAL_ET, SOIL_STORAGE, GW_STORAGE |
| `random/d040–d049` | edges: Kn=0; Klf=0; slope=0; maxsmc max; Cgw max; Kn=Klf=0; all low; all high; slope=0 + satdk max + maxsmc min; expon max + max_gw_storage min + Cgw max | same | same |

Layout: `runs/golden_cfe_v1/gage-<id>/<set>/<run>/`
- `<cat>.f64`: little-endian f64, variable-major, `(n_vars, n_steps)`
- `<cat>.json`: columns, n_steps, start_epoch, interval
- `params.json`: the effective `model_params` per catchment, as strings: global merged with per-catchment
- `realization.json`: as run

Checks that passed during generation:
- Every file has exactly the requested columns; no NaN or Inf anywhere (11,925 files).
- In every random draw, Noah's QINSUR and EVAPOTRANS are bit-identical to the same catchment's
  baseline run (over the shorter period). So Noah is unaffected by CFE parameters, and the
  saved-Noah design of the kernel holds.
- No `set_value` failures in the bmi-driver logs.
- Section 3 arithmetic, applied with NumPy to the saved QINSUR and EVAPOTRANS, gives CFE's `RAIN_RATE`
  and `POTENTIAL_ET` bit for bit in all 675 baseline/calib15/stage2 catchment-runs.

Timing (laptop, AC, `performance` profile, 12 workers): 318 runs in 4.6 min of container time,
0.022–0.025 s wall per catchment-run, so about 0.3 core-s per catchment and 5 years of Noah + CFE.

## 6. Open items for phase 1

- Compare in the image (glibc 2.34) and on the host (2.39). glibc's `exp`/`pow` have used the
  same implementation since 2.28, but check that rather than assume it.
- A static musl build (phase 5) would use musl's libm. Keep glibc unless it is tested.
- Template `model_params` given as JSON numbers go through serde_json's default parser in
  production runs. The golden runs avoid that path (strings). The kernel CLI must parse
  parameters the same way calibrate.py hands them over, or round-trip exactly.

## 7. Phase 1 results (2026-11-25)

`cfe-core` against the golden data (`cargo run --release -p cfe-validation --bin golden`), comparing
bit patterns with no tolerance:

| Environment | Catchment-runs bit-identical | Values compared |
|---|---|---|
| Laptop host (Ubuntu glibc 2.39, rustc 1.100) | 11,925 / 11,925 | 1,596,746,250 |
| Golden-data image (Rocky 9 glibc 2.34, rustc 1.97) | 11,925 / 11,925 | 1,596,746,250 |

The comparison covers all 14 CFE outputs (13 distinct; GIUH_RUNOFF = DIRECT_RUNOFF) for baseline,
calib15 and stage2, and Q_OUT, ACTUAL_ET, SOIL_STORAGE and GW_STORAGE for the 50 random/edge draws,
at every step. The glibc-version question in section 6 is closed for these data: both libms give
the same bits.

Differential edge-case tests (`cfe-cref/tests/edge_cases.rs`, 18 tests): the C CFE is compiled
from `external/cfe` and driven through its BMI exactly as bmi-driver drives it. Every output is
compared bit for bit at every step, and each test asserts its scenario was actually reached:
- zero-rain dry-down to the wilting point
- saturated soil overflowing to runoff
- soil starting above its maximum (the `cfe.c:161` cap)
- groundwater at capacity (percolation capped)
- groundwater outflow larger than storage (C's WARNING count equals the Rust counter)
- PET greater than the available water
- negative PET (dew)
- exponents ≠ 1
- 1 and 3 Nash reservoirs, a 7-ordinate GIUH
- Kn = 0 and Klf = 0
- the `max_gw_storage` quirk and its fix
- the PET multiplier
- independence from `set_value` order
- 300 random catchments (wide parameter ranges, storms to 150 mm/h, dew), with mass-balance closure ≤ 1e-12 from valid starts

All pass on the host and in the image.

Findings:
- **`cfe.c:189` is effectively unreachable.** The branch compares the previous step's
  percolation with the soil deficit; it fires only if the soil ended the previous step above its
  maximum. Schaake can't produce that from `soil_storage ≤ 1`. It fired 0 times in the golden data
  and 2 times (rounding-level) in a saturated, fast-percolating synthetic case, where Rust matched C.
- **The `max_gw_storage` quirk can push water up from groundwater.** If the initial GW storage
  (`gw_storage` × the `.ini` max) exceeds the calibrated `max_gw_storage`, the GW deficit is
  negative at step 0. C then "caps" percolation to that negative value, moving water from GW into
  the soil (negative `SOIL_TO_GW_FLUX`), which can overfill the soil and break the mass balance.
  - In the six basins the initial storage is at most 0.0093 m, just below the 0.01 m lower bound
    of the stage-2 range, so it never happened.
  - A VPU catchment whose `.ini` `max_gw_storage` is above 0.2 m would hit it at the lower bound.
  - The phase-3 CLI should warn when `gw_storage_init_m` exceeds a catchment's lower bound
    (or use `--fix-gw-init`).
- C prints its groundwater WARNING every time the outflow is capped: 549,922 times in the golden
  runs. Rust counts it instead (`Counters::gw_flux_capped`).

Kernel speed, single thread, laptop on AC with the performance profile: 0.028 µs per step, which is
0.25 ms per catchment-year, about 0.75 ms per catchment-iteration for the 3 simulated years of
calibration. That compares with ~130 ms of physics in bmi-driver and the plan's ≤ 10 ms target.
This number includes storing every output; phase 2 measures throughput with streaming objectives.
