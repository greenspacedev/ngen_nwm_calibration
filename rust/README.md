# Rust CFE calibration kernel

Plan: `docs/cfe_rust_plan.md`. Reference semantics and golden data: `validation/REFERENCE.md`.

| Crate | What |
|---|---|
| `cfe-core/` | CFE port (Schaake + GIUH): `.ini` parser, `Params` (13 BMI names + `pet_multiplier`), `Cfe::new` / `reset` / `step`. No I/O, no allocation in `step`. |
| `cfe-cref/` | Test-only: the C CFE from `../external/cfe` (a349a95) compiled with a BMI shim; `tests/edge_cases.rs` runs C and Rust side by side. |
| `validation/` | `golden` binary: bit-for-bit comparison against `runs/golden_cfe_v1`; plus the golden-data generator (`make_golden.py`) and image build script. |

## Commands

Rust is installed user-locally (`~/.cargo/bin`; add it to `PATH`).

```bash
cd rust
cargo test --release --workspace          # unit + differential edge-case tests (needs ../external/cfe)
cargo run --release -p cfe-validation --bin golden            # all golden data
cargo run --release -p cfe-validation --bin golden -- --filter gage-10154200/stage2 --threads 1
```

The same inside the golden-data image (glibc 2.34, the libm the golden data came from):

```bash
R="$HOME/code/BYU Hydroinformatics/ngen_nwm_calibration"; W="$R/.claude/worktrees/cfe-rust"
docker run --rm --user $(id -u):$(id -g) -e HOME=/tmp -e CARGO_HOME="$W/rust/target-image/cargo-home" \
  -e CARGO_TARGET_DIR="$W/rust/target-image" -v "$R:$R" -w "$W/rust" --entrypoint bash \
  ngiab-bmidriver-fork:f64-86d6b46 -c 'cargo test --release --workspace && cargo run --release -p cfe-validation --bin golden'
```

(The repo is mounted at its own path so the `runs/`, `basins/`, `external/` symlinks resolve.)
