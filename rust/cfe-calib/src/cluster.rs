//! `cfe-calib cluster`: grouped calibration of the surface part of the target (X1.7, D1.6).
//!
//! Parameters stay per catchment. The objective of one cluster mixes the usual per-catchment term
//! with a grouped one, weighted by the cluster's lambda:
//!
//!   J = (1 - lambda) * mean_i f_i + lambda * (0.5 * mean_i B_i + 0.5 * S)
//!
//! or, with per-member weights lambda_i (`--member-lambdas`, cat_id,lambda; members not listed
//! take the cluster's lambda):
//!
//!   J = mean_i [(1 - lambda_i) * f_i + 0.5 * lambda_i * B_i] + 0.5 * mean_i(lambda_i) * S
//!
//! which is the first form when every lambda_i equals lambda.
//!
//! - f_i: the run's objective on catchment i's total flow (Q_OUT vs qSfcLatRunoff + qBucket),
//!   flow metric + volume band + ET band, as `calibrate`;
//! - B_i: the same on CFE's groundwater flux (DEEP_GW_TO_CHANNEL_FLUX) vs NWM qBucket, with the ET band;
//! - S: the flow metric + volume band on the cluster's summed surface flow (GIUH + Nash lateral)
//!   vs its summed qSfcLatRunoff.
//!
//! lambda = 0 is per-catchment calibration (arm c); 1 is clusters (arm a). Search: DDS per catchment,
//! round-robin inside the cluster (each iteration perturbs one member at a time, accepted when J
//! improves), so every catchment gets the same number of evaluations as in `calibrate`.
//! Normalized errors use max(mean obs, 1% of the mean total target) as the denominator, so a part
//! that is ~0 in NWM doesn't blow up.
//!
//! Inputs: the bundle, `components.f64` and `groups.csv` from scripts/surface_groups.py, and a CSV of
//! lambda per cluster (group, lambda). Writes best_params.csv, scores_<window>.csv (per catchment)
//! and groups_<window>.csv (per cluster, plus the basin sum as group "basin") for the calibration
//! window and the held-out window.

use crate::bundle::Bundle;
use crate::dds::{self, Rng};
use crate::flowmetric::{self, FlowMetric, Metric};
use crate::objective::{kge_et, Objective};
use crate::run::py_float;
use crate::space::ParamSpace;
use crate::{objective_from_run, read_config};
use cfe_core::{Cfe, Options, Params};
use rayon::prelude::*;
use std::collections::BTreeMap;
use std::fmt::Write as _;
use std::fs;
use std::path::PathBuf;
use std::time::Instant;

pub struct ClusterArgs {
    pub config: PathBuf,
    pub bundle: PathBuf,
    pub inputs: PathBuf,
    pub lambdas: PathBuf,
    pub member_lambdas: Option<PathBuf>,
    pub out: PathBuf,
    pub iterations: Option<usize>,
    pub seed: Option<u64>,
    /// held-out window to score after calibrating (None: calibration window only)
    pub heldout: Option<(String, String)>,
    pub repo: PathBuf,
}

/// Observation side of one catchment over a window.
struct Obs {
    tot: Vec<f64>,
    bkt: Vec<f64>,
    sfc: Vec<f64>,
    d_tot: f64,
    d_bkt: f64,
    et_obs_mm: f64,
}

/// Simulated side of one catchment over a window.
#[derive(Clone)]
struct Sim {
    tot: Vec<f64>,
    bkt: Vec<f64>,
    sfc: Vec<f64>,
    et_mm: f64,
}

struct Ctx<'a> {
    b: &'a Bundle,
    comp: &'a [f64],
    flow: FlowMetric,
    objective: Objective,
    opt: Options,
}

