//! Alternatives to DDS for one catchment, all in the unit cube and all maximizing:
//!
//! - `nsga2`: NSGA-II (Deb et al. 2002) on the scalar objective (one objective). Real-coded:
//!   simulated binary crossover (SBX) and polynomial mutation, binary tournament on (rank,
//!   crowding). Generation 0 is the starting point plus a Latin hypercube.
//! - `nsga2_mo`: the same on two objectives, flow KGE and -|ET ratio - 1|.
//! - `padds`: Pareto-archived DDS (Asadzadeh & Tolson 2013) on the same two objectives: DDS
//!   perturbations from a current point; a candidate that is not dominated by the archive joins it
//!   and becomes current, otherwise the next current point is drawn from the archive with
//!   probability proportional to crowding distance (the paper's simplest selection rule; it
//!   prefers convex-hull contribution).
//! - `sa`: simulated annealing (Kirkpatrick et al. 1983) on the scalar objective; see [`sa`].
//! - `dds_r`: DDS restarted from the incumbent (X3.18); see [`dds_restarts`].
//!
//! Every optimizer spends exactly the same budget as DDS (`iterations + 1` evaluations including
//! the starting point), and the caller keeps the best scalar objective over all evaluations, so the
//! final pick uses the same rule whatever the search.

use crate::dds::{self, Rng};

#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Optimizer {
    Dds,
    Nsga2 { pop: usize, multi: bool },
    Padds,
    Sa(SaSettings),
    DdsR { restarts: usize },
}

/// Simulated-annealing settings (`[run]` keys `sa_init`, `sa_t_ratio`, `sa_step`).
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct SaSettings {
    /// evaluations of the initial sample (the start point + uniform random points); T0 comes from
    /// their spread, and the walk starts from the best of them
    pub n_init: usize,
    /// final / initial temperature of the geometric schedule
    pub t_ratio: f64,
    /// step scale at T0 (unit cube); shrinks as (T / T0)^(1/4)
    pub step: f64,
}

impl Default for SaSettings {
    fn default() -> Self {
        SaSettings { n_init: 50, t_ratio: 1e-4, step: 0.3 }
    }
}

/// What one annealing run did (diagnostics).
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct SaStats {
    /// initial temperature, in objective units
    pub t0: f64,
    pub moves: usize,
    /// moves accepted that made the objective worse (Metropolis), and ones that didn't
    pub accepted_worse: usize,
    pub accepted_better: usize,
}

impl Optimizer {
    pub fn multi_objective(&self) -> bool {
        matches!(self, Optimizer::Nsga2 { multi: true, .. } | Optimizer::Padds)
    }
}

/// Settings of the variation operators (Deb's usual values).
pub const ETA_C: f64 = 15.0;
pub const ETA_M: f64 = 20.0;
pub const P_CROSS: f64 = 0.9;

/// Points that end a search: unit-cube point and objective vector.
pub type Front = Vec<(Vec<f64>, Vec<f64>)>;

/// a dominates b (maximizing): no worse anywhere, better somewhere.
pub fn dominates(a: &[f64], b: &[f64]) -> bool {
    let mut better = false;
    for (x, y) in a.iter().zip(b) {
        if x < y {
            return false;
        }
        if x > y {
            better = true;
        }
    }
    better
}

/// Fast non-dominated sort: front index of each point (0 = non-dominated).
pub fn fronts(f: &[Vec<f64>]) -> Vec<Vec<usize>> {
    let n = f.len();
    let mut dominated_by = vec![0usize; n];
    let mut dominates_list: Vec<Vec<usize>> = vec![vec![]; n];
    for i in 0..n {
        for j in i + 1..n {
            if dominates(&f[i], &f[j]) {
                dominates_list[i].push(j);
                dominated_by[j] += 1;
            } else if dominates(&f[j], &f[i]) {
                dominates_list[j].push(i);
                dominated_by[i] += 1;
            }
        }
    }
    let mut out = vec![];
    let mut cur: Vec<usize> = (0..n).filter(|&i| dominated_by[i] == 0).collect();
    while !cur.is_empty() {
        let mut next = vec![];
        for &i in &cur {
            for &j in &dominates_list[i] {
                dominated_by[j] -= 1;
                if dominated_by[j] == 0 {
                    next.push(j);
                }
            }
        }
        out.push(cur);
        cur = next;
    }
    out
}

