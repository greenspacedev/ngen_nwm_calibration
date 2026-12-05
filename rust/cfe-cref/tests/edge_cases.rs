//! Differential edge-case tests: cfe-core against the real C CFE (external/cfe, through its BMI,
//! driven as bmi-driver drives it), bit for bit on every output and step, on synthetic forcing
//! built to push each code path (docs/cfe_rust_plan.md section 5.4). Each test also asserts the
//! scenario really happened, so a test can't pass by never reaching its branch.

use cfe_core::{Cfe, CfeConfig, Options, Params, Partitioning, StepOut};
use cfe_cref::CModel;
use std::path::PathBuf;

/// An NGIAB CFE .ini (Provo cat-2863621), used as the base for every scenario.
const BASE_INI: &str = "forcing_file=BMI
surface_water_partitioning_scheme=Schaake
surface_runoff_scheme=GIUH
soil_params.depth=2.0[m]
soil_params.b=4.273288726806641[]
soil_params.satdk=9.977458068692622e-07[m s-1]
soil_params.satpsi=0.025852833173052807[m]
soil_params.slop=0.2592014968395233[m/m]
soil_params.smcmax=0.4101504385471344[m/m]
soil_params.wltsmc=0.04699999839067459[m/m]
soil_params.expon=1.0[]
soil_params.expon_secondary=1.0[]
max_gw_storage=0.09987834999999999[m]
Cgw=0.005[m h-1]
expon=2.0[]
gw_storage=0.05[m/m]
alpha_fc=0.33
soil_storage=0.05[m/m]
K_nash_subsurface=0.03[]
K_lf=0.01[]
nash_storage_subsurface=0.0,0.0
giuh_ordinates=0.55,0.25,0.2
num_timesteps=1
verbosity=0
DEBUG=0
refkdt=2.0
";

/// The C BMI output names compared (GIUH_RUNOFF duplicates DIRECT_RUNOFF).
const NAMES: [&str; 13] = [
    "Q_OUT",
    "ACTUAL_ET",
    "POTENTIAL_ET",
    "SOIL_STORAGE",
    "GW_STORAGE",
    "SOIL_STORAGE_CHANGE",
    "RAIN_RATE",
    "INFILTRATION_EXCESS",
    "DIRECT_RUNOFF",
    "NASH_LATERAL_RUNOFF",
    "DEEP_GW_TO_CHANNEL_FLUX",
    "SOIL_TO_GW_FLUX",
    "NWM_PONDED_DEPTH",
];

/// BASE_INI with keys replaced (or appended when absent).
fn ini(over: &[(&str, &str)]) -> String {
    let mut lines: Vec<String> = BASE_INI.lines().map(String::from).collect();
    for (k, v) in over {
        let new = format!("{k}={v}");
        match lines.iter().position(|l| l.split_once('=').map(|(a, _)| a) == Some(*k)) {
            Some(i) => lines[i] = new,
            None => lines.push(new),
        }
    }
    lines.join("\n") + "\n"
}

struct Run {
    rust: Vec<StepOut>,
    model: Cfe,
    c_gw_warnings: i64,
}

/// Run C and Rust on the same .ini, parameters (set in the given order on the C side) and
/// forcing; panic at the first step/variable whose bits differ.
fn diff_run(name: &str, ini_text: &str, params: &[(&str, f64)], qinsur: &[f64], evap: &[f64]) -> Run {
    diff_run_opts(name, ini_text, params, qinsur, evap, Options::default(), 1.0)
}

fn diff_run_opts(
    name: &str,
    ini_text: &str,
    params: &[(&str, f64)],
    qinsur: &[f64],
    evap: &[f64],
    opt: Options,
    pet_mult: f64,
) -> Run {
    let dir = PathBuf::from(env!("CARGO_TARGET_TMPDIR")).join("cfe_edge");
    std::fs::create_dir_all(&dir).unwrap();
    let path = dir.join(format!("{name}.ini"));
    std::fs::write(&path, ini_text).unwrap();

    let mut c = CModel::new(&path, params).unwrap_or_else(|e| panic!("{name}: {e}"));
    // the C side gets the PET multiplier applied to its input, as a coupled-input scale would
    let evap_c: Vec<f64> = evap.iter().map(|e| if pet_mult == 1.0 { *e } else { e * pet_mult + 0.0 }).collect();
    let crun = c.run(qinsur, &evap_c, &NAMES);
    assert_eq!(crun.other_prints, 0, "{name}: unexpected C printf output");

    let cfg = CfeConfig::parse(ini_text).unwrap();
    let mut p = Params::from_config(&cfg);
    for (k, v) in params {
        p.set(k, *v).unwrap();
    }
    p.pet_multiplier = pet_mult;
    let mut m = Cfe::new(&cfg, &p, opt);
    let rust: Vec<StepOut> = (0..qinsur.len()).map(|k| m.step(qinsur[k], evap[k])).collect();

    if opt == Options::default() {
        for k in 0..qinsur.len() {
            for (j, n) in NAMES.iter().enumerate() {
                let (cv, rv) = (crun.out[k][j], rust[k].get(n).unwrap());
                assert!(
                    cv.to_bits() == rv.to_bits(),
                    "{name}: first difference at step {k}, {n}: C {cv:e} vs Rust {rv:e} (inputs {:e}, {:e})",
                    qinsur[k],
                    evap[k]
                );
            }
        }
        assert_eq!(crun.gw_warnings as u64, m.counters.gw_flux_capped, "{name}: GW warning count");
    }
    Run { rust, model: m, c_gw_warnings: crun.gw_warnings }
}

