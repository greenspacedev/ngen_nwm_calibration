//! Rust port of the NOAA-OWP CFE model (commit a349a95, the one in the awiciroh/ngiab image) for
//! calibration: Schaake or Xinanjiang partitioning, GIUH surface runoff, subsurface Nash cascade, exponential
//! groundwater reservoir. See `rust/validation/REFERENCE.md` for what "the same as C" means here.
//!
//! Numerics: f64 throughout, the C's order of operations, no fused multiply-adds, `exp`/`pow` from
//! the platform libm (glibc on Linux, as the C library uses). The goal is bit-for-bit equality
//! with C CFE driven by bmi-driver; `rust/validation` checks it against golden data.
//!
//! ```no_run
//! use cfe_core::{Cfe, CfeConfig, Options, Params};
//! let cfg = CfeConfig::from_file("cat-1.ini").unwrap();
//! let mut p = Params::from_config(&cfg);
//! p.set("satdk", 2e-6).unwrap();
//! let mut m = Cfe::new(&cfg, &p, Options::default());
//! let out = m.step(1e-7, 2e-8); // Noah QINSUR [m/s], EVAPOTRANS [m/s]
//! println!("{}", out.q_out);
//! ```

pub mod config;
pub mod giuh;
mod model;
mod params;

pub use config::{CfeConfig, ConfigError, Partitioning};
pub use model::{Cfe, Counters, MassBalance, Options, StepOut, QINSUR_TO_MM_PER_H, OUTPUT_NAMES};
pub use params::{Param, Params, UnknownParam};
