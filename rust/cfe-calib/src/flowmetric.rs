//! Optional flow-metric variants for the objective (kernel only, not in calibrate.py; experiment
//! code for the 2026-11-30 calibration-improvement research). All are off by default; when off,
//! the objective is exactly the streaming hourly KGE of `objective.rs` (bit-identical).
//!
//! `[run]` keys:
//! - `flow_metric` = "kge" (default) | "kge_prime" | "kge_np" | "nmae"
//!   - kge_prime: Kling et al. (2012), variability as the ratio of coefficients of variation.
//!   - kge_np: Pool et al. (2018), non-parametric: Spearman r, variability from the normalized flow
//!     duration curves (alpha = 1 - 0.5 * sum |FDC_sim/(n mean_sim) - FDC_obs/(n mean_obs)|),
//!     beta = mean ratio.
//!   - nmae: 1 - nMAE, nMAE = mean |sim - obs| / mean(obs): plain distance from the target, scaled
//!     by its mean flow so 1 is perfect like KGE (D0.7, 2026-12-04). Within one catchment this is
//!     the same optimum as MAE or Legates-McCabe E1.
//! - `score_step_hours` = 1 (default) | N: score block means of N hours (24 = daily) from the
//!   window start; a trailing partial block is dropped.
//! - `lowflow_transform` = "none" (default) | "sqrt" | "log", `lowflow_weight` w in [0, 1]:
//!   flow score = (1 - w) * M(Q) + w * M(T(Q)), T = sqrt(Q) or ln(Q + eps), eps = mean(obs) / 100
//!   (Pushpalatha et al. 2012), after the block aggregation.
//!
//! - `split_wy` = false (default) | true: Split KGE (Fowler et al. 2018): the flow score is the mean
//!   of the score of each water-year segment of the window (segments split at each Oct 1), so dry
//!   and wet years weigh the same.
//!
//! - `vol_weight` w_v >= 0 (default 0 = off), `vol_tolerance` tol_v (default 0.1): a volume band on
//!   the flow term, built like the ET band: flow' = 1 - sqrt((1 - flow)^2 + (w_v * e_v)^2),
//!   e_v = max(0, |mean(sim) / mean(obs) - 1| - tol_v) over the scoring window. Meant for nMAE,
//!   which runs low on volume (F3.20). Off = bit-identical.
//!
//! - `flash_weight` w_f >= 0 (default 0 = off), `flash_tolerance` tol_f (default 0.2): a flashiness band,
//!   built like the volume band, on the ratio of the std of hourly changes, std(diff sim) / std(diff obs),
//!   over the scoring window (Q0.14, 2026-12-05: nMAE rewards smoothing out storm spikes, F2.15). The band
//!   combines with the volume band as 1 - sqrt((1 - flow)^2 + (w_v e_v)^2 + (w_f e_f)^2). In `cluster` it
//!   applies to the total-flow term only, not to the bucket term, and not with an hour mask.
//!   Off = bit-identical.
//!
//! The objective's other parts (ET band) are unchanged. The reported `flow_kge` stays the plain
//! hourly KGE, so evaluation metrics don't depend on the variant.

#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Metric {
    Kge,
    KgePrime,
    KgeNp,
    Nmae,
}

#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Transform {
    None,
    Sqrt,
    Log,
}

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct FlowMetric {
    pub metric: Metric,
    pub step_hours: usize,
    pub transform: Transform,
    pub weight: f64,
    pub split_wy: bool,
    /// volume band (weight 0 = off)
    pub vol_weight: f64,
    pub vol_tolerance: f64,
    /// flashiness band (weight 0 = off)
    pub flash_weight: f64,
    pub flash_tolerance: f64,
}

impl Default for FlowMetric {
    fn default() -> Self {
        FlowMetric { metric: Metric::Kge, step_hours: 1, transform: Transform::None, weight: 0.0, split_wy: false, vol_weight: 0.0, vol_tolerance: 0.1, flash_weight: 0.0, flash_tolerance: 0.2 }
    }
}