impl Ctx<'_> {
    fn obs(&self, i: usize, k0: usize, k1: usize) -> Obs {
        let n = self.b.n_steps;
        let c = &self.b.catchments[i];
        let sfc = self.comp[(i * 2) * n + k0..=(i * 2) * n + k1].to_vec();
        let bkt = self.comp[(i * 2 + 1) * n + k0..=(i * 2 + 1) * n + k1].to_vec();
        let tot = c.obs[k0..=k1].to_vec();
        let m = |x: &[f64]| x.iter().sum::<f64>() / x.len() as f64;
        let floor = 0.01 * m(&tot);
        let et_obs_mm = if (k0, k1) == (self.b.k0, self.b.k1) { c.et_obs_mm } else { c.et_nwm[k0 + 1..=k1].iter().sum() };
        Obs { d_tot: m(&tot).max(floor), d_bkt: m(&bkt).max(floor), tot, bkt, sfc, et_obs_mm }
    }

    fn simulate(&self, i: usize, p: &Params, k0: usize, k1: usize, model: &mut Cfe) -> Sim {
        let c = &self.b.catchments[i];
        model.reset(&c.cfg, p, self.opt);
        let f = c.area_km2 * 1e6 / 3600.0;
        let n = k1 - k0 + 1;
        let mut s = Sim { tot: Vec::with_capacity(n), bkt: Vec::with_capacity(n), sfc: Vec::with_capacity(n), et_mm: 0.0 };
        for k in 0..=k1 {
            let o = model.step(c.qinsur[k], c.evapotrans[k]);
            if k >= k0 {
                s.tot.push(o.q_out * f);
                s.bkt.push(o.deep_gw_to_channel_flux * f);
                s.sfc.push((o.direct_runoff + o.nash_lateral_runoff) * f);
                if k > k0 {
                    s.et_mm += o.actual_et * 1000.0;
                }
            }
        }
        s
    }

    /// Flow term (metric + volume band) of sim vs obs with normalizer d.
    fn flow_term(&self, s: &[f64], o: &[f64], d: f64) -> f64 {
        let n = o.len() as f64;
        let v = match self.flow.metric {
            Metric::Nmae => 1.0 - s.iter().zip(o).map(|(a, b)| (a - b).abs()).sum::<f64>() / n / d,
            m => flowmetric::metric(m, s, o, None),
        };
        let v = if v.is_finite() { v } else { f64::NEG_INFINITY };
        if self.flow.vol_weight > 0.0 {
            let ratio = s.iter().sum::<f64>() / n / d.max(o.iter().sum::<f64>() / n);
            kge_et(v, ratio, self.flow.vol_weight, self.flow.vol_tolerance)
        } else {
            v
        }
    }

    fn with_et(&self, flow: f64, et_ratio: f64) -> f64 {
        match self.objective {
            Objective::Kge => flow,
            Objective::KgeEt { weight, tolerance, .. } => kge_et(flow, et_ratio, weight, tolerance),
        }
    }

    /// (f_i, B_i, ET ratio)
    fn terms(&self, s: &Sim, o: &Obs) -> (f64, f64, f64) {
        let er = s.et_mm / o.et_obs_mm;
        (self.with_et(self.flow_term(&s.tot, &o.tot, o.d_tot), er), self.with_et(self.flow_term(&s.bkt, &o.bkt, o.d_bkt), er), er)
    }
}

fn sum_into(acc: &mut [f64], x: &[f64], sign: f64) {
    for (a, v) in acc.iter_mut().zip(x) {
        *a += sign * v;
    }
}

fn kge(s: &[f64], o: &[f64]) -> f64 {
    flowmetric::metric(Metric::Kge, s, o, None)
}