/// Deterministic PRNG (splitmix64) so the tests need no dependencies and are reproducible.
struct Rng(u64);
impl Rng {
    fn next_u64(&mut self) -> u64 {
        self.0 = self.0.wrapping_add(0x9E3779B97F4A7C15);
        let mut z = self.0;
        z = (z ^ (z >> 30)).wrapping_mul(0xBF58476D1CE4E5B9);
        z = (z ^ (z >> 27)).wrapping_mul(0x94D049BB133111EB);
        z ^ (z >> 31)
    }
    /// uniform [0, 1)
    fn u(&mut self) -> f64 {
        (self.next_u64() >> 11) as f64 / (1u64 << 53) as f64
    }
    fn range(&mut self, lo: f64, hi: f64) -> f64 {
        lo + self.u() * (hi - lo)
    }
    fn log_range(&mut self, lo: f64, hi: f64) -> f64 {
        10f64.powf(self.range(lo.log10(), hi.log10()))
    }
}

/// Storms: dry spells, then rain events of random length and intensity (QINSUR m/s); PET with a
/// diurnal cycle (EVAPOTRANS m/s), occasionally negative (dew), as Noah produces.
fn forcing(rng: &mut Rng, n: usize, max_rain_mm_h: f64, dew: bool) -> (Vec<f64>, Vec<f64>) {
    let mut q = vec![0.0; n];
    let mut e = vec![0.0; n];
    let mut k = 0;
    while k < n {
        k += (rng.range(0.0, 72.0)) as usize;
        let len = 1 + rng.range(0.0, 24.0) as usize;
        let peak = rng.range(0.0, max_rain_mm_h) / 3_600_000.0;
        for i in k..(k + len).min(n) {
            q[i] = peak * rng.u();
        }
        k += len;
    }
    for (i, v) in e.iter_mut().enumerate() {
        let day = ((i % 24) as f64 / 24.0 * std::f64::consts::TAU).sin().max(0.0);
        *v = 2.5e-7 * day * rng.range(0.5, 1.5);
        if dew && rng.u() < 0.05 {
            *v = -rng.range(0.0, 2e-8);
        }
    }
    (q, e)
}

const MM_H: f64 = 1.0 / 3_600_000.0; // 1 mm/h as m/s

#[test]
fn ini_parsing_matches_c_values() {
    // Every derived quantity flows into the outputs; this checks the parser itself.
    let cfg = CfeConfig::parse(BASE_INI).unwrap();
    assert_eq!(cfg.depth, 2.0);
    assert_eq!(cfg.satdk, 9.977458068692622e-07);
    assert_eq!(cfg.alpha_fc, 0.33);
    assert_eq!(cfg.refkdt, 2.0);
    assert_eq!(cfg.giuh_ordinates, vec![0.55, 0.25, 0.2]);
    assert_eq!(cfg.nash_storage_init, vec![0.0, 0.0]);
    assert_eq!(cfg.gw_storage_init_m, 0.05 * 0.09987834999999999);
    assert!(CfeConfig::parse(&ini(&[("surface_water_partitioning_scheme", "Xinanjiang")])).is_err());
    assert!(CfeConfig::parse(&ini(&[("surface_runoff_scheme", "NASH_CASCADE")])).is_err());
    assert!(CfeConfig::parse(&ini(&[("is_aet_rootzone", "true")])).is_err());
}

#[test]
fn zero_rain_drydown() {
    // No water input for 1.5 years: ET dries the soil through the field-capacity and Budyko
    // branches down to the wilting point; the groundwater drains.
    let n = 13_000;
    let q = vec![0.0; n];
    let e: Vec<f64> = (0..n).map(|i| 3e-7 * ((i % 24) as f64 / 24.0 * 6.283).sin().max(0.0)).collect();
    let r = diff_run("zero_rain", &ini(&[("soil_storage", "0.9[m/m]")]), &[], &q, &e);
    let m = &r.model;
    assert!(r.rust.iter().all(|o| o.infiltration_excess == 0.0 && o.rain_rate == 0.0));
    assert!(r.rust[0].soil_storage > m.soil_threshold(), "starts above field capacity");
    let last = r.rust.last().unwrap();
    assert!(last.soil_storage < m.soil_threshold() && last.soil_storage <= m.wilting_point() * 1.01);
    assert!(last.actual_et < 1e-7, "ET has stopped near the wilting point");
}

#[test]
fn soil_full_overflow_to_runoff() {
    // Saturated start, no drainage (slope 0, Klf 0), steady heavy rain, no PET: Schaake's
    // infiltration capacity is 0, so all rain runs off and the soil stays at its maximum.
    let n = 500;
    let q = vec![20.0 * MM_H; n];
    let e = vec![0.0; n];
    let r = diff_run("soil_full", &ini(&[("soil_storage", "1.0[m/m]")]), &[("slope", 0.0), ("Klf", 0.0)], &q, &e);
    let m = &r.model;
    assert_eq!(r.rust[n - 1].soil_storage, m.soil_max());
    assert!(r.rust.iter().all(|o| o.infiltration_excess == o.rain_rate));
}