impl FlowMetric {
    /// true when the objective's flow term is the plain hourly KGE (streaming path)
    pub fn is_default(&self) -> bool {
        self.metric == Metric::Kge
            && self.step_hours == 1
            && (self.transform == Transform::None || self.weight == 0.0)
            && !self.split_wy
            && self.flash_weight == 0.0
    }

    pub fn from_run(run: &toml::Value) -> Result<FlowMetric, String> {
        let s = |k: &str| run.get(k).and_then(|v| v.as_str());
        let x = |k: &str| run.get(k).and_then(|v| v.as_float().or(v.as_integer().map(|i| i as f64)));
        let metric = match s("flow_metric").unwrap_or("kge") {
            "kge" => Metric::Kge,
            "kge_prime" => Metric::KgePrime,
            "kge_np" => Metric::KgeNp,
            "nmae" => Metric::Nmae,
            o => return Err(format!("flow_metric must be kge, kge_prime, kge_np or nmae, not {o:?}")),
        };
        let transform = match s("lowflow_transform").unwrap_or("none") {
            "none" => Transform::None,
            "sqrt" => Transform::Sqrt,
            "log" => Transform::Log,
            o => return Err(format!("lowflow_transform must be none, sqrt or log, not {o:?}")),
        };
        let weight = x("lowflow_weight").unwrap_or(0.0);
        if !(0.0..=1.0).contains(&weight) {
            return Err(format!("lowflow_weight {weight} outside [0, 1]"));
        }
        let step_hours = x("score_step_hours").unwrap_or(1.0);
        if step_hours < 1.0 || step_hours.fract() != 0.0 {
            return Err(format!("score_step_hours {step_hours} must be a positive integer"));
        }
        let split_wy = run.get("split_wy").and_then(|v| v.as_bool()).unwrap_or(false);
        let vol_weight = x("vol_weight").unwrap_or(0.0);
        let vol_tolerance = x("vol_tolerance").unwrap_or(0.1);
        if vol_weight < 0.0 || vol_tolerance < 0.0 {
            return Err(format!("vol_weight {vol_weight} and vol_tolerance {vol_tolerance} must be >= 0"));
        }
        let flash_weight = x("flash_weight").unwrap_or(0.0);
        let flash_tolerance = x("flash_tolerance").unwrap_or(0.2);
        if !(flash_weight >= 0.0) || !(flash_tolerance >= 0.0) {
            return Err(format!("flash_weight {flash_weight} and flash_tolerance {flash_tolerance} must be >= 0"));
        }
        if flash_weight > 0.0 && (step_hours != 1.0 || split_wy) {
            return Err("flash_weight needs score_step_hours = 1 and split_wy = false".into());
        }
        Ok(FlowMetric {
            metric,
            step_hours: step_hours as usize,
            transform,
            weight,
            split_wy,
            vol_weight,
            vol_tolerance,
            flash_weight,
            flash_tolerance,
        })
    }
}

/// Means of consecutive blocks of `h` values (complete blocks only).
pub fn aggregate(x: &[f64], h: usize) -> Vec<f64> {
    if h <= 1 {
        return x.to_vec();
    }
    x.chunks_exact(h).map(|c| c.iter().sum::<f64>() / h as f64).collect()
}

pub fn transform(x: &[f64], t: Transform, eps: f64) -> Vec<f64> {
    match t {
        Transform::None => x.to_vec(),
        Transform::Sqrt => x.iter().map(|v| v.max(0.0).sqrt()).collect(),
        Transform::Log => x.iter().map(|v| (v.max(0.0) + eps).ln()).collect(),
    }
}

fn mean(x: &[f64]) -> f64 {
    x.iter().sum::<f64>() / x.len() as f64
}

