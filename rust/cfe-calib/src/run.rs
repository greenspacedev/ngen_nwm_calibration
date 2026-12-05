//! `cfe-calib calibrate`: per-catchment DDS (or `[run].optimizer`: nsga2, nsga2_mo, padds, sa, dds_r; see optim.rs) over a bundle, driven by a calibrate.py TOML config,
//! writing calibrate.py's run files so evaluate.py and the summary scripts work unchanged.
//!
//! runs/<name>/
//!     config.toml            copy of the config
//!     history.csv            one row per (iteration, catchment), iteration-major, same columns
//!     best_params.csv        best values per catchment (+ the fixed_params columns, like calibrate.py)
//!     best_realization.json  realization with every catchment's best parameters
//!     run.log                settings, warnings, per-block timing, summary
//!     checkpoint/            finished catchment blocks (binary); --resume skips them (not written
//!                            with --no-checkpoint)
//!     (best_realization.json is skipped with --no-realization, e.g. when the basin folder is elsewhere)
//!     sa_stats.csv           optimizer = "sa" only: T0, moves, accepted worse / better moves per catchment
//!
//! Differences from calibrate.py, on purpose:
//! - each catchment runs its own DDS loop to completion (no lockstep); same algorithm, different
//!   random stream (see dds.rs);
//! - Noah is not run: its outputs come from the bundle, made with the config's fixed_params.

use crate::bundle::Bundle;
use crate::dds::{self, Rng};
use crate::optim::{self, Optimizer};
use crate::objective::{EtScope, Objective, Prepared, Scorer};
use crate::space::{param_for_key, ParamSpace};
use crate::{objective_from_run, read_config};
use cfe_core::{Cfe, Options, Param, Params};
use rayon::prelude::*;
use std::collections::BTreeMap;
use std::fmt::Write as _;
use std::fs;
use std::io::Write as _;
use std::path::{Path, PathBuf};
use std::time::Instant;

pub struct RunArgs {
    pub config: PathBuf,
    pub bundle: PathBuf,
    pub name: Option<String>,
    pub out_root: PathBuf,
    pub repo: PathBuf,
    pub iterations: Option<usize>,
    pub seed: Option<u64>,
    pub resume: bool,
    pub fix_gw_init: bool,
    pub block: usize,
    /// only these catchments of the bundle (CSV with cat_id, or one id per line)
    pub cats: Option<PathBuf>,
    /// write checkpoint blocks (false: no resume, no disk copy of the history rows)
    pub checkpoint: bool,
    /// write best_realization.json (needs the basin's template realization)
    pub realization: bool,
}

/// Python `repr`-like float text (round-trips exactly; pandas reads it back to the same value);
/// NaN is written empty, as pandas `to_csv` does.
pub fn py_float(v: f64) -> String {
    if v.is_nan() {
        return String::new();
    }
    if v.is_infinite() {
        return if v > 0.0 { "inf".into() } else { "-inf".into() };
    }
    let a = v.abs();
    if v == 0.0 || (1e-4..1e16).contains(&a) {
        let s = format!("{v}");
        if s.contains('.') { s } else { s + ".0" }
    } else {
        // Rust "1.8e-6" -> Python "1.8e-06"
        let s = format!("{v:e}");
        let (m, e) = s.split_once('e').unwrap();
        let (sign, digits) = if let Some(d) = e.strip_prefix('-') { ("-", d) } else { ("+", e) };
        format!("{m}e{sign}{digits:0>2}")
    }
}

/// Per-catchment results: history rows (row-major: score, best, extras..., params...), best.
struct CatResult {
    best_v: Vec<f64>,
    best_f: f64,
    rows: Vec<f64>,
    /// multi-objective runs: the final front, (flow KGE, ET ratio, scalar score, values)
    front: Vec<(f64, f64, f64, Vec<f64>)>,
    /// simulated annealing runs: what the walk did
    sa: Option<optim::SaStats>,
}

fn read_csv(path: &Path) -> Result<(Vec<String>, Vec<Vec<String>>), String> {
    let t = fs::read_to_string(path).map_err(|e| format!("{}: {e}", path.display()))?;
    let mut lines = t.lines();
    let header = lines.next().ok_or("empty csv")?.split(',').map(String::from).collect();
    let rows = lines.filter(|l| !l.is_empty()).map(|l| l.split(',').map(String::from).collect()).collect();
    Ok((header, rows))
}

