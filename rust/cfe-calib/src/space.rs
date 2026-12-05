//! Parameter space of a calibrate.py TOML config (`[params.CFE]`), mirroring `ParamSpace`:
//! each entry is `[min, max]`, `[min, max, "log"]` or `{ range = [min, max], log = true }`;
//! "log" searches in log10 space. `input_scale:water_potential_evaporation_flux` is the PET
//! multiplier. Only CFE parameters can be calibrated by this kernel.

use cfe_core::Param;

#[derive(Clone, Debug)]
pub struct ParamSpace {
    pub params: Vec<Param>,
    /// column names as calibrate.py writes them, e.g. "CFE.satdk"
    pub columns: Vec<String>,
    /// bounds, in log10 space where `log`
    pub lo: Vec<f64>,
    pub hi: Vec<f64>,
    pub log: Vec<bool>,
}

pub const PET_SCALE_KEY: &str = "input_scale:water_potential_evaporation_flux";

/// Map a `[params.CFE]` key (or history column suffix) to a kernel parameter.
pub fn param_for_key(key: &str) -> Result<Param, String> {
    if key == PET_SCALE_KEY {
        return Ok(Param::PetMultiplier);
    }
    Param::from_name(key).map_err(|e| e.to_string())
}

fn f(v: &toml::Value, what: &str) -> Result<f64, String> {
    v.as_float()
        .or_else(|| v.as_integer().map(|i| i as f64))
        .ok_or_else(|| format!("{what}: not a number"))
}

impl ParamSpace {
    /// From the `[params]` table of a calibrate.py config.
    pub fn from_toml(params: &toml::Value) -> Result<ParamSpace, String> {
        let tab = params.as_table().ok_or("[params] is not a table")?;
        let mut s = ParamSpace { params: vec![], columns: vec![], lo: vec![], hi: vec![], log: vec![] };
        for (model, entries) in tab {
            if model != "CFE" {
                return Err(format!("[params.{model}]: only CFE parameters can be calibrated by the kernel"));
            }
            for (name, spec) in entries.as_table().ok_or("[params.CFE] is not a table")? {
                let (lo, hi, log) = match spec {
                    toml::Value::Array(a) => {
                        let log = a.len() > 2 && a[2].as_str() == Some("log");
                        (f(&a[0], name)?, f(&a[1], name)?, log)
                    }
                    toml::Value::Table(t) => {
                        if t.contains_key("repeat") || t.contains_key("above_table") {
                            return Err(format!("{name}: repeat/above_table are Noah options"));
                        }
                        let r = t.get("range").and_then(|r| r.as_array()).ok_or(format!("{name}: no range"))?;
                        (f(&r[0], name)?, f(&r[1], name)?, t.get("log").and_then(|v| v.as_bool()).unwrap_or(false))
                    }
                    _ => return Err(format!("{name}: unsupported range spec")),
                };
                let (lo, hi) = if log { (lo.log10(), hi.log10()) } else { (lo, hi) };
                s.params.push(param_for_key(name)?);
                s.columns.push(format!("CFE.{name}"));
                s.lo.push(lo);
                s.hi.push(hi);
                s.log.push(log);
            }
        }
        Ok(s)
    }

    /// Refuse a search dimension the catchment's partitioning scheme doesn't read (refkdt under
    /// Xinanjiang, the Xinanjiang shape parameters under Schaake): it would be a dead dimension.
    pub fn check_scheme(&self, cat_id: &str, scheme: &cfe_core::Partitioning) -> Result<(), String> {
        for (p, col) in self.params.iter().zip(&self.columns) {
            if !p.used_by(scheme) {
                let s = if matches!(scheme, cfe_core::Partitioning::Schaake) { "Schaake" } else { "Xinanjiang" };
                return Err(format!("{cat_id}: [params.CFE] has {col}, which the {s} partitioning in its .ini doesn't use"));
            }
        }
        Ok(())
    }

    pub fn dim(&self) -> usize {
        self.params.len()
    }

    /// `ParamSpace.from_unit`: lo + u * (hi - lo), then 10**v for log dimensions.
    pub fn from_unit(&self, j: usize, u: f64) -> f64 {
        let v = self.lo[j] + u * (self.hi[j] - self.lo[j]);
        if self.log[j] {
            10f64.powf(v)
        } else {
            v
        }
    }

    /// `ParamSpace.to_unit`, clipped to [0, 1].
    pub fn to_unit(&self, j: usize, value: f64) -> f64 {
        let v = if self.log[j] { value.max(1e-300).log10() } else { value };
        ((v - self.lo[j]) / (self.hi[j] - self.lo[j])).clamp(0.0, 1.0)
    }
}