pub fn cluster(a: ClusterArgs) -> Result<(), String> {
    let t0 = Instant::now();
    let cfg = read_config(&a.config)?;
    let rc = cfg.get("run").ok_or("config has no [run]")?;
    let x = |k: &str| rc.get(k).and_then(|v| v.as_float().or(v.as_integer().map(|i| i as f64)));
    let objective = objective_from_run(rc)?;
    let flow = FlowMetric::from_run(rc)?;
    if flow.step_hours != 1 || flow.weight > 0.0 || flow.split_wy {
        return Err("cluster supports flow_metric and the volume band only (hourly, no transform, no split_wy)".into());
    }
    let space = ParamSpace::from_toml(cfg.get("params").ok_or("config has no [params]")?)?;
    let n_iter = a.iterations.or(x("iterations").map(|v| v as usize)).ok_or("no iterations")?;
    let seed = a.seed.or(x("seed").map(|v| v as u64)).unwrap_or(1);
    let dds_r = x("dds_r").unwrap_or(0.2);
    let b = Bundle::load(&a.bundle)?;
    let n = b.n_steps;
    let nc = b.catchments.len();
    let comp_raw = fs::read(a.inputs.join("components.f64")).map_err(|e| format!("components.f64: {e}"))?;
    if comp_raw.len() != nc * 2 * n * 8 {
        return Err(format!("components.f64 has {} bytes, expected {}", comp_raw.len(), nc * 2 * n * 8));
    }
    let comp: Vec<f64> = comp_raw.chunks_exact(8).map(|c| f64::from_le_bytes(c.try_into().unwrap())).collect();

    // groups.csv: cat_id, group, ...; lambdas: group, lambda
    let read = |p: &PathBuf| -> Result<Vec<Vec<String>>, String> {
        let t = fs::read_to_string(p).map_err(|e| format!("{}: {e}", p.display()))?;
        Ok(t.lines().skip(1).filter(|l| !l.is_empty()).map(|l| l.split(',').map(String::from).collect()).collect())
    };
    let mut groups: BTreeMap<String, Vec<usize>> = BTreeMap::new();
    for r in read(&a.inputs.join("groups.csv"))? {
        // catchments left out of the bundle (no NWM target) are skipped
        if let Some(i) = b.index_of(&r[0]) {
            groups.entry(r[1].clone()).or_default().push(i);
        }
    }
    let lam: BTreeMap<String, f64> =
        read(&a.lambdas)?.into_iter().map(|r| Ok((r[0].clone(), r[1].parse::<f64>().map_err(|e| e.to_string())?))).collect::<Result<_, String>>()?;
    let mlam: BTreeMap<String, f64> = match &a.member_lambdas {
        None => BTreeMap::new(),
        Some(p) => read(p)?.into_iter().map(|r| Ok((r[0].clone(), r[1].parse::<f64>().map_err(|e| e.to_string())?))).collect::<Result<_, String>>()?,
    };
    let s_ = |k: &str| rc.get(k).and_then(|v| v.as_str());
    if s_("fixed_params") != b.fixed_params.as_deref() {
        return Err(format!("config fixed_params {:?} != the bundle's {:?}", s_("fixed_params"), b.fixed_params));
    }
    let (fixed, fixed_cols) = match s_("fixed_params") {
        Some(p) => crate::run::load_fixed(&a.repo.join(p), &space.columns)?,
        None => (BTreeMap::new(), vec![]),
    };
    let mut base: Vec<Params> = Vec::with_capacity(nc);
    for c in &b.catchments {
        let mut p = Params::from_config(&c.cfg);
        for (k, v) in &b.template_cfe_params {
            p.set_param(crate::space::param_for_key(k)?, *v);
        }
        for (col, v) in fixed.get(&c.id).into_iter().flatten() {
            if let Some(k) = col.strip_prefix("CFE.") {
                p.set_param(crate::space::param_for_key(k)?, *v);
            }
        }
        base.push(p);
    }
    let in_groups: usize = groups.values().map(|m| m.len()).sum();
    if in_groups != nc {
        return Err(format!("groups.csv covers {in_groups} of the bundle's {nc} catchments"));
    }
    let opt = Options::default();
    let ctx = Ctx { b: &b, comp: &comp, flow, objective, opt };
    let held = match &a.heldout {
        Some((h0, h1)) => Some((b.step_of(h0)?, b.step_of(h1)?)),
        None => None,
    };
    let dim = space.dim();
    // (group, members, lambda per member)
    let glist: Vec<(String, Vec<usize>, Vec<f64>)> = groups.into_iter().map(|(g, m)| {
        let l = *lam.get(&g).unwrap_or(&0.0);
        let ls = m.iter().map(|&i| *mlam.get(&b.catchments[i].id).unwrap_or(&l)).collect();
        (g, m, ls)
    }).collect();

    // ---- calibrate each cluster (clusters in parallel)
    let best: Vec<(usize, Vec<f64>, f64)> = glist
        .par_iter()
        .flat_map_iter(|(_, mem, lam)| {
            let (k0, k1) = (b.k0, b.k1);
            let m = mem.len();
            let obs: Vec<Obs> = mem.iter().map(|&i| ctx.obs(i, k0, k1)).collect();
            let mut sfc_obs = vec![0.0; k1 - k0 + 1];
            for o in &obs {
                sum_into(&mut sfc_obs, &o.sfc, 1.0);
            }
            let d_s = (sfc_obs.iter().sum::<f64>() / sfc_obs.len() as f64)
                .max(0.01 * obs.iter().map(|o| o.d_tot).sum::<f64>());
            let mut rng: Vec<Rng> = mem.iter().map(|&i| Rng::for_catchment(seed, &b.catchments[i].id)).collect();
            let mut params: Vec<Params> = mem.iter().map(|&i| base[i]).collect();
            let init_v: Vec<Vec<f64>> = params.iter().map(|p| (0..dim).map(|j| p.get_param(space.params[j])).collect()).collect();
            let mut best_u: Vec<Vec<f64>> = init_v.iter().map(|v| (0..dim).map(|j| space.to_unit(j, v[j])).collect()).collect();
            let mut best_v = init_v.clone();
            let mut model = Cfe::new(&b.catchments[mem[0]].cfg, &params[0], opt);
            let mut sims: Vec<Sim> = (0..m).map(|q| ctx.simulate(mem[q], &params[q], k0, k1, &mut model)).collect();
            let mut tb: Vec<(f64, f64)> = (0..m).map(|q| { let (f, bb, _) = ctx.terms(&sims[q], &obs[q]); (f, bb) }).collect();
            let mut sfc_sum = vec![0.0; k1 - k0 + 1];
            for s in &sims {
                sum_into(&mut sfc_sum, &s.sfc, 1.0);
            }
            let lam_mean = lam.iter().sum::<f64>() / m as f64;
            let grouped = lam_mean > 0.0;
            // a term that isn't finite comes from a zero target (normalizer 0): nothing to fit, so it counts
            // as a constant 0; otherwise one such member pins the cluster's J at -inf (or NaN via 0 * -inf)
            // and the search never accepts a candidate for any member
            let fin = |x: f64| if x.is_finite() { x } else { 0.0 };
            let jf = |tb: &[(f64, f64)], s_term: f64| -> f64 {
                if !grouped {
                    return tb.iter().map(|t| fin(t.0)).sum::<f64>() / m as f64;
                }
                let mi = tb.iter().zip(lam.iter()).map(|(t, l)| (1.0 - l) * fin(t.0) + 0.5 * l * fin(t.1)).sum::<f64>() / m as f64;
                mi + 0.5 * lam_mean * fin(s_term)
            };
            let s_term = |sum: &[f64]| if !grouped { 0.0 } else { ctx.flow_term(sum, &sfc_obs, d_s) };
            let mut j_best = jf(&tb, s_term(&sfc_sum));
            let mut cand_u = vec![0.0; dim];
            let mut trial = vec![0.0; k1 - k0 + 1];
            for it in 1..=n_iter {
                for q in 0..m {
                    dds::candidate(&best_u[q], it, n_iter, dds_r, &mut rng[q], &mut cand_u);
                    let mut p = params[q];
                    for j in 0..dim {
                        p.set_param(space.params[j], space.from_unit(j, cand_u[j]));
                    }
                    let s = ctx.simulate(mem[q], &p, k0, k1, &mut model);
                    let (f, bb, _) = ctx.terms(&s, &obs[q]);
                    let old = tb[q];
                    tb[q] = (f, bb);
                    let st = if !grouped {
                        0.0
                    } else {
                        trial.copy_from_slice(&sfc_sum);
                        sum_into(&mut trial, &sims[q].sfc, -1.0);
                        sum_into(&mut trial, &s.sfc, 1.0);
                        s_term(&trial)
                    };
                    let j_new = jf(&tb, st);
                    if j_new > j_best {
                        j_best = j_new;
                        if grouped {
                            std::mem::swap(&mut sfc_sum, &mut trial);
                        }
                        best_u[q].copy_from_slice(&cand_u);
                        for j in 0..dim {
                            best_v[q][j] = space.from_unit(j, cand_u[j]);
                        }
                        params[q] = p;
                        sims[q] = s;
                    } else {
                        tb[q] = old;
                    }
                }
            }
            mem.iter().copied().zip(best_v).map(|(i, v)| (i, v, j_best)).collect::<Vec<_>>()
        })
        .collect();
    let mut best_by: Vec<Vec<f64>> = vec![vec![]; nc];
    let mut j_by: Vec<f64> = vec![f64::NAN; nc];
    for (i, v, j) in best {
        best_by[i] = v;
        j_by[i] = j;
    }

    fs::create_dir_all(&a.out).map_err(|e| e.to_string())?;
    let gname: BTreeMap<usize, (&String, f64)> =
        glist.iter().flat_map(|(g, mem, ls)| mem.iter().zip(ls.iter()).map(move |(&i, &l)| (i, (g, l)))).collect();
    let mut csv = String::from("cat_id,group,lambda");
    for c in &space.columns {
        write!(csv, ",{c}").unwrap();
    }
    csv.push('\n');
    for i in 0..nc {
        let (g, l) = gname[&i];
        write!(csv, "{},{g},{l}", b.catchments[i].id).unwrap();
        for v in &best_by[i] {
            write!(csv, ",{}", py_float(*v)).unwrap();
        }
        csv.push('\n');
    }
    fs::write(a.out.join("members.csv"), csv).map_err(|e| e.to_string())?;
    let mut oc = String::from("group,lambda_mean,objective\n");
    for (g, mem, ls) in &glist {
        writeln!(oc, "{g},{},{}", py_float(ls.iter().sum::<f64>() / ls.len() as f64), py_float(j_by[mem[0]])).unwrap();
    }
    fs::write(a.out.join("cluster_objective.csv"), oc).map_err(|e| e.to_string())?;

    // ---- score both windows
    let mut windows = vec![("cal", b.k0, b.k1)];
    if let Some((h0, h1)) = held {
        windows.push(("heldout", h0, h1));
    }
    let mut f_cal: Vec<f64> = vec![f64::NAN; nc];
    for (label, k0, k1) in windows {
        let per: Vec<(Obs, Sim)> = (0..nc)
            .into_par_iter()
            .map(|i| {
                let mut p = base[i];
                for j in 0..dim {
                    p.set_param(space.params[j], best_by[i][j]);
                }
                let mut model = Cfe::new(&b.catchments[i].cfg, &p, opt);
                (ctx.obs(i, k0, k1), ctx.simulate(i, &p, k0, k1, &mut model))
            })
            .collect();
        let mut c = String::from("cat_id,group,lambda,nmae_total,kge_total,vol_total,nmae_bkt,nmae_sfc,et_ratio,f_term,b_term\n");
        for i in 0..nc {
            let (o, s) = &per[i];
            let (g, l) = gname[&i];
            let (f, bb, er) = ctx.terms(s, o);
            if label == "cal" {
                f_cal[i] = f;
            }
            let nm = |s: &[f64], o: &[f64], d: f64| s.iter().zip(o).map(|(a, b)| (a - b).abs()).sum::<f64>() / o.len() as f64 / d;
            let d_s = (o.sfc.iter().sum::<f64>() / o.sfc.len() as f64).max(0.01 * o.d_tot);
            let vol = s.tot.iter().sum::<f64>() / o.tot.iter().sum::<f64>();
            writeln!(c, "{},{g},{l},{},{},{},{},{},{},{},{}", b.catchments[i].id, py_float(nm(&s.tot, &o.tot, o.d_tot)), py_float(kge(&s.tot, &o.tot)),
                py_float(vol), py_float(nm(&s.bkt, &o.bkt, o.d_bkt)), py_float(nm(&s.sfc, &o.sfc, d_s)), py_float(er), py_float(f), py_float(bb)).unwrap();
        }
        fs::write(a.out.join(format!("scores_{label}.csv")), c).map_err(|e| e.to_string())?;
        let mut gc = String::from("group,lambda,n,nmae_total,kge_total,vol_total,nmae_sfc,kge_sfc\n");
        let len = k1 - k0 + 1;
        let mut all: Vec<usize> = (0..nc).collect();
        let mut rows: Vec<(String, f64, Vec<usize>)> =
            glist.iter().map(|(g, mem, ls)| (g.clone(), ls.iter().sum::<f64>() / ls.len() as f64, mem.clone())).collect();
        rows.push(("basin".into(), f64::NAN, std::mem::take(&mut all)));
        for (g, l, mem) in rows {
            let (mut so, mut ss, mut fo, mut fs_) = (vec![0.0; len], vec![0.0; len], vec![0.0; len], vec![0.0; len]);
            for &i in &mem {
                sum_into(&mut so, &per[i].0.tot, 1.0);
                sum_into(&mut ss, &per[i].1.tot, 1.0);
                sum_into(&mut fo, &per[i].0.sfc, 1.0);
                sum_into(&mut fs_, &per[i].1.sfc, 1.0);
            }
            let mo = so.iter().sum::<f64>() / len as f64;
            let nm = |s: &[f64], o: &[f64], d: f64| s.iter().zip(o).map(|(a, b)| (a - b).abs()).sum::<f64>() / len as f64 / d;
            let d_s = (fo.iter().sum::<f64>() / len as f64).max(0.01 * mo);
            writeln!(gc, "{g},{},{},{},{},{},{},{}", py_float(l), mem.len(), py_float(nm(&ss, &so, mo)), py_float(kge(&ss, &so)),
                py_float(ss.iter().sum::<f64>() / so.iter().sum::<f64>()), py_float(nm(&fs_, &fo, d_s)), py_float(kge(&fs_, &fo))).unwrap();
        }
        fs::write(a.out.join(format!("groups_{label}.csv")), gc).map_err(|e| e.to_string())?;
    }
    // best_params.csv in `calibrate`'s format (kge = the catchment's own objective f_i over the
    // calibration window, the fixed_params columns appended), so evaluate and reports work unchanged
    let mut s = String::from("cat_id,kge");
    for c in space.columns.iter().chain(&fixed_cols) {
        write!(s, ",{c}").unwrap();
    }
    s.push('\n');
    for i in 0..nc {
        let id = &b.catchments[i].id;
        write!(s, "{id},{}", py_float(f_cal[i])).unwrap();
        for v in &best_by[i] {
            write!(s, ",{}", py_float(*v)).unwrap();
        }
        let fx = fixed.get(id);
        for col in &fixed_cols {
            let v = fx.and_then(|v| v.iter().find(|(c, _)| c == col)).map(|(_, x)| *x).unwrap_or(f64::NAN);
            write!(s, ",{}", py_float(v)).unwrap();
        }
        s.push('\n');
    }
    fs::write(a.out.join("best_params.csv"), s).map_err(|e| e.to_string())?;
    println!("cluster {}: {} catchments, {} clusters, {n_iter} its, seed {seed}: {:.1} s", a.out.display(), nc, glist.len(), t0.elapsed().as_secs_f64());
    Ok(())
}