/// `load_fixed`: {cat: [(column, value)]} for dotted columns not calibrated, blanks skipped;
/// also the column order of first appearance.
pub(crate) fn load_fixed(path: &Path, skip: &[String]) -> Result<(BTreeMap<String, Vec<(String, f64)>>, Vec<String>), String> {
    let (h, rows) = read_csv(path)?;
    let ci = h.iter().position(|c| c == "cat_id").ok_or("fixed_params: no cat_id")?;
    let cols: Vec<usize> = (0..h.len()).filter(|&i| h[i].contains('.') && !skip.contains(&h[i])).collect();
    let mut out = BTreeMap::new();
    for r in rows {
        let mut v = Vec::new();
        for &i in &cols {
            if let Some(x) = r.get(i).filter(|s| !s.is_empty()).map(|s| s.parse::<f64>()) {
                let x = x.map_err(|e| format!("fixed_params {}: {e}", h[i]))?;
                if x.is_finite() {
                    v.push((h[i].clone(), x));
                }
            }
        }
        out.insert(r[ci].clone(), v);
    }
    Ok((out, cols.iter().map(|&i| h[i].clone()).collect()))
}

pub fn calibrate(a: RunArgs) -> Result<(), String> {
    let t_start = Instant::now();
    let cfg = read_config(&a.config)?;
    let rc = cfg.get("run").ok_or("config has no [run]")?;
    let s = |k: &str| rc.get(k).and_then(|v| v.as_str());
    let x = |k: &str| rc.get(k).and_then(|v| v.as_float().or(v.as_integer().map(|i| i as f64)));
    if rc.get("select_metrics").is_some() {
        return Err("select_metrics/select_query configs are not supported yet (phase 4)".into());
    }
    let objective = objective_from_run(rc)?;
    let flow = crate::flowmetric::FlowMetric::from_run(rc)?;
    // optional penalty toward the uncalibrated (hydrofabric / template / fixed) values, in the unit
    // cube: score - prior_weight * RMS(u - u_prior). 0 = off (bit-identical). Experiment code.
    let prior_weight = x("prior_weight").unwrap_or(0.0);
    if !(prior_weight >= 0.0) {
        return Err(format!("prior_weight {prior_weight} must be >= 0"));
    }
    let space = ParamSpace::from_toml(cfg.get("params").ok_or("config has no [params]")?)?;
    let n_iter = a.iterations.or(x("iterations").map(|v| v as usize)).ok_or("no iterations")?;
    let seed = a.seed.or(x("seed").map(|v| v as u64)).unwrap_or(1);
    let dds_r = x("dds_r").unwrap_or(0.2);
    let pop = x("pop_size").map(|v| v as usize).unwrap_or(50);
    let optimizer = match s("optimizer").unwrap_or("dds") {
        "dds" => Optimizer::Dds,
        "nsga2" => Optimizer::Nsga2 { pop, multi: false },
        "nsga2_mo" => Optimizer::Nsga2 { pop, multi: true },
        "padds" => Optimizer::Padds,
        "sa" => {
            let d = optim::SaSettings::default();
            let set = optim::SaSettings {
                n_init: x("sa_init").map(|v| v as usize).unwrap_or(d.n_init),
                t_ratio: x("sa_t_ratio").unwrap_or(d.t_ratio),
                step: x("sa_step").unwrap_or(d.step),
            };
            if !(set.n_init >= 2 && set.t_ratio > 0.0 && set.t_ratio <= 1.0 && set.step > 0.0) {
                return Err(format!("sa settings {set:?}: need sa_init >= 2, 0 < sa_t_ratio <= 1, sa_step > 0"));
            }
            Optimizer::Sa(set)
        }
        "dds_r" => {
            let restarts = x("dds_restarts").unwrap_or(3.0);
            if !(restarts >= 1.0 && restarts.fract() == 0.0) {
                return Err(format!("dds_restarts {restarts} must be a positive integer"));
            }
            Optimizer::DdsR { restarts: restarts as usize }
        }
        o => return Err(format!("optimizer must be dds, nsga2, nsga2_mo, padds, sa or dds_r, not {o:?}")),
    };
    if !a.checkpoint && (a.resume || optimizer.multi_objective()) {
        return Err("--no-checkpoint can't be used with --resume or a multi-objective optimizer (pareto.csv comes from the checkpoint)".into());
    }
    if optimizer.multi_objective() && !matches!(objective, Objective::KgeEt { .. }) {
        return Err("nsga2_mo / padds need objective = \"kge_et\" (objectives: flow KGE and |ET ratio - 1|)".into());
    }
    let mut b = Bundle::load(&a.bundle)?;
    if let Some(p) = &a.cats {
        b.keep_only(p)?;
    }
    // the bundle must match the config: window, basin, Noah's fixed parameters
    let (k0, k1) = (b.step_of(s("score_start").ok_or("no score_start")?)?, b.step_of(s("score_end").ok_or("no score_end")?)?);
    if (k0, k1) != (b.k0, b.k1) {
        return Err(format!("config window {k0}..{k1} != bundle window {}..{} (make the bundle from this config)", b.k0, b.k1));
    }
    if s("basin") != Some(b.basin.as_str()) {
        return Err(format!("config basin {:?} != bundle basin {}", s("basin"), b.basin));
    }
    if s("fixed_params") != b.fixed_params.as_deref() {
        return Err(format!(
            "config fixed_params {:?} != the bundle's {:?}: the Noah series were made with other Noah parameters",
            s("fixed_params"),
            b.fixed_params
        ));
    }
    let opt = Options { fix_gw_init: a.fix_gw_init };

    let name = a.name.clone().unwrap_or_else(|| {
        let stem = a.config.file_stem().map(|s| s.to_string_lossy().to_string()).unwrap_or("run".into());
        format!("{stem}_rust_seed{seed}")
    });
    let run_dir = a.out_root.join(&name);
    let ck = run_dir.join("checkpoint");
    if a.resume {
        if !run_dir.exists() {
            return Err(format!("{}: nothing to resume", run_dir.display()));
        }
    } else {
        if run_dir.exists() {
            return Err(format!("{} exists; use --resume or another --name", run_dir.display()));
        }
        fs::create_dir_all(if a.checkpoint { &ck } else { &run_dir }).map_err(|e| e.to_string())?;
        fs::copy(&a.config, run_dir.join("config.toml")).map_err(|e| e.to_string())?;
    }
    let mut log = fs::OpenOptions::new().create(true).append(true).open(run_dir.join("run.log")).map_err(|e| e.to_string())?;
    let mut say = |m: &str| {
        println!("{m}");
        let _ = writeln!(log, "{m}");
    };

    // ---- per-catchment setup (calibrate.py initial_values / init_from / fixed_params)
    let (fixed, fixed_cols) = match s("fixed_params") {
        Some(p) => load_fixed(&a.repo.join(p), &space.columns)?,
        None => (BTreeMap::new(), vec![]),
    };
    let init_from = match s("init_from") {
        Some(p) => Some(read_csv(&a.repo.join(p))?),
        None => None,
    };
    let n_cat = b.catchments.len();
    let dim = space.dim();
    let mut base = Vec::with_capacity(n_cat);
    let mut init_v = Vec::with_capacity(n_cat);
    let mut prior_u: Vec<Vec<f64>> = Vec::with_capacity(n_cat);
    let mut gw_warn = 0;
    for c in &b.catchments {
        space.check_scheme(&c.id, &c.cfg.partitioning)?;
        let mut p = Params::from_config(&c.cfg);
        for (k, v) in &b.template_cfe_params {
            p.set_param(param_for_key(k)?, *v);
        }
        for (col, v) in fixed.get(&c.id).into_iter().flatten() {
            if let Some(k) = col.strip_prefix("CFE.") {
                p.set_param(param_for_key(k)?, *v);
            }
        }
        let mut v: Vec<f64> = space.params.iter().map(|&q| p.get_param(q)).collect();
        prior_u.push((0..dim).map(|j| space.to_unit(j, v[j])).collect());
        if let Some((h, rows)) = &init_from {
            let ci = h.iter().position(|c| c == "cat_id").ok_or("init_from: no cat_id")?;
            if let Some(r) = rows.iter().find(|r| r[ci] == c.id) {
                for (j, col) in space.columns.iter().enumerate() {
                    if let Some(i) = h.iter().position(|hh| hh == col) {
                        if let Ok(x) = r[i].parse::<f64>() {
                            if x.is_finite() {
                                v[j] = x;
                            }
                        }
                    }
                }
            }
            // clipped into this run's ranges (calibrate.py: from_unit(to_unit(cand)))
            for j in 0..dim {
                v[j] = space.from_unit(j, space.to_unit(j, v[j]));
            }
        }
        // max_gw_storage quirk: initial GW storage above a candidate maximum pushes water from GW
        // up into the soil at step 0 (REFERENCE.md section 7)
        if !opt.fix_gw_init {
            let min_max = match space.params.iter().position(|&q| q == Param::MaxGwStorage) {
                Some(j) => space.from_unit(j, 0.0),
                None => p.max_gw_storage,
            };
            if c.cfg.gw_storage_init_m > min_max {
                gw_warn += 1;
            }
        }
        base.push(p);
        init_v.push(v);
    }

    say(&format!(
        "== {name} [cfe-calib {}]: {n_cat} catchments, {dim} params, iterations 0..{n_iter}, seed {seed}, optimizer {optimizer:?}, dds_r {dds_r}, objective {objective:?}{}, fix_gw_init {}, {} threads",
        env!("CARGO_PKG_VERSION"),
        {
            let mut e = String::new();
            if !flow.is_default() {
                e += &format!(", flow {flow:?}");
            }
            if prior_weight > 0.0 {
                e += &format!(", prior_weight {prior_weight}");
            }
            e
        },
        opt.fix_gw_init,
        rayon::current_num_threads()
    ));
    say(&format!("   config {} | bundle {}", a.config.display(), a.bundle.display()));
    if gw_warn > 0 {
        say(&format!(
            "WARNING: {gw_warn} catchments start with GW storage (gw_storage x .ini max_gw_storage) above the smallest candidate max_gw_storage; with the C quirk this moves water from GW into the soil at step 0. Use --fix-gw-init to avoid it."
        ));
    }

    // ---- extras columns as calibrate.py writes them
    let mut extras: Vec<&str> = vec![];
    if let Objective::KgeEt { scope, .. } = objective {
        extras.push("flow_kge");
        if scope == EtScope::Total {
            extras.push("et_noah_mm");
        }
        extras.push("et_ratio");
    }
    let row_len = 2 + extras.len() + dim;
    let mut scorer = Scorer::new(objective, &b);
    scorer.flow = flow;
    let prep: Vec<Prepared> = b.catchments.iter().map(|c| scorer.prepare(c)).collect::<Result<_, _>>()?;

    // ---- resume: finished blocks
    let mut results: Vec<Option<CatResult>> = (0..n_cat).map(|_| None).collect();
    if a.resume {
        let mut n = 0;
        for e in fs::read_dir(&ck).map_err(|e| e.to_string())?.flatten() {
            let p = e.path();
            if p.extension().map(|x| x == "f64").unwrap_or(false) {
                n += load_block(&p, &b, n_iter, row_len, dim, &mut results)?;
            }
        }
        say(&format!("resume: {n} catchments already done"));
    }

    // ---- blocks of catchments, catchments in parallel within a block
    let todo: Vec<usize> = (0..n_cat).filter(|&i| results[i].is_none()).collect();
    let block = a.block.max(1);
    let t_cal = Instant::now();
    for (bi, chunk) in todo.chunks(block).enumerate() {
        let t0 = Instant::now();
        let done: Vec<(usize, CatResult)> = chunk
            .par_iter()
            .map(|&i| {
                let c = &b.catchments[i];
                let mut rng = Rng::for_catchment(seed, &c.id);
                let mut p = base[i];
                let mut model = Cfe::new(&c.cfg, &p, opt);
                let mut rows = Vec::with_capacity((n_iter + 1) * row_len);
                let (mut best_v, mut best_f) = (vec![0.0; dim], f64::NEG_INFINITY);
                let mut cand_v = vec![0.0; dim];
                let mut n_eval = 0usize;
                // one evaluation: history row, best scalar score so far
                let mut eval = |u: &[f64]| -> crate::objective::Scores {
                    if n_eval == 0 {
                        // the uncalibrated values exactly (no unit-cube round trip), or the warm start
                        cand_v.copy_from_slice(&init_v[i]);
                    } else {
                        for j in 0..dim {
                            cand_v[j] = space.from_unit(j, u[j]);
                        }
                    }
                    for j in 0..dim {
                        p.set_param(space.params[j], cand_v[j]);
                    }
                    let sc = scorer.evaluate(c, &prep[i], &p, opt, &mut model);
                    // optional prior penalty (improve-research): score - prior_weight * RMS(u - u_prior)
                    let f = if prior_weight > 0.0 {
                        let d2: f64 = (0..dim).map(|j| (u[j] - prior_u[i][j]).powi(2)).sum();
                        sc.score - prior_weight * (d2 / dim as f64).sqrt()
                    } else {
                        sc.score
                    };
                    if n_eval == 0 || f > best_f {
                        best_v.copy_from_slice(&cand_v);
                        best_f = f;
                    }
                    n_eval += 1;
                    rows.push(f);
                    rows.push(best_f);
                    for e in &extras {
                        rows.push(match *e {
                            "flow_kge" => sc.flow_kge,
                            "et_noah_mm" => sc.et_noah_mm,
                            _ => sc.et_ratio,
                        });
                    }
                    rows.extend_from_slice(&cand_v);
                    crate::objective::Scores { score: f, ..sc }
                };
                let start_u: Vec<f64> = (0..dim).map(|j| space.to_unit(j, init_v[i][j])).collect();
                let fin = |x: f64| if x.is_finite() { x } else { -1e300 };
                let objs = |sc: crate::objective::Scores| -> Vec<f64> {
                    if optimizer.multi_objective() {
                        vec![fin(sc.flow_kge), fin(-(sc.et_ratio - 1.0).abs())]
                    } else {
                        vec![fin(sc.score)]
                    }
                };
                let mut sa_stats = None;
                let front = match optimizer {
                    Optimizer::Dds => {
                        let mut cand_u = vec![0.0; dim];
                        let mut cur = start_u.clone();
                        // same steps as before: candidates from the best point so far
                        let mut cur_f = eval(&start_u).score;
                        for it in 1..=n_iter {
                            dds::candidate(&cur, it, n_iter, dds_r, &mut rng, &mut cand_u);
                            let sc = eval(&cand_u);
                            if sc.score > cur_f {
                                cur_f = sc.score;
                                cur.copy_from_slice(&cand_u);
                            }
                        }
                        vec![]
                    }
                    Optimizer::Nsga2 { pop, .. } => optim::nsga2(&start_u, n_iter + 1, pop, &mut rng, |u| objs(eval(u))),
                    Optimizer::Padds => optim::padds(&start_u, n_iter + 1, dds_r, &mut rng, |u| objs(eval(u))),
                    Optimizer::Sa(set) => {
                        sa_stats = Some(optim::sa(&start_u, n_iter + 1, &set, &mut rng, |u| fin(eval(u).score)));
                        vec![]
                    }
                    Optimizer::DdsR { restarts } => {
                        // raw scores, compared as in the DDS loop above
                        optim::dds_restarts(&start_u, n_iter + 1, dds_r, restarts, &mut rng, |u| eval(u).score);
                        vec![]
                    }
                };
                drop(eval);
                // the final front, re-scored for its output columns (not counted in the budget)
                let mut front_rows = vec![];
                if optimizer.multi_objective() {
                    for (u, _) in &front {
                        let v: Vec<f64> = (0..dim).map(|j| space.from_unit(j, u[j])).collect();
                        for j in 0..dim {
                            p.set_param(space.params[j], v[j]);
                        }
                        let sc = scorer.evaluate(c, &prep[i], &p, opt, &mut model);
                        front_rows.push((sc.flow_kge, sc.et_ratio, sc.score, v));
                    }
                }
                (i, CatResult { best_v, best_f, rows, front: front_rows, sa: sa_stats })
            })
            .collect();
        if a.checkpoint {
            save_block(&ck, &b, &done)?;
        }
        let n_done = done.len();
        for (i, r) in done {
            results[i] = Some(r);
        }
        let dt = t0.elapsed().as_secs_f64();
        say(&format!(
            "block {bi:4}: {n_done} catchments in {dt:.2} s ({:.3} ms per catchment-iteration wall)",
            dt / (n_done * (n_iter + 1)) as f64 * 1e3
        ));
    }
    let cal_s = t_cal.elapsed().as_secs_f64();
    let results: Vec<CatResult> = results.into_iter().map(|r| r.unwrap()).collect();

    // ---- history.csv, iteration-major like calibrate.py
    let mut h = String::new();
    write!(h, "iteration,cat_id,kge,best_kge").unwrap();
    for e in &extras {
        write!(h, ",{e}").unwrap();
    }
    for c in &space.columns {
        write!(h, ",{c}").unwrap();
    }
    h.push('\n');
    let mut f = fs::File::create(run_dir.join("history.csv")).map_err(|e| e.to_string())?;
    f.write_all(h.as_bytes()).map_err(|e| e.to_string())?;
    for it in 0..=n_iter {
        let mut s = String::with_capacity(n_cat * row_len * 20);
        for (i, r) in results.iter().enumerate() {
            write!(s, "{it},{}", b.catchments[i].id).unwrap();
            for v in &r.rows[it * row_len..(it + 1) * row_len] {
                s.push(',');
                s.push_str(&py_float(*v));
            }
            s.push('\n');
        }
        f.write_all(s.as_bytes()).map_err(|e| e.to_string())?;
    }

    // ---- best_params.csv (+ fixed columns, as calibrate.py appends them)
    let mut s = String::from("cat_id,kge");
    for c in space.columns.iter().chain(&fixed_cols) {
        write!(s, ",{c}").unwrap();
    }
    s.push('\n');
    for (i, r) in results.iter().enumerate() {
        let id = &b.catchments[i].id;
        write!(s, "{id},{}", py_float(r.best_f)).unwrap();
        for v in &r.best_v {
            write!(s, ",{}", py_float(*v)).unwrap();
        }
        let fx = fixed.get(id);
        for col in &fixed_cols {
            let v = fx.and_then(|v| v.iter().find(|(c, _)| c == col)).map(|(_, x)| *x).unwrap_or(f64::NAN);
            write!(s, ",{}", py_float(v)).unwrap();
        }
        s.push('\n');
    }
    fs::write(run_dir.join("best_params.csv"), s).map_err(|e| e.to_string())?;

    // ---- pareto.csv: final fronts of multi-objective runs, from the checkpoint blocks
    if optimizer.multi_objective() {
        let mut s = String::from("cat_id,flow_kge,et_ratio,score");
        for c in &space.columns {
            write!(s, ",{c}").unwrap();
        }
        s.push('\n');
        let mut files: Vec<PathBuf> = fs::read_dir(&ck).map_err(|e| e.to_string())?.flatten().map(|e| e.path())
            .filter(|p| p.extension().map(|x| x == "front").unwrap_or(false)).collect();
        files.sort();
        for p in files {
            s.push_str(&fs::read_to_string(&p).map_err(|e| e.to_string())?);
        }
        fs::write(run_dir.join("pareto.csv"), s).map_err(|e| e.to_string())?;
    }

    // ---- sa_stats.csv: what each annealing walk did (catchments of this session only)
    if matches!(optimizer, Optimizer::Sa(_)) {
        let mut s = String::from("cat_id,t0,moves,accepted_worse,accepted_better\n");
        for (i, r) in results.iter().enumerate() {
            if let Some(st) = r.sa {
                writeln!(s, "{},{},{},{},{}", b.catchments[i].id, py_float(st.t0), st.moves, st.accepted_worse, st.accepted_better).unwrap();
            }
        }
        fs::write(run_dir.join("sa_stats.csv"), s).map_err(|e| e.to_string())?;
    }

    // ---- best_realization.json
    let best: Vec<Vec<f64>> = results.iter().map(|r| r.best_v.clone()).collect();
    if a.realization {
        crate::realization::write_best(&a.repo, &cfg, &b, &space, &best, &fixed, &objective, &run_dir.join("best_realization.json"))?;
    }

    let mut bf: Vec<f64> = results.iter().map(|r| r.best_f).collect();
    bf.sort_by(|a, b| a.total_cmp(b));
    let evals = (n_cat * (n_iter + 1)) as f64;
    say(&format!(
        "done: best score median {:.3} min {:.3} max {:.3}; search {cal_s:.1} s for {} catchment-iterations ({:.3} ms each, wall); total {:.1} s. best params -> {}",
        bf[bf.len() / 2],
        bf[0],
        bf[bf.len() - 1],
        evals as usize,
        cal_s / evals * 1e3,
        t_start.elapsed().as_secs_f64(),
        run_dir.join("best_params.csv").display()
    ));
    Ok(())
}