#[test]
fn soil_overfull_start_hits_both_caps() {
    // soil_storage > 1 starts the soil above its maximum (negative deficit): Schaake's
    // `0 > deficit` branch and the cfe.c:161 cap (storage set to max, then the negative
    // infiltration added). Valid configurations can't reach these (REFERENCE.md); C defines the
    // behaviour, so match it.
    let n = 300;
    let mut rng = Rng(7);
    let (q, e) = forcing(&mut rng, n, 30.0, false);
    let r = diff_run(
        "soil_overfull",
        &ini(&[("soil_storage", "1.3[m/m]")]),
        &[("satdk", 5e-5), ("slope", 1.0)],
        &q,
        &e,
    );
    assert!(r.model.counters.soil_infil_capped > 0, "cfe.c:161 not reached");
}

#[test]
fn saturated_soil_fast_percolation() {
    // Soil held at saturation by heavy rain while percolating fast with no lateral flow and no
    // PET: the closest a valid start gets to cfe.c:189 (previous percolation > deficit), which
    // needs the deficit to round below the last percolation. Only C equality is asserted.
    let n = 2000;
    let q = vec![80.0 * MM_H; n];
    let e = vec![0.0; n];
    for (i, satdk) in [1e-6, 7e-6, 3e-5, 7.26e-4].into_iter().enumerate() {
        let r = diff_run(
            &format!("saturated_{i}"),
            &ini(&[("soil_storage", "1.0[m/m]"), ("gw_storage", "0.0[m/m]")]),
            &[("satdk", satdk), ("slope", 1.0), ("Klf", 0.0), ("max_gw_storage", 0.25), ("Cgw", 1.8e-3)],
            &q,
            &e,
        );
        eprintln!("satdk {satdk:e}: cfe.c:189 fired {} times", r.model.counters.soil_perc_deficit);
    }
}

#[test]
fn gw_at_capacity_caps_percolation() {
    // Full, small groundwater reservoir that barely drains: percolation is capped at the
    // groundwater deficit (cfe.c:219).
    let n = 3000;
    let mut rng = Rng(11);
    let (q, e) = forcing(&mut rng, n, 15.0, false);
    let r = diff_run(
        "gw_capacity",
        &ini(&[("gw_storage", "1.0[m/m]"), ("max_gw_storage", "0.01[m]"), ("soil_storage", "0.8[m/m]")]),
        &[("max_gw_storage", 0.01), ("Cgw", 1e-9), ("satdk", 1e-5), ("slope", 1.0)],
        &q,
        &e,
    );
    assert!(r.model.counters.gw_perc_capped > 0, "GW cap not reached");
    let m = &r.model;
    assert!(r.rust.iter().any(|o| o.gw_storage >= m.gw_max() * 0.999999));
}

#[test]
fn gw_outflow_larger_than_storage() {
    // Fast exponential groundwater: the outflow formula exceeds the storage and is capped
    // (C prints a WARNING every such step; the count must match the Rust counter).
    let n = 2000;
    let mut rng = Rng(13);
    let (q, e) = forcing(&mut rng, n, 20.0, false);
    let r = diff_run("gw_outflow_cap", &ini(&[]), &[("Cgw", 0.5), ("expon", 8.0), ("max_gw_storage", 0.02)], &q, &e);
    assert!(r.c_gw_warnings > 0 && r.model.counters.gw_flux_capped as i64 == r.c_gw_warnings);
}

#[test]
fn pet_exceeds_available_water() {
    // PET of ~1 m/h: ET from rain takes all rain (rain < PET), ET from soil is limited by the
    // storage (min(PET, storage) above field capacity).
    let n = 400;
    let mut rng = Rng(17);
    let (q, _) = forcing(&mut rng, n, 10.0, false);
    let e = vec![3e-4; n];
    let r = diff_run("pet_gt_storage", &ini(&[("soil_storage", "0.95[m/m]")]), &[], &q, &e);
    assert!(r.rust.iter().any(|o| o.rain_rate > 0.0 && o.actual_et >= o.rain_rate && o.infiltration_excess == 0.0));
    assert!(r.rust.iter().any(|o| o.actual_et > o.rain_rate && o.soil_storage == 0.0), "ET never emptied the soil");
}

#[test]
fn negative_pet_dew() {
    // Noah's EVAPOTRANS can be negative (condensation). C then has negative ET from rain, which
    // adds to the rain; the port must do the same arithmetic.
    let n = 3000;
    let mut rng = Rng(19);
    let (q, mut e) = forcing(&mut rng, n, 10.0, true);
    for (i, v) in e.iter_mut().enumerate() {
        if i % 7 == 0 {
            *v = -1e-8;
        }
    }
    let r = diff_run("negative_pet", &ini(&[]), &[], &q, &e);
    assert!(r.rust.iter().any(|o| o.actual_et < 0.0), "negative ET path not reached");
}

#[test]
fn exponents_not_one() {
    // Nonlinear soil outlets and a steep groundwater exponent.
    let n = 5000;
    let mut rng = Rng(23);
    let (q, e) = forcing(&mut rng, n, 25.0, true);
    let r = diff_run(
        "exponents",
        &ini(&[("soil_params.expon", "2.5[]"), ("soil_params.expon_secondary", "0.6[]"), ("soil_storage", "0.7[m/m]")]),
        &[("expon", 6.5), ("satdk", 2e-5), ("Klf", 0.2)],
        &q,
        &e,
    );
    assert!(r.rust.iter().any(|o| o.soil_to_gw_flux > 0.0 && o.nash_lateral_runoff > 0.0));
}