/// Crowding distance of the points `idx` (one front); boundary points get infinity.
pub fn crowding(f: &[Vec<f64>], idx: &[usize]) -> Vec<f64> {
    let n = idx.len();
    let mut d = vec![0.0; n];
    if n <= 2 {
        return vec![f64::INFINITY; n];
    }
    for m in 0..f[idx[0]].len() {
        let mut order: Vec<usize> = (0..n).collect();
        order.sort_by(|&a, &b| f[idx[a]][m].total_cmp(&f[idx[b]][m]));
        let (lo, hi) = (f[idx[order[0]]][m], f[idx[order[n - 1]]][m]);
        d[order[0]] = f64::INFINITY;
        d[order[n - 1]] = f64::INFINITY;
        let span = hi - lo;
        if !(span > 0.0) || !span.is_finite() {
            continue;
        }
        for k in 1..n - 1 {
            d[order[k]] += (f[idx[order[k + 1]]][m] - f[idx[order[k - 1]]][m]) / span;
        }
    }
    d
}

/// SBX on one variable in [0, 1] (Deb & Agrawal's bounded form, as in the NSGA-II C code).
fn sbx(x1: f64, x2: f64, rng: &mut Rng) -> (f64, f64) {
    if (x1 - x2).abs() < 1e-14 {
        return (x1, x2);
    }
    let (y1, y2) = if x1 < x2 { (x1, x2) } else { (x2, x1) };
    let u = rng.uniform();
    let child = |beta: f64| {
        let alpha = 2.0 - beta.powf(-(ETA_C + 1.0));
        if u <= 1.0 / alpha {
            (u * alpha).powf(1.0 / (ETA_C + 1.0))
        } else {
            (1.0 / (2.0 - u * alpha)).powf(1.0 / (ETA_C + 1.0))
        }
    };
    let bq1 = child(1.0 + 2.0 * y1 / (y2 - y1));
    let c1 = 0.5 * ((y1 + y2) - bq1 * (y2 - y1));
    let bq2 = child(1.0 + 2.0 * (1.0 - y2) / (y2 - y1));
    let c2 = 0.5 * ((y1 + y2) + bq2 * (y2 - y1));
    let (c1, c2) = (c1.clamp(0.0, 1.0), c2.clamp(0.0, 1.0));
    if rng.uniform() < 0.5 {
        (c2, c1)
    } else {
        (c1, c2)
    }
}

/// Polynomial mutation of one variable in [0, 1] (bounded form).
fn poly_mut(y: f64, rng: &mut Rng) -> f64 {
    let (d1, d2) = (y, 1.0 - y);
    let u = rng.uniform();
    let mp = 1.0 / (ETA_M + 1.0);
    let dq = if u < 0.5 {
        let v = 2.0 * u + (1.0 - 2.0 * u) * (1.0 - d1).powf(ETA_M + 1.0);
        v.powf(mp) - 1.0
    } else {
        let v = 2.0 * (1.0 - u) + 2.0 * (u - 0.5) * (1.0 - d2).powf(ETA_M + 1.0);
        1.0 - v.powf(mp)
    };
    (y + dq).clamp(0.0, 1.0)
}