/// population std and Pearson r of (s, o)
fn std_r(s: &[f64], o: &[f64]) -> (f64, f64, f64, f64) {
    let (ms, mo) = (mean(s), mean(o));
    let (mut vs, mut vo, mut c) = (0.0, 0.0, 0.0);
    for (a, b) in s.iter().zip(o) {
        let (da, db) = (a - ms, b - mo);
        vs += da * da;
        vo += db * db;
        c += da * db;
    }
    let n = s.len() as f64;
    let (ss, so) = ((vs / n).sqrt(), (vo / n).sqrt());
    (ms, mo, ss / so, c / (vs.sqrt() * vo.sqrt()))
}

/// Average ranks (ties share their mean rank), 1-based.
pub fn ranks(x: &[f64]) -> Vec<f64> {
    let mut idx: Vec<usize> = (0..x.len()).collect();
    idx.sort_by(|&a, &b| x[a].total_cmp(&x[b]));
    let mut r = vec![0.0; x.len()];
    let mut i = 0;
    while i < idx.len() {
        let mut j = i;
        while j + 1 < idx.len() && x[idx[j + 1]] == x[idx[i]] {
            j += 1;
        }
        let avg = (i + j) as f64 / 2.0 + 1.0;
        for k in i..=j {
            r[idx[k]] = avg;
        }
        i = j + 1;
    }
    r
}

/// Observation-side constants for kge_np: ranks and the sorted, normalized flow duration curve.
pub struct ObsNp {
    pub ranks: Vec<f64>,
    pub fdc: Vec<f64>,
}

pub fn obs_np(o: &[f64]) -> ObsNp {
    let n = o.len() as f64;
    let m = mean(o);
    let mut fdc: Vec<f64> = o.iter().map(|v| v / (n * m)).collect();
    fdc.sort_by(|a, b| a.total_cmp(b));
    ObsNp { ranks: ranks(o), fdc }
}

/// mean |s - o| / mean(o)
pub fn nmae(s: &[f64], o: &[f64]) -> f64 {
    s.iter().zip(o).map(|(a, b)| (a - b).abs()).sum::<f64>() / o.iter().sum::<f64>()
}

/// sqrt(mean (s - o)^2) / mean(o)
pub fn nrmse(s: &[f64], o: &[f64]) -> f64 {
    (s.iter().zip(o).map(|(a, b)| (a - b) * (a - b)).sum::<f64>() / o.len() as f64).sqrt() / mean(o)
}

/// median of `x` (mean of the two middle values when the length is even, as numpy does)
fn median(x: &[f64]) -> f64 {
    let mut v = x.to_vec();
    v.sort_by(|a, b| a.total_cmp(b));
    let n = v.len();
    if n == 0 {
        return f64::NAN;
    }
    if n % 2 == 1 {
        v[n / 2]
    } else {
        0.5 * (v[n / 2 - 1] + v[n / 2])
    }
}

/// Floor on median(obs) for the median-normalized errors, as a fraction of mean(obs) (Q0.9).
/// Below it (or with median(obs) <= 0) `nmae_med` / `nrmse_med` are NaN rather than a huge number.
/// Why relative, and why 1%: catchment flows span orders of magnitude in m3/s, so an absolute floor
/// would cut small catchments and spare big ones; 1% of mean is the same scale as the log-NSE offset
/// in `scorecard`; and it caps the median-normalized error at 100x the mean-normalized one. A median
/// below 1% of the mean means the target is near zero most hours (intermittent or arid), where "typical
/// flow" is not a usable scale: such catchments should read as "not defined", not as the worst.
pub const MEDIAN_FLOOR_FRAC: f64 = 0.01;

/// mean |s - o| / median(o); NaN when median(o) < MEDIAN_FLOOR_FRAC * mean(o)
pub fn nmae_med(s: &[f64], o: &[f64]) -> f64 {
    match median_scale(o) {
        Some(m) => s.iter().zip(o).map(|(a, b)| (a - b).abs()).sum::<f64>() / o.len() as f64 / m,
        None => f64::NAN,
    }
}

