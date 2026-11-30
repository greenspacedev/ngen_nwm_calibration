//! The C CFE (external/cfe, a349a95) driven through its BMI, as bmi-driver drives it. For
//! differential tests of cfe-core only.
//!
//! The C code has process-global state (a static `Q[]` in `nash_cascade_subsurface`, global loop
//! counters `i`/`j` in bmi_cfe.c), so every call into it holds one global lock.

use std::ffi::{c_char, c_int, c_void, CString};
use std::path::Path;
use std::sync::{Mutex, MutexGuard};

extern "C" {
    fn cref_new(ini: *const c_char) -> *mut c_void;
    fn cref_set(p: *mut c_void, name: *const c_char, v: f64) -> c_int;
    fn cref_update(p: *mut c_void) -> c_int;
    fn cref_get(p: *mut c_void, name: *const c_char, out: *mut f64) -> c_int;
    fn cref_free(p: *mut c_void);
    fn cref_gw_warnings() -> std::ffi::c_long;
    fn cref_other_prints() -> std::ffi::c_long;
}

static LOCK: Mutex<()> = Mutex::new(());

fn lock() -> MutexGuard<'static, ()> {
    LOCK.lock().unwrap_or_else(|e| e.into_inner())
}

/// bmi-driver's QINSUR conversion factor (see cfe_core::QINSUR_TO_MM_PER_H).
pub const QINSUR_TO_MM_PER_H: f64 = 1.0 / (0.001 / 3600.0);

pub struct CModel {
    p: *mut c_void,
}

// Access is serialized by LOCK.
unsafe impl Send for CModel {}

impl CModel {
    /// Initialize from a `.ini` file, then `set_value` each parameter in the given order.
    pub fn new(ini: &Path, params: &[(&str, f64)]) -> Result<CModel, String> {
        let path = CString::new(ini.to_str().ok_or("non-UTF-8 path")?).unwrap();
        let _g = lock();
        let p = unsafe { cref_new(path.as_ptr()) };
        if p.is_null() {
            return Err(format!("C CFE failed to initialize from {}", ini.display()));
        }
        let m = CModel { p };
        for (name, v) in params {
            let n = CString::new(*name).unwrap();
            if unsafe { cref_set(m.p, n.as_ptr(), *v) } != 0 {
                return Err(format!("set_value({name}) failed"));
            }
        }
        Ok(m)
    }

    fn set(&mut self, name: &str, v: f64) {
        let n = CString::new(name).unwrap();
        assert_eq!(unsafe { cref_set(self.p, n.as_ptr(), v) }, 0, "set_value({name})");
    }

    /// One bmi-driver step: set the coupled inputs (with bmi-driver's QINSUR conversion and the
    /// SLOTH zeros), then update.
    pub fn step(&mut self, qinsur: f64, evapotrans: f64) {
        let _g = lock();
        self.step_unlocked(qinsur, evapotrans)
    }

    fn step_unlocked(&mut self, qinsur: f64, evapotrans: f64) {
        self.set("atmosphere_water__liquid_equivalent_precipitation_rate", qinsur * QINSUR_TO_MM_PER_H + 0.0);
        self.set("water_potential_evaporation_flux", evapotrans);
        self.set("ice_fraction_schaake", 0.0);
        self.set("ice_fraction_xinanjiang", 0.0);
        self.set("soil_moisture_profile", 0.0);
        assert_eq!(unsafe { cref_update(self.p) }, 0, "update");
    }

    pub fn get(&self, name: &str) -> f64 {
        let _g = lock();
        self.get_unlocked(name)
    }

    fn get_unlocked(&self, name: &str) -> f64 {
        let n = CString::new(name).unwrap();
        let mut v = 0.0;
        assert_eq!(unsafe { cref_get(self.p, n.as_ptr(), &mut v) }, 0, "get_value({name})");
        v
    }
}

impl Drop for CModel {
    fn drop(&mut self) {
        let _g = lock();
        unsafe { cref_free(self.p) };
    }
}

/// Result of [`CModel::run`].
pub struct CRun {
    /// `out[k][j]`: output `names[j]` after step k.
    pub out: Vec<Vec<f64>>,
    /// C's "WARNING: Groundwater flux larger than storage" prints during the run.
    pub gw_warnings: i64,
    /// Any other C printf calls during the run.
    pub other_prints: i64,
}

impl CModel {
    /// Run all steps under one lock (so the print counts belong to this run) and record `names`
    /// after each step.
    pub fn run(&mut self, qinsur: &[f64], evapotrans: &[f64], names: &[&str]) -> CRun {
        let _g = lock();
        let (w0, o0) = unsafe { (cref_gw_warnings(), cref_other_prints()) };
        let mut out = Vec::with_capacity(qinsur.len());
        for k in 0..qinsur.len() {
            self.step_unlocked(qinsur[k], evapotrans[k]);
            out.push(names.iter().map(|n| self.get_unlocked(n)).collect());
        }
        let (w1, o1) = unsafe { (cref_gw_warnings(), cref_other_prints()) };
        CRun { out, gw_warnings: (w1 - w0) as i64, other_prints: (o1 - o0) as i64 }
    }
}