/// NSGA-II for `budget` evaluations (the first is `start`). `eval` returns the objective vector
/// (maximized; non-finite values must already be mapped to a large negative number). Returns the
/// first front of the final population.
pub fn nsga2(start: &[f64], budget: usize, pop: usize, rng: &mut Rng, mut eval: impl FnMut(&[f64]) -> Vec<f64>) -> Front {
    let dim = start.len();
    let pop = pop.max(4) & !1; // even, at least 4
    let n0 = pop.min(budget);
    // generation 0: the start point and a Latin hypercube of n0 - 1 points
    let mut xs: Vec<Vec<f64>> = vec![start.to_vec()];
    if n0 > 1 {
        let m = n0 - 1;
        let mut cols: Vec<Vec<f64>> = Vec::with_capacity(dim);
        for _ in 0..dim {
            let mut strata: Vec<usize> = (0..m).collect();
            for i in (1..m).rev() {
                strata.swap(i, rng.below(i + 1));
            }
            cols.push(strata.iter().map(|&s| (s as f64 + rng.uniform()) / m as f64).collect());
        }
        for k in 0..m {
            xs.push((0..dim).map(|j| cols[j][k]).collect());
        }
    }
    let mut fs: Vec<Vec<f64>> = xs.iter().map(|x| eval(x)).collect();
    let mut used = n0;
    let pm = 1.0 / dim as f64;

    let rank_crowd = |fs: &[Vec<f64>]| -> (Vec<usize>, Vec<f64>) {
        let mut rank = vec![0; fs.len()];
        let mut cd = vec![0.0; fs.len()];
        for (r, fr) in fronts(fs).iter().enumerate() {
            let d = crowding(fs, fr);
            for (k, &i) in fr.iter().enumerate() {
                rank[i] = r;
                cd[i] = d[k];
            }
        }
        (rank, cd)
    };
    let (mut rank, mut cd) = rank_crowd(&fs);

    while used < budget {
        let n_off = pop.min(budget - used);
        let tour = |rng: &mut Rng, rank: &[usize], cd: &[f64]| {
            let (a, b) = (rng.below(xs.len()), rng.below(xs.len()));
            if rank[a] < rank[b] || (rank[a] == rank[b] && cd[a] > cd[b]) {
                a
            } else if rank[b] < rank[a] || cd[b] > cd[a] {
                b
            } else if rng.uniform() < 0.5 {
                a
            } else {
                b
            }
        };
        let mut off: Vec<Vec<f64>> = Vec::with_capacity(n_off + 1);
        while off.len() < n_off {
            let (pa, pb) = (tour(rng, &rank, &cd), tour(rng, &rank, &cd));
            let (mut c1, mut c2) = (xs[pa].clone(), xs[pb].clone());
            if rng.uniform() < P_CROSS {
                for j in 0..dim {
                    if rng.uniform() < 0.5 {
                        let (a, b) = sbx(c1[j], c2[j], rng);
                        c1[j] = a;
                        c2[j] = b;
                    }
                }
            }
            for c in [&mut c1, &mut c2] {
                for j in 0..dim {
                    if rng.uniform() < pm {
                        c[j] = poly_mut(c[j], rng);
                    }
                }
            }
            off.push(c1);
            off.push(c2);
        }
        off.truncate(n_off);
        for x in off {
            fs.push(eval(&x));
            xs.push(x);
        }
        used += n_off;
        // environmental selection: best `pop` of parents + offspring by (rank, crowding)
        let (r_all, cd_all) = rank_crowd(&fs);
        let mut order: Vec<usize> = (0..xs.len()).collect();
        order.sort_by(|&a, &b| r_all[a].cmp(&r_all[b]).then(cd_all[b].total_cmp(&cd_all[a])));
        order.truncate(pop);
        xs = order.iter().map(|&i| xs[i].clone()).collect();
        fs = order.iter().map(|&i| fs[i].clone()).collect();
        (rank, cd) = rank_crowd(&fs);
    }
    let first = &fronts(&fs)[0];
    first.iter().map(|&i| (xs[i].clone(), fs[i].clone())).collect()
}

