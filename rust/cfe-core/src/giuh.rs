//! GIUH time scaling (X2.10): the extra calibration parameter `giuh_scale`, not in C CFE.
//!
//! CFE's GIUH ordinates are hourly fractions: ordinate `i` is the share of a step's surface runoff
//! that leaves the catchment `i` steps later (ordinate 0 in the same step). Read as a travel-time
//! density that is uniform within each hour, ordinate `i` covers travel times `[i, i + 1)` h and the
//! cumulative GIUH `F(t)` is piecewise linear through `F(k) = g_0 + ... + g_{k-1}`.
//!
//! `giuh_scale = s` stretches the time axis: the scaled cumulative GIUH is `G(t) = F(t / s)`, and the
//! new hourly ordinates are its exact integrals over each hour, `h_j = G(j + 1) - G(j)`, for
//! `j = 0 .. ceil(n s) - 1`. They are then rescaled to the original ordinates' sum, so the
//! convolution delivers the same volume. The mean travel time `sum g_i (i + 1/2)` scales by exactly
//! `s` when `s` is an integer (and by `s` up to the hourly binning otherwise). `s < 1` is faster,
//! `s > 1` slower. At `s == 1.0` the ordinates are copied unchanged, so the model is bit-for-bit C
//! CFE.

/// The cumulative GIUH `F(t)` at `t` hours, from the prefix sums `cum` (`cum[k] = g_0 + ... + g_{k-1}`,
/// `cum.len() = n + 1`).
fn cdf(g: &[f64], cum: &[f64], t: f64) -> f64 {
    let n = g.len();
    if t <= 0.0 {
        return 0.0;
    }
    if t >= n as f64 {
        return cum[n];
    }
    let k = t.floor() as usize; // t in [k, k + 1), k < n
    cum[k] + (t - k as f64) * g[k]
}

/// Write the ordinates of `g` stretched by `scale` into `out` (cleared first). `scale` must be finite
/// and > 0. `scale == 1.0` copies `g` unchanged.
pub fn scale_ordinates(g: &[f64], scale: f64, out: &mut Vec<f64>) {
    assert!(scale.is_finite() && scale > 0.0, "giuh_scale must be finite and > 0, got {scale}");
    out.clear();
    if scale == 1.0 || g.is_empty() {
        out.extend_from_slice(g);
        return;
    }
    let n = g.len();
    let mut cum = Vec::with_capacity(n + 1);
    cum.push(0.0);
    for (i, v) in g.iter().enumerate() {
        cum.push(cum[i] + v);
    }
    let total = cum[n];
    let m = ((n as f64 * scale).ceil() as usize).max(1);
    let mut prev = 0.0;
    for j in 0..m {
        let next = cdf(g, &cum, (j + 1) as f64 / scale);
        out.push(next - prev);
        prev = next;
    }
    // volume: keep the original ordinates' sum (the telescoping sum is `total` up to rounding)
    let s: f64 = out.iter().sum();
    if s != 0.0 && s != total {
        let f = total / s;
        for v in out.iter_mut() {
            *v *= f;
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    const G: [f64; 3] = [0.55, 0.25, 0.2]; // the GIUH of every catchment in the t2m4 bundles

    fn scaled(g: &[f64], s: f64) -> Vec<f64> {
        let mut out = vec![];
        scale_ordinates(g, s, &mut out);
        out
    }

    /// Mean travel time [h] with ordinate i covering [i, i + 1).
    fn mean_time(g: &[f64]) -> f64 {
        g.iter().enumerate().map(|(i, v)| v * (i as f64 + 0.5)).sum::<f64>() / g.iter().sum::<f64>()
    }

    #[test]
    fn scale_one_is_identity_bitwise() {
        for g in [&G[..], &[0.1, 0.2, 0.3, 0.25, 0.15][..], &[1.0][..], &[0.3333333333333333, 0.6666666666666667][..]] {
            let out = scaled(g, 1.0);
            assert_eq!(out.len(), g.len());
            assert!(out.iter().zip(g).all(|(a, b)| a.to_bits() == b.to_bits()));
        }
    }

    #[test]
    fn sums_to_one() {
        for s in [0.25, 0.3, 1.0 / 3.0, 0.5, 0.77, 0.999999, 1.000001, 1.5, 2.0, 2.718281828, 3.3, 4.0] {
            let out = scaled(&G, s);
            let sum: f64 = out.iter().sum();
            assert!((sum - 1.0).abs() < 1e-15, "scale {s}: sum {sum}");
            assert!(out.iter().all(|v| *v >= 0.0), "scale {s}: negative ordinate {out:?}");
            assert_eq!(out.len(), ((3.0 * s).ceil() as usize).max(1), "scale {s}");
        }
    }

    #[test]
    fn integer_scales_multiply_the_mean_time() {
        let g5 = [0.1, 0.2, 0.3, 0.25, 0.15];
        for g in [&G[..], &g5[..]] {
            let m1 = mean_time(g);
            for s in [2.0, 3.0, 4.0] {
                let m = mean_time(&scaled(g, s));
                assert!((m - s * m1).abs() < 1e-12, "scale {s}: mean {m} vs {}", s * m1);
            }
        }
        // scale 2 splits each hour in two equal halves
        let out = scaled(&G, 2.0);
        let want = [0.275, 0.275, 0.125, 0.125, 0.1, 0.1];
        assert!(out.iter().zip(want).all(|(a, b)| (a - b).abs() < 1e-15), "{out:?}");
    }

    #[test]
    fn cdf_is_exact_at_hour_boundaries() {
        // G(j) = F(j / s) for any s: the scaled cumulative GIUH at whole hours
        let cum = [0.0, 0.55, 0.8, 1.0];
        for s in [0.4, 0.7, 1.3, 2.5, 3.9] {
            let out = scaled(&G, s);
            let mut acc = 0.0;
            for (j, v) in out.iter().enumerate() {
                acc += v;
                let want = cdf(&G, &cum, (j + 1) as f64 / s);
                assert!((acc - want).abs() < 1e-14, "scale {s}, hour {j}: {acc} vs {want}");
            }
        }
    }

    #[test]
    fn fast_and_slow_limits() {
        // everything within the first hour once n * s <= 1
        assert_eq!(scaled(&G, 0.25), vec![1.0]);
        assert_eq!(scaled(&G, 1.0 / 3.0), vec![1.0]);
        // scale 0.5: hour 0 gets [0, 2) of the original, hour 1 gets [2, 3)
        let h = scaled(&G, 0.5);
        assert_eq!(h.len(), 2);
        assert!((h[0] - 0.8).abs() < 1e-15 && (h[1] - 0.2).abs() < 1e-15, "{h:?}");
        // faster means a smaller mean time, slower a larger one
        let m1 = mean_time(&G);
        assert!(mean_time(&scaled(&G, 0.7)) < m1 && mean_time(&scaled(&G, 1.4)) > m1);
    }

    #[test]
    fn keeps_a_non_unit_sum() {
        let g = [0.5, 0.3, 0.1]; // sums to 0.9
        let out = scaled(&g, 1.7);
        assert!((out.iter().sum::<f64>() - 0.9).abs() < 1e-15);
    }
}