/// sqrt(mean (s - o)^2) / median(o); NaN when median(o) < MEDIAN_FLOOR_FRAC * mean(o)
pub fn nrmse_med(s: &[f64], o: &[f64]) -> f64 {
    match median_scale(o) {
        Some(m) => (s.iter().zip(o).map(|(a, b)| (a - b) * (a - b)).sum::<f64>() / o.len() as f64).sqrt() / m,
        None => f64::NAN,
    }
}

/// median(o) if it is a usable denominator (finite, > 0 and >= MEDIAN_FLOOR_FRAC * mean(o))
fn median_scale(o: &[f64]) -> Option<f64> {
    let (md, mo) = (median(o), mean(o));
    (md.is_finite() && md > 0.0 && md >= MEDIAN_FLOOR_FRAC * mo).then_some(md)
}

fn finite_or_neg_inf(v: f64) -> f64 {
    if v.is_finite() {
        v
    } else {
        f64::NEG_INFINITY
    }
}

/// One metric of (sim, obs); `np` holds the observation constants for kge_np.
pub fn metric(m: Metric, s: &[f64], o: &[f64], np: Option<&ObsNp>) -> f64 {
    let v = match m {
        Metric::Kge => {
            let (ms, mo, a, r) = std_r(s, o);
            1.0 - ((r - 1.0).powi(2) + (a - 1.0).powi(2) + (ms / mo - 1.0).powi(2)).sqrt()
        }
        Metric::KgePrime => {
            let (ms, mo, a, r) = std_r(s, o);
            let b = ms / mo;
            let g = a / b; // (ss/ms)/(so/mo)
            1.0 - ((r - 1.0).powi(2) + (g - 1.0).powi(2) + (b - 1.0).powi(2)).sqrt()
        }
        Metric::KgeNp => {
            let np = np.expect("kge_np needs observation constants");
            let n = s.len() as f64;
            let ms = mean(s);
            let mo = mean(o);
            let mut fdc: Vec<f64> = s.iter().map(|v| v / (n * ms)).collect();
            fdc.sort_by(|a, b| a.total_cmp(b));
            let alpha = 1.0 - 0.5 * fdc.iter().zip(&np.fdc).map(|(a, b)| (a - b).abs()).sum::<f64>();
            let (_, _, _, r) = std_r(&ranks(s), &np.ranks);
            1.0 - ((r - 1.0).powi(2) + (alpha - 1.0).powi(2) + (ms / mo - 1.0).powi(2)).sqrt()
        }
        Metric::Nmae => 1.0 - nmae(s, o),
    };
    finite_or_neg_inf(v)
}

/// Observation side of a FlowMetric for one catchment's window, computed once.
pub struct ObsSide {
    agg: Vec<f64>,
    tr: Vec<f64>,
    eps: f64,
    np: Option<ObsNp>,
    np_tr: Option<ObsNp>,
}

pub fn prepare(f: &FlowMetric, obs: &[f64]) -> ObsSide {
    let agg = aggregate(obs, f.step_hours);
    let eps = mean(&agg) / 100.0;
    let tr = if f.weight > 0.0 { transform(&agg, f.transform, eps) } else { vec![] };
    let np = (f.metric == Metric::KgeNp).then(|| obs_np(&agg));
    let np_tr = (f.metric == Metric::KgeNp && f.weight > 0.0).then(|| obs_np(&tr));
    ObsSide { agg, tr, eps, np, np_tr }
}

/// Observation side, per water-year segment when split_wy (segment starts are window-relative).
pub struct ObsSegments {
    starts: Vec<usize>,
    sides: Vec<ObsSide>,
}

