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
}