/// Pareto-archived DDS for `budget` evaluations (the first is `start`). Returns the archive.
pub fn padds(start: &[f64], budget: usize, r: f64, rng: &mut Rng, mut eval: impl FnMut(&[f64]) -> Vec<f64>) -> Front {
    let n_iter = budget - 1;
    let f0 = eval(start);
    let mut archive: Front = vec![(start.to_vec(), f0.clone())];
    let (mut cur_u, mut cur_f) = (start.to_vec(), f0);
    let mut cand = vec![0.0; start.len()];
    for it in 1..=n_iter {
        dds::candidate(&cur_u, it, n_iter, r, rng, &mut cand);
        let f = eval(&cand);
        let dominated = archive.iter().any(|(_, a)| dominates(a, &f) || *a == f);
        if !dominated {
            archive.retain(|(_, a)| !dominates(&f, a));
            archive.push((cand.clone(), f.clone()));
            cur_u.copy_from_slice(&cand);
            cur_f = f;
        } else if dominates(&f, &cur_f) {
            // can't happen when the current point is in the archive; kept for clarity
            cur_u.copy_from_slice(&cand);
            cur_f = f;
        } else {
            // next current point: roulette on crowding distance (boundary points weighted as
            // twice the largest finite distance, or all equal when none is finite)
            let fsv: Vec<Vec<f64>> = archive.iter().map(|(_, f)| f.clone()).collect();
            let idx: Vec<usize> = (0..archive.len()).collect();
            let d = crowding(&fsv, &idx);
            let fin_max = d.iter().copied().filter(|x| x.is_finite()).fold(0.0, f64::max);
            let w: Vec<f64> = d.iter().map(|&x| if x.is_finite() { x } else if fin_max > 0.0 { 2.0 * fin_max } else { 1.0 }).collect();
            let tot: f64 = w.iter().sum();
            let mut t = rng.uniform() * tot;
            let mut k = w.len() - 1;
            for (i, wi) in w.iter().enumerate() {
                if t < *wi {
                    k = i;
                    break;
                }
                t -= wi;
            }
            cur_u.copy_from_slice(&archive[k].0);
            cur_f = archive[k].1.clone();
        }
    }
    archive
}

/// Robust spread of the finite values (> -1e299): IQR / 1.349 (the standard deviation for normal
/// data), the plain standard deviation when the IQR is 0. None when fewer than two are finite or
/// the spread is 0.
pub fn robust_spread(v: &[f64]) -> Option<f64> {
    let mut x: Vec<f64> = v.iter().copied().filter(|f| f.is_finite() && *f > -1e299).collect();
    if x.len() < 2 {
        return None;
    }
    x.sort_by(|a, b| a.total_cmp(b));
    let q = |p: f64| {
        let h = p * (x.len() - 1) as f64;
        let (i, f) = (h.floor() as usize, h.fract());
        if i + 1 < x.len() { x[i] + f * (x[i + 1] - x[i]) } else { x[i] }
    };
    let iqr = (q(0.75) - q(0.25)) / 1.349;
    let s = if iqr > 0.0 {
        iqr
    } else {
        let m = x.iter().sum::<f64>() / x.len() as f64;
        (x.iter().map(|v| (v - m) * (v - m)).sum::<f64>() / x.len() as f64).sqrt()
    };
    (s > 0.0 && s.is_finite()).then_some(s)
}