#[test]
fn three_nash_reservoirs_long_giuh_nonzero_start() {
    let n = 3000;
    let mut rng = Rng(29);
    let (q, e) = forcing(&mut rng, n, 25.0, false);
    let r = diff_run(
        "nash3",
        &ini(&[
            ("nash_storage_subsurface", "0.001,0.002,0.003"),
            ("giuh_ordinates", "0.05,0.1,0.2,0.3,0.2,0.1,0.05"),
            ("soil_storage", "0.6[m/m]"),
        ]),
        &[("Kn", 0.4), ("Klf", 0.3)],
        &q,
        &e,
    );
    assert_eq!(r.model.nash_storage().len(), 3);
    assert!(r.rust.iter().any(|o| o.nwm_ponded_depth > 0.0));
}

#[test]
fn single_nash_reservoir_from_count() {
    // fewer than 2 storage values: N_nash_subsurface zeros
    let n = 1000;
    let mut rng = Rng(31);
    let (q, e) = forcing(&mut rng, n, 25.0, false);
    let t = ini(&[("nash_storage_subsurface", "0.0"), ("N_nash_subsurface", "1")]);
    let r = diff_run("nash1", &t, &[("Kn", 0.5), ("Klf", 0.2)], &q, &e);
    assert_eq!(r.model.nash_storage().len(), 1);
}

#[test]
fn calibration_edges_kn_klf_zero() {
    // Kn = 0 (Nash never drains) and Klf = 0 (no lateral flow), the bounds DDS finds.
    let n = 3000;
    let mut rng = Rng(37);
    let (q, e) = forcing(&mut rng, n, 25.0, false);
    let r = diff_run("kn0", &ini(&[]), &[("Kn", 0.0), ("Klf", 0.5)], &q, &e);
    assert!(r.rust.iter().all(|o| o.nash_lateral_runoff == 0.0));
    let r = diff_run("klf0", &ini(&[]), &[("Klf", 0.0)], &q, &e);
    assert!(r.rust.iter().all(|o| o.nash_lateral_runoff == 0.0));
}

#[test]
fn max_gw_storage_quirk_and_fix() {
    // C keeps the initial GW storage at gw_storage * (ini max_gw_storage) when max_gw_storage is
    // set; the default port matches C; the fix option rescales it.
    let n = 500;
    let mut rng = Rng(41);
    let (q, e) = forcing(&mut rng, n, 10.0, false);
    let t = ini(&[("gw_storage", "0.5[m/m]")]);
    let params = [("max_gw_storage", 0.2)];
    let quirk = diff_run("gw_quirk", &t, &params, &q, &e);
    let fixed = diff_run_opts("gw_fixed", &t, &params, &q, &e, Options { fix_gw_init: true }, 1.0);
    let cfg = CfeConfig::parse(&t).unwrap();
    // reconstruct step-0 starting storage from step-0 outputs: storage + outflow - percolation
    let start = |o: &StepOut| o.gw_storage + o.deep_gw_to_channel_flux - o.soil_to_gw_flux;
    assert!((start(&quirk.rust[0]) - 0.5 * cfg.max_gw_storage).abs() < 1e-15);
    assert!((start(&fixed.rust[0]) - 0.5 * 0.2).abs() < 1e-15);
}

#[test]
fn gw_init_above_calibrated_max() {
    // With the quirk, the initial GW storage comes from the .ini max_gw_storage. If the
    // calibrated max is smaller, the GW deficit is negative at the first step, percolation is
    // "capped" to that negative value and water moves from GW up into the soil
    // (SOIL_TO_GW_FLUX < 0), which can overfill the soil. C does this; so does the default port.
    // NGIAB inis use gw_storage = 0.05, so the initial storage is 5% of the .ini max (at most
    // 0.0093 m in the six basins, under the 0.01 m lower bound of the stage-2 range).
    let n = 200;
    let mut rng = Rng(53);
    let (q, e) = forcing(&mut rng, n, 10.0, false);
    let t = ini(&[("gw_storage", "0.9[m/m]"), ("max_gw_storage", "0.2[m]"), ("soil_storage", "0.9[m/m]")]);
    let params = [("max_gw_storage", 0.05), ("satdk", 2e-5), ("slope", 1.0)];
    let r = diff_run("gw_init_above_max", &t, &params, &q, &e);
    assert!(r.rust[0].soil_to_gw_flux < 0.0, "expected upward (negative) percolation at step 0");
    let fixed = diff_run_opts("gw_init_above_max_fixed", &t, &params, &q, &e, Options { fix_gw_init: true }, 1.0);
    assert!(fixed.rust.iter().all(|o| o.soil_to_gw_flux >= 0.0));
}

#[test]
fn pet_multiplier() {
    // At 1.0 the port is C; otherwise it equals C fed the scaled PET.
    let n = 3000;
    let mut rng = Rng(43);
    let (q, e) = forcing(&mut rng, n, 20.0, true);
    diff_run_opts("pet_mult_1", &ini(&[]), &[], &q, &e, Options::default(), 1.0);
    let r = diff_run_opts("pet_mult_07", &ini(&[]), &[], &q, &e, Options::default(), 0.7);
    let r1 = diff_run("pet_mult_ref", &ini(&[]), &[], &q, &e);
    let et = |v: &[StepOut]| v.iter().map(|o| o.actual_et).sum::<f64>();
    assert!(et(&r.rust) < et(&r1.rust));
}