pub fn prepare_segments(f: &FlowMetric, obs: &[f64], starts: &[usize]) -> ObsSegments {
    let starts: Vec<usize> = if f.split_wy { starts.to_vec() } else { vec![0] };
    let sides = (0..starts.len())
        .map(|i| {
            let b = if i + 1 < starts.len() { starts[i + 1] } else { obs.len() };
            prepare(f, &obs[starts[i]..b])
        })
        .collect();
    ObsSegments { starts, sides }
}

/// The flow term for a simulated window series: one segment, or the mean over water-year segments.
pub fn score_segments(f: &FlowMetric, o: &ObsSegments, sim: &[f64]) -> f64 {
    let n = o.starts.len();
    let mut s = 0.0;
    for i in 0..n {
        let b = if i + 1 < n { o.starts[i + 1] } else { sim.len() };
        s += score(f, &o.sides[i], &sim[o.starts[i]..b]);
    }
    finite_or_neg_inf(s / n as f64)
}

/// std(diff sim) / std(diff obs) over consecutive values: the flashiness ratio of the flashiness band.
pub fn flash_ratio(s: &[f64], o: &[f64]) -> f64 {
    let ds: Vec<f64> = s.windows(2).map(|w| w[1] - w[0]).collect();
    let dobs: Vec<f64> = o.windows(2).map(|w| w[1] - w[0]).collect();
    let sd = |x: &[f64]| {
        let m = mean(x);
        (x.iter().map(|v| (v - m) * (v - m)).sum::<f64>() / x.len() as f64).sqrt()
    };
    sd(&ds) / sd(&dobs)
}

/// The flashiness band on a flow term (off when flash_weight is 0).
pub fn with_flash(f: &FlowMetric, v: f64, s: &[f64], o: &[f64]) -> f64 {
    if f.flash_weight > 0.0 {
        crate::objective::kge_et(v, flash_ratio(s, o), f.flash_weight, f.flash_tolerance)
    } else {
        v
    }
}

/// The flow term of the objective for a simulated window series (one segment).
pub fn score(f: &FlowMetric, o: &ObsSide, sim: &[f64]) -> f64 {
    let s = aggregate(sim, f.step_hours);
    let main = metric(f.metric, &s, &o.agg, o.np.as_ref());
    let v = if f.weight > 0.0 && f.transform != Transform::None {
        let st = transform(&s, f.transform, o.eps);
        let low = metric(f.metric, &st, &o.tr, o.np_tr.as_ref());
        (1.0 - f.weight) * main + f.weight * low
    } else {
        main
    };
    with_flash(f, v, &s, &o.agg)
}

#[cfg(test)]
mod tests {
    #[test]
    fn flash_band() {
        use super::*;
        let o: Vec<f64> = (0..100).map(|i| if i % 10 == 0 { 5.0 } else { 1.0 }).collect();
        let half: Vec<f64> = o.iter().map(|v| 1.0 + (v - 1.0) * 0.5).collect();
        assert!((flash_ratio(&o, &o) - 1.0).abs() < 1e-12);
        assert!((flash_ratio(&half, &o) - 0.5).abs() < 1e-12);
        let f = FlowMetric { flash_weight: 1.0, flash_tolerance: 0.2, ..Default::default() };
        // e = |0.5 - 1| - 0.2 = 0.3 -> 1 - sqrt(0.1^2 + 0.3^2)
        assert!((with_flash(&f, 0.9, &half, &o) - (1.0 - (0.01f64 + 0.09).sqrt())).abs() < 1e-12);
        assert_eq!(with_flash(&FlowMetric::default(), 0.9, &half, &o), 0.9);
    }

    use super::*;

    #[test]
    fn perfect_is_one() {
        let o: Vec<f64> = (0..240).map(|i| 1.0 + ((i as f64) * 0.3).sin().abs()).collect();
        for m in [Metric::Kge, Metric::KgePrime, Metric::KgeNp, Metric::Nmae] {
            let np = obs_np(&o);
            assert!((metric(m, &o, &o, Some(&np)) - 1.0).abs() < 1e-12, "{m:?}");
        }
    }