/// Simulated annealing for `budget` evaluations (the first is `start`), maximizing `eval`
/// (non-finite values must already be mapped to a large negative number).
///
/// Follows Kirkpatrick, Gelatt & Vecchi (1983, Science 220:671): Metropolis acceptance and a
/// slowly lowered temperature, here on continuous parameters in the unit cube:
///
/// - Initial sample: `start` plus `n_init - 1` uniform random points (they count toward the
///   budget). T0 is the robust spread of their objective values (IQR / 1.349; White 1984 sets T0
///   to the standard deviation of the objective over random states). The walk starts from the
///   best of them.
/// - Temperature: geometric, T_k = T0 * t_ratio^(k / (M - 1)) over the M = budget - n_init moves,
///   so T falls from T0 to t_ratio * T0. T is in objective units: a move that lowers the
///   objective by d is accepted with probability exp(-d / T); moves that don't lower it are always
///   accepted. With T0 ~ 0.1-1 and t_ratio 1e-4, a loss of 0.01 is accepted ~90% of the time at
///   the start and never at the end.
/// - Step: s = (T / T0)^(1/4) in [t_ratio^(1/4), 1]; each dimension is perturbed with probability
///   s (at least one), by `step * s * N(0, 1)`, reflected at the bounds as in DDS. Steps shrink
///   from `step` to `step * t_ratio^(1/4)` (0.3 to 0.03 with the defaults) as the walk cools.
pub fn sa(start: &[f64], budget: usize, set: &SaSettings, rng: &mut Rng, mut eval: impl FnMut(&[f64]) -> f64) -> SaStats {
    let dim = start.len();
    let n_init = set.n_init.clamp(1, budget.max(1));
    let mut cur = start.to_vec();
    let mut cur_f = eval(start);
    let mut init_f = vec![cur_f];
    let mut x = vec![0.0; dim];
    for _ in 1..n_init {
        for v in x.iter_mut() {
            *v = rng.uniform();
        }
        let f = eval(&x);
        init_f.push(f);
        if f > cur_f {
            cur_f = f;
            cur.copy_from_slice(&x);
        }
    }
    // no usable spread (e.g. every sample non-finite): 0.1 objective units
    let t0 = robust_spread(&init_f).unwrap_or(0.1);
    let moves = budget.saturating_sub(n_init);
    let mut st = SaStats { t0, moves, ..Default::default() };
    let mut cand = vec![0.0; dim];
    for k in 0..moves {
        let frac = if moves > 1 { k as f64 / (moves - 1) as f64 } else { 1.0 };
        let t = t0 * set.t_ratio.powf(frac);
        let s = (t / t0).powf(0.25);
        let mut any = false;
        let mut pick = [false; 64];
        assert!(dim <= 64, "more than 64 parameters");
        for p in pick.iter_mut().take(dim) {
            *p = rng.uniform() < s;
            any |= *p;
        }
        if !any {
            pick[rng.below(dim)] = true;
        }
        for j in 0..dim {
            cand[j] = if pick[j] { dds::reflect(cur[j] + set.step * s * rng.normal()) } else { cur[j] };
        }
        let f = eval(&cand);
        let accept = if f >= cur_f {
            st.accepted_better += 1;
            true
        } else if rng.uniform() < ((f - cur_f) / t).exp() {
            st.accepted_worse += 1;
            true
        } else {
            false
        };
        if accept {
            cur.copy_from_slice(&cand);
            cur_f = f;
        }
    }
    st
}

/// Lengths of `restarts` DDS segments sharing `n_iter` candidates as evenly as possible (the
/// first ones get the remainder).
pub fn segments(n_iter: usize, restarts: usize) -> Vec<usize> {
    let k = restarts.max(1).min(n_iter.max(1));
    (0..k).map(|i| n_iter / k + usize::from(i < n_iter % k)).collect()
}

