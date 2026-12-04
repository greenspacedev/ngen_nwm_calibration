//! Objectives of scripts/calibrate.py, computed while the model runs (no stored series):
//!
//! - flow: sim = Q_OUT [m/h] * area_km2 * 1e6 / 3600 [m3/s] at steps k0..=k1 vs the NWM target;
//!   KGE as `kge_matrix` (population std, r from the population covariance); non-finite -> -inf.
//! - `kge_et`: 1 - sqrt((1 - KGE)^2 + (w * e)^2), e = max(0, |r_et - 1| - tolerance), with
//!   r_et = (sum ACTUAL_ET over steps k0+1..=k1 * 1000 [+ Noah losses]) / NWM ET; non-finite -> -inf.
//! - ET scope "total" adds what Noah removes before CFE sees the water over the same steps:
//!   P - sum(QINSUR) * 3600 * 1000 - (SNEQV[k1] - SNEQV[k0]) [mm]. It depends only on Noah, so it
//!   is computed once per catchment.
//!
//! The simulated mean and variance use Welford's update (no cancellation, whatever the ratio of
//! simulated mean to spread, e.g. a sliver catchment against a whole NWM reach). The covariance
//! uses the observed mean, known up front: cov = sum(sim * d) / n - mean(sim) * mean(d), d = obs -
//! mean(obs), whose error grows only linearly with mean(sim) / std(sim).

use crate::bundle::{Bundle, Catchment};
use crate::flowmetric::{self, FlowMetric};
use cfe_core::{Cfe, Options, Params};

#[derive(Clone, Copy, Debug, PartialEq)]
pub enum EtScope {
    Cfe,
    Total,
}

#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Objective {
    Kge,
    KgeEt { weight: f64, tolerance: f64, scope: EtScope },
}

/// Per-catchment constants of the objective, computed once.
pub struct Prepared {
    /// mean of the observed flow
    mo: f64,
    /// obs - mo at each window step
    d: Vec<f64>,
    /// sum of d (about 0) and the observed population standard deviation
    sum_d: f64,
    /// 1 / (i + 1) for the Welford update at window index i
    inv: Vec<f64>,
    so: f64,
    /// Noah's losses over the ET window [mm] (0 for scope "cfe")
    pub et_noah_mm: f64,
    /// NWM ET over the window's steps (k0, k1] [mm]
    pub et_obs_mm: f64,
    /// observation side of a non-default flow metric (None for the default hourly KGE)
    flow_obs: Option<flowmetric::ObsSegments>,
}

#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct Scores {
    /// the objective (equals flow_kge for "kge")
    pub score: f64,
    pub flow_kge: f64,
    /// simulated / NWM ET over the window (NaN for "kge")
    pub et_ratio: f64,
    pub et_noah_mm: f64,
}

/// calibrate.py `kge_et`
pub fn kge_et(kge: f64, et_ratio: f64, weight: f64, tolerance: f64) -> f64 {
    let e = (et_ratio - 1.0).abs() - tolerance;
    let e = if e.is_nan() { f64::NAN } else { e.max(0.0) };
    let f = 1.0 - ((1.0 - kge).powi(2) + (weight * e).powi(2)).sqrt();
    if f.is_finite() {
        f
    } else {
        f64::NEG_INFINITY
    }
}

/// Round a value as bmi-driver's CSV writer prints it (`{:.9}`) and read it back. Only for
/// replaying runs that were scored from CSV output.
#[inline]
pub fn csv9(v: f64) -> f64 {
    format!("{v:.9}").parse().unwrap()
}

pub struct Scorer {
    pub objective: Objective,
    pub k0: usize,
    pub k1: usize,
    /// the bundle's calibration window
    cal_window: (usize, usize),
    /// emulate the CSV round trip of the Python harness (replay only)
    pub csv_emulation: bool,
    /// the objective's flow term (default: plain hourly KGE, streaming); see flowmetric.rs
    pub flow: FlowMetric,
    /// window-relative starts of the water-year segments (0, then every Oct 1 00:00 inside)
    wy_starts: Vec<usize>,
}