    #[test]
    fn kge_prime_vs_kge_on_scaled_series() {
        // sim = 2 obs: r = 1, alpha = 2, beta = 2, gamma = 1
        let o: Vec<f64> = (0..100).map(|i| 1.0 + (i % 7) as f64).collect();
        let s: Vec<f64> = o.iter().map(|v| 2.0 * v).collect();
        let k = metric(Metric::Kge, &s, &o, None);
        let kp = metric(Metric::KgePrime, &s, &o, None);
        assert!((k - (1.0 - 2f64.sqrt())).abs() < 1e-12);
        assert!((kp - 0.0).abs() < 1e-12);
    }

    #[test]
    fn nmae_by_hand() {
        // obs mean 2, |errors| 1, 0, 1, 2 -> MAE 1 -> nMAE 0.5, score 0.5; nRMSE sqrt(6/4)/2
        let o = [1.0, 2.0, 3.0, 2.0];
        let s = [2.0, 2.0, 2.0, 4.0];
        assert!((nmae(&s, &o) - 0.5).abs() < 1e-15);
        assert!((metric(Metric::Nmae, &s, &o, None) - 0.5).abs() < 1e-15);
        assert!((nrmse(&s, &o) - (1.5f64).sqrt() / 2.0).abs() < 1e-15);
        // a zero-flow target is -inf, not NaN
        assert_eq!(metric(Metric::Nmae, &s, &[0.0; 4], None), f64::NEG_INFINITY);
        // median-normalized: median(o) = (2 + 2) / 2 = 2 = mean here, so same values
        assert!((nmae_med(&s, &o) - 0.5).abs() < 1e-15);
        assert!((nrmse_med(&s, &o) - (1.5f64).sqrt() / 2.0).abs() < 1e-15);
    }

    #[test]
    fn median_norm_by_hand() {
        // right-skewed obs: 1, 1, 2, 4, 12 -> median 2, mean 4
        let o = [1.0, 1.0, 2.0, 4.0, 12.0];
        let s = [2.0, 1.0, 2.0, 2.0, 9.0]; // |errors| 1, 0, 0, 2, 3 -> MAE 6/5; squares 1+0+0+4+9 = 14
        assert!((median(&o) - 2.0).abs() < 1e-15);
        assert!((nmae_med(&s, &o) - 1.2 / 2.0).abs() < 1e-15);
        assert!((nmae(&s, &o) - 1.2 / 4.0).abs() < 1e-15); // median < mean -> median-normalized is larger
        assert!((nrmse_med(&s, &o) - (14.0f64 / 5.0).sqrt() / 2.0).abs() < 1e-15);
        // even length: median is the mean of the two middle values (numpy convention)
        assert!((median(&[4.0, 1.0, 3.0, 2.0]) - 2.5).abs() < 1e-15);
        // zero median (intermittent: dry most hours) -> NaN, not inf
        let o0 = [0.0, 0.0, 0.0, 5.0, 10.0];
        assert!(nmae_med(&s, &o0).is_nan() && nrmse_med(&s, &o0).is_nan());
        assert!(nmae(&s, &o0).is_finite());
        // tiny median: 0.02 vs mean ~2.012 -> under the 1% floor (0.0201) -> NaN
        let ot = [0.01, 0.01, 0.02, 0.02, 10.0];
        assert!(median(&ot) < MEDIAN_FLOOR_FRAC * mean(&ot));
        assert!(nmae_med(&s, &ot).is_nan() && nrmse_med(&s, &ot).is_nan());
        // just above the floor: median 0.05, mean 2.03 -> 0.05 >= 0.0203 -> defined
        let oa = [0.04, 0.05, 0.05, 0.01, 10.0];
        assert!((nmae_med(&s, &oa) - s.iter().zip(&oa).map(|(a, b)| (a - b).abs()).sum::<f64>() / 5.0 / 0.05).abs() < 1e-12);
        // all-zero target -> NaN
        assert!(nmae_med(&s, &[0.0; 5]).is_nan());
    }

