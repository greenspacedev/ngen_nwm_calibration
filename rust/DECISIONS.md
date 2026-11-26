# Decisions made while implementing the Rust CFE kernel

Calls made without Will's input (he authorized working through phases 2–3 overnight on
2026-11-25 and asked for every judgment call to be logged and easy to revert). Newest last. Each
entry says what was decided, why, and how to undo it.

| # | Phase | Decision | Why | How to revert |
|---|---|---|---|---|
| 1 | 0 | Golden data come from a rebuilt bmi-driver with a lossless `output_format = "f64"` (fork branch `f64-output` @ 86d6b46, image `ngiab-bmidriver-fork:f64-86d6b46`). Approved by Will. | All existing binary writers are f32. | n/a |
| 2 | 0 | Golden realizations pass every `model_params` value as a repr string. | bmi-driver parses strings with Rust's correctly rounded parser; JSON numbers go through serde_json's default parser, which isn't guaranteed to be. | `stringify_params` in `validation/make_golden.py`. |
| 3 | 1 | `cfe-core` reproduces C quirks by default: the `max_gw_storage` initial-storage quirk, the `cfe.c:189` previous-percolation branch, the C `min` macro, and the dead stores. | Bit-for-bit equivalence. `Options::fix_gw_init = true` fixes the GW quirk. | Set `fix_gw_init` (CLI flag `--fix-gw-init` in phase 3). |
| 4 | 2 | PET multiplier arithmetic copies bmi-driver ≥ 7dd77ad `input_scale:`: `evap * m + 0.0`, skipped when `m == 1.0`. | So stage 2c/2d runs (made with that image) replay exactly. It differs from `evap * m` only in the sign of zero. | `Cfe::step` in `cfe-core/src/model.rs`. |
| 5 | 2 | Streaming KGE uses Welford's update for the simulated mean and variance, and the known observed mean for the covariance. | The first version (sums shifted by the observed mean) lost digits on the 0.01 km² sliver catchment: one replay row was 1.7e-10 off. Welford brought it to 1.5e-13. | `Scorer::evaluate` in `cfe-calib/src/objective.rs`. |
| 6 | 2 | Objective replay pass criterion is \|rust − python\| ≤ 1e-10 on kge, flow_kge, et_ratio and et_noah_mm. It was set before the first measurement and not changed afterwards. | The scores can't be bit-identical: NumPy sums pairwise, the kernel streams. The model outputs themselves are bit-identical (phase 1). | `--tol` on `cfe-calib replay`. |
| 7 | 2 | Replay parses history parameter values with serde_json's default float parser. | That is how bmi-driver received them from calibrate.py's realization JSON. | `replay` in `cfe-calib/src/main.rs`. |
| 8 | 2 | Input bundles (`cfe-bundle-1`: meta.json + noah.f64 + obs.f64) are written by `validation/make_bundle.py`, using calibrate.py's own `load_target` / `load_land` / `load_precip`. Phase 2–3 bundles take Noah series from the golden data (`stage2/run` where the config has `fixed_params`, else `baseline/run`). | Keeps the target definitions in one place (calibrate.py). Phase 4 replaces the Noah source with a Noah-only pass. | Bundles live in `runs/bundles/` (not in git); regenerate as needed. |