/// Window-relative starts of the water-year segments of steps k0..=k1.
fn wy_starts(bundle: &Bundle, k0: usize, k1: usize) -> Vec<usize> {
    let mut out = vec![0];
    let y0: i32 = bundle.start_time.get(0..4).and_then(|y| y.parse().ok()).unwrap_or(1970);
    for y in y0..y0 + 200 {
        match bundle.step_of(&format!("{y}-10-01")) {
            Ok(k) if k > k0 && k <= k1 => out.push(k - k0),
            Ok(k) if k > k1 => break,
            _ => {}
        }
    }
    out
}

impl Scorer {
    /// Scorer for the bundle's calibration window (the config's score_start..score_end).
    pub fn new(objective: Objective, bundle: &Bundle) -> Scorer {
        let wy = wy_starts(bundle, bundle.k0, bundle.k1);
        Scorer { objective, k0: bundle.k0, k1: bundle.k1, cal_window: (bundle.k0, bundle.k1), csv_emulation: false, flow: FlowMetric::default(), wy_starts: wy }
    }

    /// Scorer for another window of steps k0..=k1 (e.g. the held-out years).
    pub fn with_window(objective: Objective, bundle: &Bundle, k0: usize, k1: usize) -> Result<Scorer, String> {
        if !(k0 < k1 && k1 < bundle.n_steps) {
            return Err(format!("window {k0}..{k1} outside the bundle's {} steps", bundle.n_steps));
        }
        Ok(Scorer { objective, k0, k1, cal_window: (bundle.k0, bundle.k1), csv_emulation: false, flow: FlowMetric::default(), wy_starts: wy_starts(bundle, k0, k1) })
    }

    pub fn prepare(&self, c: &Catchment) -> Result<Prepared, String> {
        let obs = &c.obs[self.k0..=self.k1];
        if obs.iter().any(|v| !v.is_finite()) {
            return Err(format!("{}: NWM target has gaps in the scoring window", c.id));
        }
        let at_cal = (self.k0, self.k1) == self.cal_window;
        // the calibration window uses calibrate.py's own sums (exact); other windows sum the series
        let et_obs_mm = if at_cal { c.et_obs_mm } else { c.et_nwm[self.k0 + 1..=self.k1].iter().sum() };
        let p_win_mm = if at_cal { c.p_win_mm } else { c.precip[self.k0..self.k1].iter().sum() };
        let n = obs.len() as f64;
        let mo = obs.iter().sum::<f64>() / n;
        let d: Vec<f64> = obs.iter().map(|o| o - mo).collect();
        let sum_d: f64 = d.iter().sum();
        let var_o = d.iter().map(|x| x * x).sum::<f64>() / n - (sum_d / n) * (sum_d / n);
        let et_noah_mm = match self.objective {
            Objective::KgeEt { scope: EtScope::Total, .. } => {
                let q = |v: f64| if self.csv_emulation { csv9(v) } else { v };
                let mut s = 0.0;
                for k in self.k0 + 1..=self.k1 {
                    s += q(c.qinsur[k]);
                }
                p_win_mm - s * 3600.0 * 1000.0 - (q(c.sneqv[self.k1]) - q(c.sneqv[self.k0]))
            }
            _ => 0.0,
        };
        let inv = (0..obs.len()).map(|i| 1.0 / (i + 1) as f64).collect();
        let flow_obs = (!self.flow.is_default()).then(|| flowmetric::prepare_segments(&self.flow, obs, &self.wy_starts));
        Ok(Prepared { mo, d, sum_d, so: var_o.max(0.0).sqrt(), inv, et_noah_mm, et_obs_mm, flow_obs })
    }

    /// Simulated flow [m3/s] over the window steps k0..=k1 (diagnostics; no CSV emulation).
    pub fn simulate(&self, c: &Catchment, p: &Params, opt: Options, model: &mut Cfe) -> Vec<f64> {
        model.reset(&c.cfg, p, opt);
        let mut out = Vec::with_capacity(self.k1 - self.k0 + 1);
        for k in 0..=self.k1 {
            let o = model.step(c.qinsur[k], c.evapotrans[k]);
            if k >= self.k0 {
                out.push(o.q_out * c.area_km2 * 1e6 / 3600.0);
            }
        }
        out
    }