    #[test]
    fn ranks_with_ties() {
        assert_eq!(ranks(&[0.0, 0.0, 1.0, 0.5]), vec![1.5, 1.5, 4.0, 3.0]);
    }

    #[test]
    fn aggregate_daily() {
        let x: Vec<f64> = (0..50).map(|i| i as f64).collect();
        assert_eq!(aggregate(&x, 24), vec![11.5, 35.5]);
    }

    #[test]
    fn default_detection() {
        assert!(FlowMetric::default().is_default());
        let f = FlowMetric { transform: Transform::Log, weight: 0.0, ..Default::default() };
        assert!(f.is_default());
        let f = FlowMetric { step_hours: 24, ..Default::default() };
        assert!(!f.is_default());
        let f = FlowMetric { split_wy: true, ..Default::default() };
        assert!(!f.is_default());
        // the volume band works on the streaming mean, so it keeps the streaming path
        let f = FlowMetric { vol_weight: 1.0, ..Default::default() };
        assert!(f.is_default());
    }

    #[test]
    fn split_segments_average() {
        // two segments: perfect in the first, a constant offset in the second
        let o: Vec<f64> = (0..200).map(|i| 1.0 + ((i as f64) * 0.2).sin().abs()).collect();
        let mut s = o.clone();
        for v in s[100..].iter_mut() {
            *v *= 1.5;
        }
        let f = FlowMetric { split_wy: true, ..Default::default() };
        let seg = prepare_segments(&f, &o, &[0, 100]);
        let k2 = metric(Metric::Kge, &s[100..], &o[100..], None);
        assert!((score_segments(&f, &seg, &s) - (1.0 + k2) / 2.0).abs() < 1e-12);
    }

    #[test]
    fn kge_matches_streaming_formula() {
        // the buffered KGE equals the textbook one
        let o: Vec<f64> = (0..300).map(|i| 0.1 + ((i as f64) * 0.11).cos().powi(2)).collect();
        let s: Vec<f64> = o.iter().enumerate().map(|(i, v)| 0.8 * v + 0.05 * ((i % 5) as f64)).collect();
        let (ms, mo, a, r) = std_r(&s, &o);
        let k = 1.0 - ((r - 1.0).powi(2) + (a - 1.0).powi(2) + (ms / mo - 1.0).powi(2)).sqrt();
        assert_eq!(metric(Metric::Kge, &s, &o, None), k);
    }
}

/// Scorecard diagnostics (docs/methodology.md §5), hourly, over one window: KGE parts, NSE, log NSE,
/// high-flow NSE and volume errors by regime. `high` = time steps where obs is in its top 10%
/// (NSE against that subset's own mean), `low` = bottom 30%. log NSE uses ln(Q + 1% of mean obs).
/// nmae / nrmse: MAE and RMSE over mean obs (nMAE is the headline metric, D0.7; nRMSE is kept as a
/// flashiness / peak-error flag, F0.9). nmae_med / nrmse_med: the same over median obs, diagnostic
/// only (Q0.9), NaN when median obs is under MEDIAN_FLOOR_FRAC of mean obs.
pub const SCORECARD_N: usize = 12;
pub const SCORECARD_COLS: [&str; SCORECARD_N] = [
    "kge_r", "kge_alpha", "kge_beta", "nse", "log_nse", "nse_high", "bias_high", "bias_low", "nmae", "nrmse", "nmae_med",
    "nrmse_med",
];

fn nse_of(s: &[f64], o: &[f64]) -> f64 {
    let mo = mean(o);
    let num: f64 = s.iter().zip(o).map(|(a, b)| (a - b) * (a - b)).sum();
    let den: f64 = o.iter().map(|b| (b - mo) * (b - mo)).sum();
    1.0 - num / den
}