/// DDS with restarts for `budget` evaluations (the first is `start`): the `budget - 1` candidates
/// are split into `restarts` segments (`segments`). Each segment is a full DDS run of its length
/// from the incumbent: its iteration counter starts again at 1, so the perturbation probability
/// p = 1 - ln(it) / ln(n_seg) goes back to 1 (DDS's neighbourhood schedule; r stays `r`), and the
/// best point is kept across segments (not re-evaluated). One segment is plain DDS, the same
/// random draws and comparisons as `calibrate`'s DDS loop.
pub fn dds_restarts(start: &[f64], budget: usize, r: f64, restarts: usize, rng: &mut Rng, mut eval: impl FnMut(&[f64]) -> f64) {
    let mut cur = start.to_vec();
    let mut cur_f = eval(start);
    let mut cand = vec![0.0; start.len()];
    for n_seg in segments(budget.saturating_sub(1), restarts) {
        for it in 1..=n_seg {
            dds::candidate(&cur, it, n_seg, r, rng, &mut cand);
            let f = eval(&cand);
            if f > cur_f {
                cur_f = f;
                cur.copy_from_slice(&cand);
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn sort_and_crowding() {
        let f = vec![vec![1.0, 0.0], vec![0.0, 1.0], vec![0.5, 0.5], vec![0.4, 0.4], vec![0.0, 0.0]];
        let fr = fronts(&f);
        assert_eq!(fr[0], vec![0, 1, 2]);
        assert_eq!(fr[1], vec![3]);
        assert_eq!(fr[2], vec![4]);
        let d = crowding(&f, &fr[0]);
        assert!(d[0].is_infinite() && d[1].is_infinite() && (d[2] - 2.0).abs() < 1e-12);
    }

    #[test]
    fn nsga2_exact_budget_and_finds_optimum() {
        // maximize -sum (x - 0.3)^2 in 5 dims
        let mut n = 0;
        let mut best = f64::NEG_INFINITY;
        let mut rng = Rng::new(7);
        nsga2(&[0.9; 5], 1501, 30, &mut rng, |x| {
            n += 1;
            let v = -x.iter().map(|v| (v - 0.3) * (v - 0.3)).sum::<f64>();
            best = best.max(v);
            vec![v]
        });
        assert_eq!(n, 1501);
        assert!(best > -1e-3, "best {best}");
    }

    #[test]
    fn mo_fronts_are_nondominated() {
        // two conflicting objectives: front is x0 in [0, 1] with x1.. = 0
        let obj = |x: &[f64]| {
            let g: f64 = x[1..].iter().map(|v| v * v).sum();
            vec![-(x[0] + g), -(1.0 - x[0] + g)]
        };
        let mut rng = Rng::new(3);
        let front = nsga2(&[0.5; 4], 2000, 40, &mut rng, obj);
        let mut rng = Rng::new(3);
        let arch = padds(&[0.5; 4], 2000, 0.2, &mut rng, obj);
        for fr in [&front, &arch] {
            assert!(fr.len() > 5);
            for (_, a) in fr.iter() {
                assert!(fr.iter().all(|(_, b)| !dominates(b, a)));
                // close to the true front: f0 + f1 = -1
                assert!(a[0] + a[1] > -1.05, "{a:?}");
            }
        }
    }
    /// Rastrigin in the unit cube (x = 10.24 u - 5.12), negated: maximum 0 at u = 0.5.
    fn rastrigin(u: &[f64]) -> f64 {
        let s: f64 = u.iter().map(|v| {
            let x = 10.24 * v - 5.12;
            x * x - 10.0 * (2.0 * std::f64::consts::PI * x).cos()
        }).sum();
        -(10.0 * u.len() as f64 + s)
    }

    /// Ackley in the unit cube (x = 65.536 u - 32.768), negated: maximum 0 at u = 0.5.
    fn ackley(u: &[f64]) -> f64 {
        let n = u.len() as f64;
        let x: Vec<f64> = u.iter().map(|v| 65.536 * v - 32.768).collect();
        let a = (x.iter().map(|v| v * v).sum::<f64>() / n).sqrt();
        let b = x.iter().map(|v| (2.0 * std::f64::consts::PI * v).cos()).sum::<f64>() / n;
        -(-20.0 * (-0.2 * a).exp() - b.exp() + 20.0 + std::f64::consts::E)
    }

    /// (evaluations, best, every point in the cube) for one optimizer on f
    fn run_opt(name: &str, f: fn(&[f64]) -> f64, dim: usize, budget: usize, seed: u64) -> (usize, f64, bool) {
        let mut rng = Rng::new(seed);
        let (mut n, mut best, mut inside) = (0usize, f64::NEG_INFINITY, true);
        let start = vec![0.9; dim];
        let mut ev = |u: &[f64]| {
            n += 1;
            inside &= u.iter().all(|v| (0.0..=1.0).contains(v));
            let v = f(u);
            best = best.max(v);
            v
        };
        match name {
            "dds" => dds_restarts(&start, budget, 0.2, 1, &mut rng, &mut ev),
            "dds_r" => dds_restarts(&start, budget, 0.2, 3, &mut rng, &mut ev),
            "sa" => {
                let st = sa(&start, budget, &SaSettings::default(), &mut rng, &mut ev);
                assert_eq!(st.moves, budget.saturating_sub(50));
                if budget == 1503 {
                    assert!(st.t0 > 0.0 && st.accepted_worse > 0, "{st:?}");
                }
            }
            "nsga2" => {
                nsga2(&start, budget, 50, &mut rng, |u| vec![ev(u)]);
            }
            _ => unreachable!(),
        }
        (n, best, inside)
    }

    /// best of `budget` uniform random points, the baseline every optimizer must beat
    fn random_search(f: fn(&[f64]) -> f64, dim: usize, budget: usize, seed: u64) -> f64 {
        let mut rng = Rng::new(seed);
        (0..budget).map(|_| f(&(0..dim).map(|_| rng.uniform()).collect::<Vec<_>>())).fold(f64::NEG_INFINITY, f64::max)
    }

    #[test]
    fn multimodal_budget_and_progress() {
        // every optimizer spends exactly the budget, stays in the cube, and beats random search
        // with the same budget (median of 5 seeds) on Rastrigin (8 dims) and Ackley (13 dims)
        for (fname, f, dim) in [("rastrigin", rastrigin as fn(&[f64]) -> f64, 8), ("ackley", ackley, 13)] {
            let start = f(&vec![0.9; dim]);
            let med = |mut v: Vec<f64>| {
                v.sort_by(|a, b| a.total_cmp(b));
                v[v.len() / 2]
            };
            let rs = med((1..=5).map(|s| random_search(f, dim, 1503, s)).collect());
            for name in ["dds", "dds_r", "sa", "nsga2"] {
                let mut bests = vec![];
                for seed in 1..=5 {
                    for budget in [1, 2, 51, 1503] {
                        let (n, best, inside) = run_opt(name, f, dim, budget, seed);
                        assert_eq!(n, budget, "{name} {fname} budget {budget}");
                        assert!(inside, "{name} {fname}: point outside the unit cube");
                        if budget == 1503 {
                            bests.push(best);
                        }
                    }
                }
                let m = med(bests);
                eprintln!("{fname} {dim}d: {name} median best {m:.3} (start {start:.3}, random search {rs:.3})");
                assert!(m > rs, "{name} on {fname}: {m} not better than random search {rs}");
            }
        }
    }

    #[test]
    fn dds_restarts_one_segment_is_dds() {
        // one segment = calibrate's DDS loop: same candidates in the same order
        let f = |u: &[f64]| rastrigin(u);
        let mut a = vec![];
        let mut rng = Rng::new(11);
        dds_restarts(&[0.3; 6], 300, 0.2, 1, &mut rng, |u| {
            a.push(u.to_vec());
            f(u)
        });
        let mut b = vec![u_start()];
        let mut rng = Rng::new(11);
        let (mut cur, mut cur_f) = (u_start(), f(&u_start()));
        let mut cand = vec![0.0; 6];
        for it in 1..=299 {
            dds::candidate(&cur, it, 299, 0.2, &mut rng, &mut cand);
            b.push(cand.clone());
            let v = f(&cand);
            if v > cur_f {
                cur_f = v;
                cur.copy_from_slice(&cand);
            }
        }
        assert_eq!(a, b);
        fn u_start() -> Vec<f64> {
            vec![0.3; 6]
        }
    }

    #[test]
    fn segments_split_evenly() {
        assert_eq!(segments(1502, 3), vec![501, 501, 500]);
        assert_eq!(segments(500, 1), vec![500]);
        assert_eq!(segments(2, 3), vec![1, 1]);
        assert_eq!(segments(0, 3), vec![0]);
    }

    #[test]
    fn sa_temperature_and_acceptance() {
        // T0 from the spread of the initial sample; a flat objective accepts every move
        assert_eq!(robust_spread(&[1.0, -1e300, f64::NEG_INFINITY]), None);
        assert!((robust_spread(&[0.0, 1.0, 2.0, 3.0, 4.0]).unwrap() - 2.0 / 1.349).abs() < 1e-12);
        let mut rng = Rng::new(5);
        let st = sa(&[0.5; 4], 200, &SaSettings::default(), &mut rng, |_| 1.0);
        assert_eq!(st.t0, 0.1);
        assert_eq!((st.moves, st.accepted_better, st.accepted_worse), (150, 150, 0));
    }
}