/// Checkpoint: one binary file per finished block, [cat index, best_f, best_v[dim], rows...] as
/// little-endian f64 per catchment, plus the catchment ids for checking.
fn save_block(ck: &Path, b: &Bundle, done: &[(usize, CatResult)]) -> Result<(), String> {
    let first = done.iter().map(|d| d.0).min().unwrap_or(0);
    let mut bytes = Vec::new();
    let mut ids = Vec::new();
    for (i, r) in done {
        ids.push(b.catchments[*i].id.clone());
        for v in std::iter::once(*i as f64).chain(std::iter::once(r.best_f)).chain(r.best_v.iter().copied()).chain(r.rows.iter().copied()) {
            bytes.extend_from_slice(&v.to_le_bytes());
        }
    }
    let base = ck.join(format!("block_{first:07}"));
    let mut fr = String::new();
    for (i, r) in done {
        for (k, e, sc, v) in &r.front {
            write!(fr, "{},{},{},{}", b.catchments[*i].id, py_float(*k), py_float(*e), py_float(*sc)).unwrap();
            for x in v {
                write!(fr, ",{}", py_float(*x)).unwrap();
            }
            fr.push('\n');
        }
    }
    if !fr.is_empty() {
        fs::write(base.with_extension("front"), fr).map_err(|e| e.to_string())?;
    }
    // write the data before the id list: a block is complete only when both exist
    fs::write(base.with_extension("f64.tmp"), &bytes).map_err(|e| e.to_string())?;
    fs::rename(base.with_extension("f64.tmp"), base.with_extension("f64")).map_err(|e| e.to_string())?;
    fs::write(base.with_extension("ids"), ids.join("\n")).map_err(|e| e.to_string())
}

