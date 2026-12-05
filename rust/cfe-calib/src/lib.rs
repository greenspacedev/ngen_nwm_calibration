//! Batch CFE calibration over saved Noah outputs (docs/cfe_rust_plan.md): input bundles,
//! streaming objectives matching scripts/calibrate.py, parameter space from its TOML configs.

pub mod bundle;
pub mod cluster;
pub mod dds;
pub mod flowmetric;
pub mod mask;
pub mod objective;
pub mod optim;
pub mod realization;
pub mod run;
pub mod series;
pub mod space;

use objective::{EtScope, Objective};

/// The objective of a calibrate.py `[run]` table (`objective`, `et_weight`, `et_tolerance`,
/// `et_scope`); only flow targets (`target = "flow"`).
pub fn objective_from_run(run: &toml::Value) -> Result<Objective, String> {
    let s = |k: &str| run.get(k).and_then(|v| v.as_str());
    let x = |k: &str, d: f64| run.get(k).and_then(|v| v.as_float().or(v.as_integer().map(|i| i as f64))).unwrap_or(d);
    if s("target").unwrap_or("flow") != "flow" {
        return Err("only target = \"flow\" is supported by the CFE kernel".into());
    }
    match s("objective").unwrap_or("kge") {
        "kge" => Ok(Objective::Kge),
        "kge_et" => Ok(Objective::KgeEt {
            weight: x("et_weight", 1.0),
            tolerance: x("et_tolerance", 0.0),
            scope: match s("et_scope").unwrap_or("cfe") {
                "cfe" => EtScope::Cfe,
                "total" => EtScope::Total,
                o => return Err(format!("et_scope must be 'cfe' or 'total', not {o:?}")),
            },
        }),
        o => Err(format!("unsupported objective {o:?}")),
    }
}

pub fn read_config(path: &std::path::Path) -> Result<toml::Value, String> {
    let t = std::fs::read_to_string(path).map_err(|e| format!("{}: {e}", path.display()))?;
    toml::from_str(&t).map_err(|e| format!("{}: {e}", path.display()))
}