    /// Run CFE for one parameter set to the end of the window and score it. `model` is scratch
    /// space reused across calls (reset here, no allocation once its buffers fit).
    pub fn evaluate(&self, c: &Catchment, prep: &Prepared, p: &Params, opt: Options, model: &mut Cfe) -> Scores {
        model.reset(&c.cfg, p, opt);
        let area_factor = c.area_km2;
        let (k0, k1) = (self.k0, self.k1);
        let (mut mean, mut m2, mut sxd, mut et) = (0.0, 0.0, 0.0, 0.0);
        let emu = self.csv_emulation;
        let mut buf: Vec<f64> = if prep.flow_obs.is_some() { Vec::with_capacity(k1 - k0 + 1) } else { Vec::new() };
        for k in 0..k0 {
            model.step(c.qinsur[k], c.evapotrans[k]);
        }
        for k in k0..=k1 {
            let o = model.step(c.qinsur[k], c.evapotrans[k]);
            let (q, aet) = if emu { (csv9(o.q_out), csv9(o.actual_et)) } else { (o.q_out, o.actual_et) };
            // calibrate.py read_sim: Q_OUT * area * 1e6 / 3600.0, left to right
            let sim = q * area_factor * 1e6 / 3600.0;
            let i = k - k0;
            let dx = sim - mean;
            mean += dx * prep.inv[i];
            m2 += dx * (sim - mean);
            sxd += sim * prep.d[i];
            if prep.flow_obs.is_some() {
                buf.push(sim);
            }
            if k > k0 {
                et += aet;
            }
        }
        let n = (k1 - k0 + 1) as f64;
        let ms = mean;
        let ss = (m2 / n).max(0.0).sqrt();
        let cov = sxd / n - ms * (prep.sum_d / n);
        let r = cov / (ss * prep.so);
        let kge = 1.0 - ((r - 1.0).powi(2) + (ss / prep.so - 1.0).powi(2) + (ms / prep.mo - 1.0).powi(2)).sqrt();
        let flow_kge = if kge.is_finite() { kge } else { f64::NEG_INFINITY };
        // the objective's flow term: the plain hourly KGE, or a variant (flowmetric.rs)
        let flow_term = match &prep.flow_obs {
            None => flow_kge,
            Some(o) => flowmetric::score_segments(&self.flow, o, &buf),
        };
        // optional volume band on the flow term (flowmetric.rs; off = untouched)
        let flow_term = if self.flow.vol_weight > 0.0 {
            kge_et(flow_term, ms / prep.mo, self.flow.vol_weight, self.flow.vol_tolerance)
        } else {
            flow_term
        };
        match self.objective {
            Objective::Kge => Scores { score: flow_term, flow_kge, et_ratio: f64::NAN, et_noah_mm: 0.0 },
            Objective::KgeEt { weight, tolerance, scope } => {
                let mut et_sim = et * 1000.0;
                if scope == EtScope::Total {
                    et_sim += prep.et_noah_mm;
                }
                let et_ratio = et_sim / prep.et_obs_mm;
                Scores {
                    score: kge_et(flow_term, et_ratio, weight, tolerance),
                    flow_kge,
                    et_ratio,
                    et_noah_mm: prep.et_noah_mm,
                }
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn kge_et_band_and_nonfinite() {
        // inside the tolerance band the score is the flow KGE
        assert_eq!(kge_et(0.7, 1.05, 1.0, 0.1), 0.7);
        // outside: 1 - sqrt(0.3^2 + 0.1^2)
        assert_eq!(kge_et(0.7, 1.2, 1.0, 0.1), 1.0 - (0.3f64.powi(2) + (0.2f64 - 0.1).powi(2)).sqrt());
        assert_eq!(kge_et(f64::NEG_INFINITY, 1.0, 1.0, 0.0), f64::NEG_INFINITY);
        assert_eq!(kge_et(0.5, f64::NAN, 1.0, 0.0), f64::NEG_INFINITY);
    }

    #[test]
    fn volume_band_matches_formula() {
        // the band reuses kge_et: inside the tolerance the flow term is unchanged
        assert_eq!(kge_et(0.6, 0.95, 1.0, 0.1), 0.6);
        // 25% low with tol 0.1, w 2: 1 - sqrt(0.4^2 + (2 * 0.15)^2) = 0.5
        assert!((kge_et(0.6, 0.75, 2.0, 0.1) - 0.5).abs() < 1e-12);
    }

    #[test]
    fn csv9_rounds_like_bmi_driver() {
        assert_eq!(csv9(1.23456789049e-4), 0.000123457);
        assert_eq!(csv9(0.0), 0.0);
    }
}