fn load_block(path: &Path, b: &Bundle, n_iter: usize, row_len: usize, dim: usize, out: &mut [Option<CatResult>]) -> Result<usize, String> {
    let ids_path = path.with_extension("ids");
    let Ok(ids) = fs::read_to_string(&ids_path) else { return Ok(0) }; // incomplete block
    let bytes = fs::read(path).map_err(|e| e.to_string())?;
    let v: Vec<f64> = bytes.chunks_exact(8).map(|c| f64::from_le_bytes(c.try_into().unwrap())).collect();
    let per = 2 + dim + (n_iter + 1) * row_len;
    let ids: Vec<&str> = ids.lines().collect();
    if v.len() != ids.len() * per {
        return Err(format!("{}: size doesn't match this run's settings (iterations/params changed?)", path.display()));
    }
    for (k, chunk) in v.chunks_exact(per).enumerate() {
        let i = chunk[0] as usize;
        if b.catchments.get(i).map(|c| c.id.as_str()) != Some(ids[k]) {
            return Err(format!("{}: catchment {} doesn't match the bundle", path.display(), ids[k]));
        }
        out[i] = Some(CatResult { best_f: chunk[1], best_v: chunk[2..2 + dim].to_vec(), rows: chunk[2 + dim..].to_vec(), front: vec![], sa: None });
    }
    Ok(ids.len())
}

#[cfg(test)]
mod tests {
    use super::py_float;

    #[test]
    fn python_like_floats() {
        assert_eq!(py_float(0.33), "0.33");
        assert_eq!(py_float(2.0), "2.0");
        assert_eq!(py_float(8.61601975398547e-05), "8.61601975398547e-05");
        assert_eq!(py_float(1e-7), "1e-07");
        assert_eq!(py_float(f64::NEG_INFINITY), "-inf");
        assert_eq!(py_float(f64::NAN), "");
        for v in [0.1234567890123456789, 3.0e-300, 1.7976931348623157e308, -0.0001] {
            assert_eq!(py_float(v).parse::<f64>().unwrap(), v);
        }
    }
}