#[test]
fn giuh_scale() {
    // X2.10. At 1.0 the port is C (every other test runs with the default). Otherwise it equals C
    // given an .ini whose giuh_ordinates are the stretched ordinates, written at full precision.
    let n = 3000;
    let mut rng = Rng(59);
    let (q, e) = forcing(&mut rng, n, 30.0, false);
    let base = ini(&[("soil_storage", "0.6[m/m]")]);
    let cfg = CfeConfig::parse(&base).unwrap();
    for s in [0.25, 0.6, 1.7, 4.0] {
        let mut g = vec![];
        cfe_core::giuh::scale_ordinates(&cfg.giuh_ordinates, s, &mut g);
        let list = g.iter().map(|v| format!("{v:?}")).collect::<Vec<_>>().join(",");
        let c_ini = ini(&[("soil_storage", "0.6[m/m]"), ("giuh_ordinates", &list)]);
        assert_eq!(CfeConfig::parse(&c_ini).unwrap().giuh_ordinates, g, "ordinates must round-trip exactly");
        let r_c = diff_run(&format!("giuh_scale_{s}"), &c_ini, &[], &q, &e); // bitwise vs C
        let mut p = Params::from_config(&cfg);
        p.set("giuh_scale", s).unwrap();
        let mut m = Cfe::new(&cfg, &p, Options::default());
        for k in 0..n {
            let o = m.step(q[k], e[k]);
            for name in NAMES {
                let (a, b) = (o.get(name).unwrap(), r_c.rust[k].get(name).unwrap());
                assert!(a.to_bits() == b.to_bits(), "scale {s}, step {k}, {name}: {a:e} vs {b:e}");
            }
        }
        assert_eq!(m.giuh_queue().len(), g.len());
    }
    // the scale changes the hydrograph: slower peaks lower
    let peak = |s: f64| {
        let mut p = Params::from_config(&cfg);
        p.giuh_scale = s;
        let mut m = Cfe::new(&cfg, &p, Options::default());
        (0..n).map(|k| m.step(q[k], e[k]).direct_runoff).fold(0.0, f64::max)
    };
    assert!(peak(0.25) > peak(1.0) && peak(1.0) > peak(4.0));
}

#[test]
fn set_value_order_does_not_matter() {
    // Each soil set_value re-runs init_soil_reservoir from the current values, so the order of
    // model_params doesn't change C's state; the port applies them all at once.
    let n = 2000;
    let mut rng = Rng(47);
    let (q, e) = forcing(&mut rng, n, 20.0, false);
    let params = [
        ("b", 7.0),
        ("satpsi", 0.3),
        ("satdk", 3e-6),
        ("maxsmc", 0.5),
        ("refkdt", 1.2),
        ("slope", 0.4),
        ("max_gw_storage", 0.15),
        ("expon", 3.0),
        ("Cgw", 2e-4),
        ("Klf", 0.1),
        ("Kn", 0.2),
        ("wltsmc", 0.08),
        ("alpha_fc", 0.4),
    ];
    let mut rev = params;
    rev.reverse();
    diff_run("order_fwd", &ini(&[]), &params, &q, &e);
    diff_run("order_rev", &ini(&[]), &rev, &q, &e);
}