fn quantile(o: &[f64], q: f64) -> f64 {
    let mut v = o.to_vec();
    v.sort_by(|a, b| a.total_cmp(b));
    v[((v.len() - 1) as f64 * q).floor() as usize]
}

pub fn scorecard(sim: &[f64], obs: &[f64]) -> [f64; SCORECARD_N] {
    let n = sim.len().min(obs.len());
    let (s, o) = (&sim[..n], &obs[..n]);
    if n < 2 {
        return [f64::NAN; SCORECARD_N];
    }
    let (ms, mo) = (mean(s), mean(o));
    let sd = |x: &[f64], m: f64| (x.iter().map(|v| (v - m) * (v - m)).sum::<f64>() / x.len() as f64).sqrt();
    let (ss, so) = (sd(s, ms), sd(o, mo));
    let cov = s.iter().zip(o).map(|(a, b)| (a - ms) * (b - mo)).sum::<f64>() / n as f64;
    let r = cov / (ss * so);
    let eps = 0.01 * mo;
    let ls: Vec<f64> = s.iter().map(|v| (v.max(0.0) + eps).ln()).collect();
    let lo: Vec<f64> = o.iter().map(|v| (v.max(0.0) + eps).ln()).collect();
    let subset = |keep: &dyn Fn(f64) -> bool| -> (Vec<f64>, Vec<f64>) {
        s.iter().zip(o).filter(|(_, b)| keep(**b)).map(|(a, b)| (*a, *b)).unzip()
    };
    let (hi_t, lo_t) = (quantile(o, 0.9), quantile(o, 0.3));
    let (hs, ho) = subset(&|b| b >= hi_t);
    let (ws, wo) = subset(&|b| b <= lo_t);
    let bias = |a: &[f64], b: &[f64]| a.iter().zip(b).map(|(x, y)| x - y).sum::<f64>() / b.iter().sum::<f64>();
    [
        r,
        ss / so,
        ms / mo,
        nse_of(s, o),
        nse_of(&ls, &lo),
        nse_of(&hs, &ho),
        bias(&hs, &ho),
        bias(&ws, &wo),
        nmae(s, o),
        nrmse(s, o),
        nmae_med(s, o),
        nrmse_med(s, o),
    ]
}

#[cfg(test)]
mod scorecard_tests {
    use super::*;

    #[test]
    fn perfect_and_scaled() {
        let o: Vec<f64> = (0..200).map(|i| 1.0 + ((i as f64) * 0.3).sin().abs() * 5.0).collect();
        let p = scorecard(&o, &o);
        for (j, want) in [1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0].iter().enumerate() {
            assert!((p[j] - want).abs() < 1e-12, "{} = {}", SCORECARD_COLS[j], p[j]);
        }
        let s: Vec<f64> = o.iter().map(|v| v * 1.2).collect();
        let q = scorecard(&s, &o);
        assert!((q[0] - 1.0).abs() < 1e-12); // r
        assert!((q[1] - 1.2).abs() < 1e-12); // alpha
        assert!((q[2] - 1.2).abs() < 1e-12); // beta
        assert!((q[6] - 0.2).abs() < 1e-12 && (q[7] - 0.2).abs() < 1e-12); // +20% in both regimes
        assert!(q[3] < 1.0);
        // +20% everywhere: nMAE 0.2; nRMSE 0.2 * rms(o) / mean(o)
        let rms = (o.iter().map(|v| v * v).sum::<f64>() / o.len() as f64).sqrt();
        assert!((q[8] - 0.2).abs() < 1e-12);
        assert!((q[9] - 0.2 * rms / mean(&o)).abs() < 1e-12);
        // median-normalized: the same errors over median(o) instead of mean(o)
        let md = median(&o);
        assert!((q[10] - 0.2 * mean(&o) / md).abs() < 1e-12);
        assert!((q[11] - 0.2 * rms / md).abs() < 1e-12);
    }
}
