//! Dynamically Dimensioned Search (Tolson & Shoemaker 2007), one catchment at a time, the same
//! steps as calibrate.py `dds_candidates`:
//!
//! - p = 1 - ln(it) / ln(n_iter) (1 if n_iter <= 1); each dimension is perturbed with probability
//!   p, and one random dimension if none was picked;
//! - cand = best + r * N(0, 1) on the picked dimensions, in the unit cube;
//! - reflect at the bounds; a reflection that overshoots the other bound is clamped to the
//!   violated one.
//!
//! The random stream is not NumPy's (results differ run to run as with another seed). Each
//! catchment has its own stream seeded from (seed, catchment id), so results don't depend on
//! thread count, block size, catchment order or resuming.

/// xoshiro256** seeded by splitmix64.
#[derive(Clone, Debug)]
pub struct Rng {
    s: [u64; 4],
    spare_normal: Option<f64>,
}

fn splitmix(x: &mut u64) -> u64 {
    *x = x.wrapping_add(0x9E3779B97F4A7C15);
    let mut z = *x;
    z = (z ^ (z >> 30)).wrapping_mul(0xBF58476D1CE4E5B9);
    z = (z ^ (z >> 27)).wrapping_mul(0x94D049BB133111EB);
    z ^ (z >> 31)
}

/// FNV-1a of a catchment id.
fn fnv1a(s: &str) -> u64 {
    let mut h: u64 = 0xcbf29ce484222325;
    for b in s.bytes() {
        h ^= b as u64;
        h = h.wrapping_mul(0x100000001b3);
    }
    h
}

impl Rng {
    pub fn new(seed: u64) -> Rng {
        let mut x = seed;
        Rng { s: [splitmix(&mut x), splitmix(&mut x), splitmix(&mut x), splitmix(&mut x)], spare_normal: None }
    }

    /// The stream of one catchment in a run with this seed.
    pub fn for_catchment(seed: u64, id: &str) -> Rng {
        let mut x = seed ^ fnv1a(id).rotate_left(17);
        Rng::new(splitmix(&mut x))
    }

    pub fn next_u64(&mut self) -> u64 {
        let r = self.s[1].wrapping_mul(5).rotate_left(7).wrapping_mul(9);
        let t = self.s[1] << 17;
        self.s[2] ^= self.s[0];
        self.s[3] ^= self.s[1];
        self.s[1] ^= self.s[2];
        self.s[0] ^= self.s[3];
        self.s[2] ^= t;
        self.s[3] = self.s[3].rotate_left(45);
        r
    }

    /// Uniform in [0, 1).
    pub fn uniform(&mut self) -> f64 {
        (self.next_u64() >> 11) as f64 * (1.0 / (1u64 << 53) as f64)
    }

    /// Uniform integer in 0..n.
    pub fn below(&mut self, n: usize) -> usize {
        ((self.uniform() * n as f64) as usize).min(n - 1)
    }

    /// Standard normal (Marsaglia polar method).
    pub fn normal(&mut self) -> f64 {
        if let Some(z) = self.spare_normal.take() {
            return z;
        }
        loop {
            let u = 2.0 * self.uniform() - 1.0;
            let v = 2.0 * self.uniform() - 1.0;
            let s = u * u + v * v;
            if s > 0.0 && s < 1.0 {
                let m = (-2.0 * s.ln() / s).sqrt();
                self.spare_normal = Some(v * m);
                return u * m;
            }
        }
    }
}

/// One DDS candidate (unit cube) from the current best, for 1-based iteration `it` of `n_iter`.
pub fn candidate(best_u: &[f64], it: usize, n_iter: usize, r: f64, rng: &mut Rng, out: &mut [f64]) {
    let n_dim = best_u.len();
    let p = if n_iter > 1 { 1.0 - (it as f64).ln() / (n_iter as f64).ln() } else { 1.0 };
    let mut any = false;
    let mut pick = [false; 64];
    assert!(n_dim <= 64, "more than 64 parameters");
    for j in 0..n_dim {
        pick[j] = rng.uniform() < p;
        any |= pick[j];
    }
    if !any {
        pick[rng.below(n_dim)] = true;
    }
    for j in 0..n_dim {
        // NumPy draws a normal for every dimension and multiplies by pick; drawing only for the
        // picked ones gives the same distribution
        let mut c = best_u[j];
        if pick[j] {
            c += r * rng.normal();
        }
        out[j] = reflect(c);
    }
}

/// DDS's bound rule in the unit cube: reflect at the violated bound; a reflection that overshoots
/// the other bound is clamped to the violated one.
#[inline]
pub fn reflect(mut c: f64) -> f64 {
    if c < 0.0 {
        c = -c;
        if c > 1.0 {
            c = 0.0;
        }
    }
    if c > 1.0 {
        c = 2.0 - c;
        if c < 0.0 {
            c = 1.0;
        }
    }
    c
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn reflection_rules() {
        // a fixed "normal" can't be injected, so check the reflection arithmetic via r and best
        let mut rng = Rng::new(1);
        let mut out = [0.0; 3];
        for _ in 0..10000 {
            candidate(&[0.0, 0.5, 1.0], 2, 200, 3.0, &mut rng, &mut out);
            assert!(out.iter().all(|&c| (0.0..=1.0).contains(&c)));
        }
    }

    #[test]
    fn normal_moments() {
        let mut rng = Rng::new(42);
        let n = 200_000;
        let xs: Vec<f64> = (0..n).map(|_| rng.normal()).collect();
        let m = xs.iter().sum::<f64>() / n as f64;
        let v = xs.iter().map(|x| (x - m) * (x - m)).sum::<f64>() / n as f64;
        assert!(m.abs() < 0.01 && (v - 1.0).abs() < 0.01, "mean {m} var {v}");
    }

    #[test]
    fn streams_are_per_catchment() {
        let a = Rng::for_catchment(1, "cat-1").next_u64();
        let b = Rng::for_catchment(1, "cat-2").next_u64();
        let c = Rng::for_catchment(2, "cat-1").next_u64();
        assert!(a != b && a != c);
        assert_eq!(a, Rng::for_catchment(1, "cat-1").next_u64());
    }

    #[test]
    fn perturbation_probability_decays() {
        // late iterations perturb ~1 dimension, early ones most
        let mut rng = Rng::new(3);
        let best = [0.5; 13];
        let mut out = [0.0; 13];
        let count = |it: usize, rng: &mut Rng, out: &mut [f64; 13]| {
            let mut tot = 0;
            for _ in 0..2000 {
                candidate(&best, it, 200, 0.2, rng, out);
                tot += out.iter().filter(|&&c| c != 0.5).count();
            }
            tot as f64 / 2000.0
        };
        let early = count(1, &mut rng, &mut out);
        let late = count(200, &mut rng, &mut out);
        assert!(early > 12.9 && (late - 1.0).abs() < 1e-9, "early {early} late {late}");
    }
}