#[test]
fn fuzz_random_configs_and_storms() {
    // 300 random catchments: parameters over (and beyond) the stage-2 calibration ranges,
    // random initial states, soil exponents, Nash/GIUH shapes, storms up to 150 mm/h, dew.
    let mut rng = Rng(20261125);
    let mut reached = [0u64; 4];
    let mut quirk_cases = 0;
    for case in 0..300 {
        let n_nash = 1 + (rng.u() * 3.0) as usize;
        let nash: Vec<String> = (0..n_nash).map(|_| format!("{:?}", rng.range(0.0, 0.01))).collect();
        let nash = if n_nash == 1 { "0.0".to_string() } else { nash.join(",") };
        let n_giuh = 1 + (rng.u() * 8.0) as usize;
        // ordinates sum to 1 (as NGIAB's do), else the GIUH itself creates or destroys water
        let w: Vec<f64> = (0..n_giuh).map(|_| rng.u() + 1e-3).collect();
        let tot: f64 = w.iter().sum();
        let giuh: Vec<String> = w.iter().map(|x| format!("{:?}", x / tot)).collect();
        let t = ini(&[
            ("soil_storage", &format!("{:?}[m/m]", rng.range(0.0, 1.0))),
            ("gw_storage", &format!("{:?}[m/m]", rng.range(0.0, 1.0))),
            ("max_gw_storage", &format!("{:?}[m]", rng.range(0.01, 0.3))),
            ("soil_params.expon", &format!("{:?}[]", rng.range(0.5, 3.0))),
            ("soil_params.expon_secondary", &format!("{:?}[]", rng.range(0.5, 3.0))),
            ("soil_params.depth", &format!("{:?}[m]", rng.range(1.0, 3.0))),
            ("N_nash_subsurface", &n_nash.to_string()),
            ("nash_storage_subsurface", &nash),
            ("giuh_ordinates", &giuh.join(",")),
        ]);
        let params = [
            ("b", rng.range(2.0, 15.0)),
            ("satpsi", rng.range(0.03, 0.955)),
            ("satdk", rng.log_range(1e-7, 7.26e-4)),
            ("maxsmc", rng.range(0.16, 0.59)),
            ("refkdt", rng.range(0.1, 4.0)),
            ("slope", rng.range(0.0, 1.0)),
            ("max_gw_storage", rng.range(0.01, 0.25)),
            ("expon", rng.range(1.0, 8.0)),
            ("Cgw", rng.log_range(1.8e-6, 1.8e-3)),
            ("Klf", rng.range(0.0, 1.0)),
            ("Kn", rng.range(0.0, 1.0)),
            ("wltsmc", rng.range(0.01, 0.138)),
            ("alpha_fc", rng.range(0.1, 0.5)),
        ];
        let (q, e) = forcing(&mut rng, 3000, 150.0, true);
        let r = diff_run(&format!("fuzz_{case:03}"), &t, &params, &q, &e);
        let c = r.model.counters;
        reached[0] += c.gw_flux_capped;
        reached[1] += c.gw_perc_capped;
        reached[2] += r.rust.iter().filter(|o| o.infiltration_excess > 0.0).count() as u64;
        reached[3] += r.rust.iter().filter(|o| o.actual_et < 0.0).count() as u64;
        // Mass balance closes from a valid start. Not when the initial GW storage (from the .ini
        // max, the max_gw_storage quirk) exceeds the calibrated max: see
        // gw_init_above_calibrated_max; those cases still had to match C above.
        let cfg = CfeConfig::parse(&t).unwrap();
        if cfg.gw_storage_init_m > params[6].1 {
            quirk_cases += 1;
            continue;
        }
        let res = r.model.residuals();
        let scale = r.model.massbal.volin + r.model.massbal.volstart;
        assert!(
            res[0].abs() <= 1e-12 * scale,
            "case {case}: residuals [global, precip, surface, soil, nash, gw] = {res:?}; counters {:?}",
            r.model.counters,
        );
    }
    eprintln!("fuzz: 300 cases bit-identical to C; {quirk_cases} start with GW above the calibrated max; branch hits {reached:?}");
    assert!(reached.iter().all(|&x| x > 0), "fuzz didn't reach every branch: {reached:?}");
}

// ---------------------------------------------------------------------------------------------
// Xinanjiang partitioning (X2.9): Xinanjiang_partitioning_scheme, cfe.c:427

/// BASE_INI (with `over` applied) switched to Xinanjiang: the scheme line is replaced by the scheme
/// and the four Xinanjiang keys, in that order (C reads the keys only after the scheme line).
fn xaj_ini(a: f64, b: f64, x: f64, urban: f64, over: &[(&str, &str)]) -> String {
    let base = ini(over);
    let block = format!(
        "surface_water_partitioning_scheme=Xinanjiang\na_Xinanjiang_inflection_point_parameter={a:?}\n\
         b_Xinanjiang_shape_parameter={b:?}\nx_Xinanjiang_shape_parameter={x:?}\nurban_decimal_fraction={urban:?}"
    );
    let out = base.replace("surface_water_partitioning_scheme=Schaake", &block);
    assert_ne!(out, base);
    out
}

#[test]
fn xaj_ini_parsing() {
    let t = xaj_ini(-0.2, 0.2, 0.3, 0.1, &[]);
    let cfg = CfeConfig::parse(&t).unwrap();
    assert_eq!(cfg.partitioning, Partitioning::Xinanjiang { a: -0.2, b: 0.2, x: 0.3, urban_decimal_fraction: 0.1 });
    let p = Params::from_config(&cfg);
    assert_eq!((p.xaj_a, p.xaj_b, p.xaj_x), (-0.2, 0.2, 0.3));
    // C refuses a Xinanjiang .ini without the four keys; so does the port
    assert!(CModel::new(&write_ini("xaj_missing", &ini(&[("surface_water_partitioning_scheme", "Xinanjiang")])), &[]).is_err());
}

fn write_ini(name: &str, text: &str) -> PathBuf {
    let dir = PathBuf::from(env!("CARGO_TARGET_TMPDIR")).join("cfe_edge");
    std::fs::create_dir_all(&dir).unwrap();
    let path = dir.join(format!("{name}.ini"));
    std::fs::write(&path, text).unwrap();
    path
}

#[test]
fn xaj_both_curve_branches_and_free_water() {
    // No PET, so the soil storage the partition sees is the previous step's SOIL_STORAGE. Long wet
    // and dry spells move W/Wmax through both halves of the double parabola (Eqn. 2a below 0.5 - a,
    // 2b above) and the soil above field capacity (free water S > 0, the x-shape term).
    let n = 6000;
    let mut rng = Rng(101);
    let (q, _) = forcing(&mut rng, n, 20.0, false);
    let e = vec![0.0; n];
    for (i, a) in [-0.3, 0.0, 0.25].into_iter().enumerate() {
        let t = xaj_ini(a, 0.4, 0.6, 0.0, &[("soil_storage", "0.02[m/m]")]);
        let r = diff_run(&format!("xaj_branches_{i}"), &t, &[("satdk", 3e-6), ("slope", 0.3), ("Klf", 0.05)], &q, &e);
        let fc = r.model.soil_threshold();
        let (mut lo, mut hi, mut free) = (0, 0, 0);
        for k in 1..n {
            if r.rust[k].rain_rate <= 1e-8 {
                continue;
            }
            let w = r.rust[k - 1].soil_storage;
            if w > fc {
                free += 1;
            }
            if w.min(fc) / fc <= 0.5 - a {
                lo += 1;
            } else {
                hi += 1;
            }
        }
        eprintln!("xaj a={a}: 2a {lo}, 2b {hi}, free water {free} rainy steps");
        assert!(lo > 0 && hi > 0 && free > 0, "a={a}: branches 2a {lo}, 2b {hi}, free {free}");
        assert!(r.rust.iter().any(|o| o.infiltration_excess > 0.0));
    }
}

#[test]
fn xaj_tiny_rain_is_dropped() {
    // Water input below 1e-8 m per step returns zero runoff and zero infiltration in C, so that water
    // leaves the mass balance. The port does the same.
    let n = 200;
    let q: Vec<f64> = (0..n).map(|i| if i % 3 == 0 { 0.5e-8 / 3600.0 } else { 0.0 }).collect();
    let e = vec![0.0; n];
    let t = xaj_ini(-0.2, 0.2, 0.2, 0.0, &[("soil_storage", "0.5[m/m]")]);
    let r = diff_run("xaj_tiny", &t, &[], &q, &e);
    assert!(r.rust.iter().any(|o| o.rain_rate > 0.0 && o.infiltration_excess == 0.0));
    let res = r.model.residuals();
    assert!(res[0] > 0.0, "the dropped water should show as a global residual: {res:?}");
}

#[test]
fn xaj_urban_fraction() {
    // urban_decimal_fraction > 0: impervious runoff (95% of the urban share) goes to excess and is
    // also subtracted before infiltration, so excess + infiltration < water input (C's arithmetic).
    let n = 3000;
    let mut rng = Rng(103);
    let (q, e) = forcing(&mut rng, n, 25.0, true);
    let r = diff_run("xaj_urban", &xaj_ini(0.1, 0.5, 0.5, 0.3, &[]), &[], &q, &e);
    assert!(r.rust.iter().any(|o| o.infiltration_excess > 0.0));
    // urban > ~0.53: infiltration = water - R - 2 x impervious < 0, the soil is drained below zero and
    // the next pow() of a negative W/Wmax gives NaN, in C and in the port alike
    let t = xaj_ini(0.25, 0.64, 0.85, 0.6, &[("soil_storage", "0.05[m/m]")]);
    let r = diff_run("xaj_urban_06", &t, &[], &q, &e);
    assert!(r.rust.iter().any(|o| o.soil_storage < 0.0), "negative soil not reached");
}

#[test]
fn xaj_no_free_water_capacity() {
    // Field capacity at or above the soil maximum (max_free_water_m <= 0): all water runs off.
    let n = 1000;
    let mut rng = Rng(107);
    let (q, e) = forcing(&mut rng, n, 20.0, false);
    let params = [("b", 2.0), ("satpsi", 0.955), ("alpha_fc", 0.05)];
    let r = diff_run("xaj_no_free", &xaj_ini(-0.2, 0.2, 0.2, 0.0, &[]), &params, &q, &e);
    assert!(r.model.soil_threshold() >= r.model.soil_max(), "scenario not reached");
    assert!(r.rust.iter().any(|o| o.rain_rate > 1e-6 && o.infiltration_excess > 0.0));
}

#[test]
fn xaj_set_value_overrides_ini() {
    // a/b/x set through BMI set_value (the calibration path) override the .ini values; refkdt is
    // Schaake-only and changes nothing.
    let n = 3000;
    let mut rng = Rng(109);
    let (q, e) = forcing(&mut rng, n, 30.0, true);
    let t = xaj_ini(-0.2, 0.2, 0.2, 0.0, &[("soil_storage", "0.4[m/m]")]);
    let set = [
        ("a_Xinanjiang_inflection_point_parameter", 0.35),
        ("b_Xinanjiang_shape_parameter", 0.9),
        ("x_Xinanjiang_shape_parameter", 0.05),
    ];
    let r1 = diff_run("xaj_set", &t, &set, &q, &e);
    let r0 = diff_run("xaj_noset", &t, &[], &q, &e);
    assert!(r1.rust.iter().zip(&r0.rust).any(|(a, b)| a.q_out != b.q_out), "set_value had no effect");
    let r2 = diff_run("xaj_refkdt", &t, &[("refkdt", 0.1)], &q, &e);
    assert!(r2.rust.iter().zip(&r0.rust).all(|(a, b)| a == b), "refkdt changed Xinanjiang output");
}

#[test]
fn xaj_fuzz_random_configs_and_storms() {
    // 300 random Xinanjiang catchments: CFE parameters over the stage-2 ranges, a/b/x over the pilot
    // ranges (a [-0.49, 0.49], b and x [0.01, 1]) and beyond (b, x up to 2), urban fraction 0 in
    // two thirds of the cases, random initial states, storms up to 150 mm/h, dew.
    let mut rng = Rng(20261205);
    let mut quirk_cases = 0;
    let mut mb_checked = 0;
    let mut capped_cases = 0;
    let mut nan_urban = 0;
    for case in 0..300 {
        let urban = if rng.u() < 0.67 { 0.0 } else { rng.range(0.0, 0.6) };
        let t = xaj_ini(
            rng.range(-0.49, 0.49),
            rng.range(0.01, 1.0),
            rng.range(0.01, 1.0),
            urban,
            &[
                ("soil_storage", &format!("{:?}[m/m]", rng.range(0.0, 1.0))),
                ("gw_storage", &format!("{:?}[m/m]", rng.range(0.0, 1.0))),
                ("max_gw_storage", &format!("{:?}[m]", rng.range(0.01, 0.3))),
                ("soil_params.expon", &format!("{:?}[]", rng.range(0.5, 3.0))),
                ("soil_params.depth", &format!("{:?}[m]", rng.range(1.0, 3.0))),
            ],
        );
        let mut params = vec![
            ("b", rng.range(2.0, 15.0)),
            ("satpsi", rng.range(0.03, 0.955)),
            ("satdk", rng.log_range(1e-7, 7.26e-4)),
            ("maxsmc", rng.range(0.16, 0.59)),
            ("slope", rng.range(0.0, 1.0)),
            ("max_gw_storage", rng.range(0.01, 0.25)),
            ("expon", rng.range(1.0, 8.0)),
            ("Cgw", rng.log_range(1.8e-6, 1.8e-3)),
            ("Klf", rng.range(0.0, 1.0)),
            ("Kn", rng.range(0.0, 1.0)),
            ("wltsmc", rng.range(0.01, 0.138)),
            ("alpha_fc", rng.range(0.1, 0.5)),
        ];
        if case % 2 == 0 {
            // calibrated a/b/x through set_value; half the time beyond the pilot ranges for b and x
            let hi = if case % 4 == 0 { 2.0 } else { 1.0 };
            params.push(("a_Xinanjiang_inflection_point_parameter", rng.range(-0.49, 0.49)));
            params.push(("b_Xinanjiang_shape_parameter", rng.range(0.01, hi)));
            params.push(("x_Xinanjiang_shape_parameter", rng.range(0.01, hi)));
        }
        let (q, e) = forcing(&mut rng, 3000, 150.0, true);
        let r = diff_run(&format!("xaj_fuzz_{case:03}"), &t, &params, &q, &e);
        // with urban 0 the outputs stay finite; with a large urban fraction C's double subtraction of
        // the impervious runoff can drive the soil negative and then NaN (xaj_urban_fraction), which
        // the port reproduces bit for bit above
        if urban == 0.0 {
            assert!(r.rust.iter().all(|o| o.q_out.is_finite()), "case {case}: non-finite output");
        } else if r.rust.iter().any(|o| !o.q_out.is_finite()) {
            nan_urban += 1;
        }
        let cfg = CfeConfig::parse(&t).unwrap();
        if cfg.gw_storage_init_m > params[5].1 {
            quirk_cases += 1;
            continue;
        }
        if urban > 0.0 {
            continue; // impervious runoff leaves the balance by C's arithmetic (xaj_urban_fraction)
        }
        // Unlike Schaake, Xinanjiang can infiltrate more than the soil deficit, which reaches C's
        // cfe.c:161 cap, and that creates water (xaj_infil_cap_creates_water). Without it the mass
        // balance closes, except for inputs under 1e-8 m that Xinanjiang drops: bound those by the
        // steps whose input could fall under 1e-8 m after ET from rain.
        let k = r.model.counters;
        if k.soil_infil_capped + k.soil_perc_deficit > 0 {
            capped_cases += 1;
            continue;
        }
        let n_tiny = r.rust.iter().filter(|o| o.rain_rate > 0.0 && o.rain_rate < 1e-8 + o.potential_et.max(0.0)).count();
        let res = r.model.residuals();
        let scale = r.model.massbal.volin + r.model.massbal.volstart;
        assert!(
            res[0].abs() <= 1e-12 * scale + 1e-8 * n_tiny as f64,
            "case {case}: residuals {res:?}, {n_tiny} tiny-input steps"
        );
        mb_checked += 1;
    }
    eprintln!(
        "xaj fuzz: 300 cases bit-identical to C; {quirk_cases} GW-quirk starts; {capped_cases} reached the cfe.c:161 cap; \
         mass balance closed on the other {mb_checked}; {nan_urban} urban cases went NaN (as in C)"
    );
    assert!(capped_cases > 0 && mb_checked > 0);
}

#[test]
fn xaj_infil_cap_creates_water() {
    // C (cfe.c:161) caps infiltration at the soil deficit, sets the soil to its maximum, and then
    // cfe.c:202 adds the capped infiltration (= the old deficit) again: the soil ends at max + deficit.
    // Schaake can't infiltrate more than the deficit from a valid start; Xinanjiang can, on a nearly
    // full soil (S/Smax near 1) under heavy rain with x < 1. One step, no PET, no drainage, shows it:
    // the water created is exactly the deficit before the step.
    let t = xaj_ini(0.0, 0.5, 0.1, 0.0, &[("soil_storage", "0.98[m/m]")]);
    let q = [50.0 * MM_H];
    let e = [0.0];
    let r = diff_run("xaj_cap", &t, &[("slope", 0.0), ("Klf", 0.0)], &q, &e);
    let m = &r.model;
    assert_eq!(m.counters.soil_infil_capped, 1, "cap not reached");
    let deficit0 = m.soil_max() - 0.98 * m.soil_max();
    let o = &r.rust[0];
    assert!(o.soil_storage > m.soil_max(), "soil should end above its maximum");
    assert!((o.soil_storage - (m.soil_max() + deficit0)).abs() < 1e-15);
    let created = -m.residuals()[0];
    assert!((created - deficit0).abs() < 1e-15, "created {created:e} vs deficit {deficit0:e}");
}
