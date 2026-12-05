//! cfe-calib: CFE calibration kernel CLI.
//!
//!   calibrate  per-catchment DDS from a calibrate.py TOML config, writing calibrate.py's run files
//!   score      score a best_params.csv over any window (e.g. held-out years), per catchment
//!   replay     re-score every candidate of a calibrate.py history.csv and compare with its scores
//!   bench      throughput: N random candidates per catchment, catchments in parallel

use cfe_calib::bundle::Bundle;
use cfe_calib::objective::{Prepared, Scorer, Scores};
use cfe_calib::space::{param_for_key, ParamSpace};
use cfe_calib::{objective_from_run, read_config};
use cfe_core::{Cfe, Options, Params};
use clap::{Parser, Subcommand};
use rayon::prelude::*;
use std::path::PathBuf;
use std::time::Instant;

#[derive(Parser)]
#[command(version, about = "CFE calibration kernel (Rust port of NOAA-OWP CFE a349a95)")]
struct Cli {
    #[command(subcommand)]
    cmd: Cmd,
}

#[derive(Subcommand)]
enum Cmd {
    /// Calibrate every catchment of a bundle with DDS, using a calibrate.py TOML config
    /// (objective, et_*, iterations, seed, dds_r, init_from, fixed_params, [params.CFE]).
    /// Writes runs/<name>/ like calibrate.py; run from the repo root.
    Calibrate {
        config: PathBuf,
        #[arg(long)]
        bundle: PathBuf,
        /// run folder name under --out-root (default: <config stem>_rust_seed<seed>)
        #[arg(long)]
        name: Option<String>,
        #[arg(long, default_value = "runs")]
        out_root: PathBuf,
        /// repo root, for relative paths in the config (init_from, fixed_params, basin)
        #[arg(long, default_value = ".")]
        repo: PathBuf,
        /// override [run].iterations
        #[arg(long)]
        iterations: Option<usize>,
        /// override [run].seed
        #[arg(long)]
        seed: Option<u64>,
        /// continue runs/<name> from its checkpoint blocks
        #[arg(long)]
        resume: bool,
        /// initial GW storage from the calibrated max_gw_storage (C keeps the .ini max)
        #[arg(long)]
        fix_gw_init: bool,
        /// catchments per checkpoint block
        #[arg(long, default_value_t = 512)]
        block: usize,
        #[arg(long, default_value_t = 0)]
        threads: usize,
        /// only these catchments of the bundle (CSV with a cat_id column, or one id per line)
        #[arg(long)]
        cats: Option<PathBuf>,
        /// don't write checkpoint blocks (no --resume; saves a binary copy of every history row)
        #[arg(long)]
        no_checkpoint: bool,
        /// don't write best_realization.json (the basin's template realization isn't needed)
        #[arg(long)]
        no_realization: bool,
    },
    /// Score a best_params.csv (CFE.* columns) over a window, per catchment: flow KGE, CFE ET /
    /// NWM ET, and the config's objective. Writes CSV to stdout or --out.
    Score {
        #[arg(long)]
        bundle: PathBuf,
        #[arg(long)]
        config: PathBuf,
        #[arg(long)]
        params: PathBuf,
        /// window start and end (inclusive), e.g. "2019-10-01" "2021-09-30 23:00"
        #[arg(long)]
        start: String,
        #[arg(long)]
        end: String,
        #[arg(long)]
        fix_gw_init: bool,
        #[arg(long)]
        out: Option<PathBuf>,
        /// only these catchments of the bundle (CSV with a cat_id column, or one id per line)
        #[arg(long)]
        cats: Option<PathBuf>,
        /// also write the hourly basin sums over the window (CSV: step offset from --start in
        /// hours, NWM target summed over the catchments, simulated flow summed) [m3/s]
        #[arg(long)]
        basin_series: Option<PathBuf>,
        /// also write the hourly per-catchment series over the window into this folder:
        /// series.f32 (little-endian f32; per catchment in bundle order, the NWM target over the
        /// window's steps then the simulated flow [m3/s]) and series.json (header: catchment ids,
        /// window, layout)
        #[arg(long)]
        catchment_series: Option<PathBuf>,
        /// also write per-catchment model diagnostics from the start of the bundle to the window end
        /// (CSV: cat_id, volin_m, global mass-balance residual [m] (negative = water created),
        /// soil_infil_capped / soil_perc_deficit / gw_perc_capped / gw_flux_capped step counts)
        #[arg(long)]
        diag: Option<PathBuf>,
    },
    /// Re-score every row of a calibrate.py history.csv with the kernel and compare kge,
    /// flow_kge, et_ratio (and et_noah_mm) with the Python values.
    Replay {
        #[arg(long)]
        bundle: PathBuf,
        /// the run's config.toml (objective settings)
        #[arg(long)]
        config: PathBuf,
        #[arg(long)]
        history: PathBuf,
        /// round Q_OUT, ACTUAL_ET, QINSUR, SNEQV as bmi-driver's CSV does, as the Python harness read them
        #[arg(long)]
        csv_emulation: bool,
        /// pass if every |difference| <= this
        #[arg(long, default_value_t = 1e-10)]
        tol: f64,
        #[arg(long, default_value_t = 0)]
        threads: usize,
    },
    /// Grouped calibration of the surface part (X1.7): per-catchment parameters, objective mixed
    /// with a cluster surface term by each cluster's lambda (see cluster.rs).
    Cluster {
        config: PathBuf,
        #[arg(long)]
        bundle: PathBuf,
        /// folder with components.f64 and groups.csv (scripts/surface_groups.py)
        #[arg(long)]
        inputs: PathBuf,
        /// CSV group,lambda (clusters not listed get 0)
        #[arg(long)]
        lambdas: PathBuf,
        /// optional CSV cat_id,lambda: per-member weights (override the cluster's)
        #[arg(long)]
        member_lambdas: Option<PathBuf>,
        #[arg(long)]
        out: PathBuf,
        #[arg(long)]
        iterations: Option<usize>,
        #[arg(long)]
        seed: Option<u64>,
        /// also score this held-out window (start and end, inclusive)
        #[arg(long)]
        heldout_start: Option<String>,
        #[arg(long)]
        heldout_end: Option<String>,
        /// repo root, for relative paths in the config (fixed_params)
        #[arg(long, default_value = ".")]
        repo: PathBuf,
        #[arg(long, default_value_t = 0)]
        threads: usize,
    },
    /// Throughput: N random candidates (uniform in the config's parameter space) per catchment.
    Bench {
        #[arg(long)]
        bundle: PathBuf,
        #[arg(long)]
        config: PathBuf,
        #[arg(long, default_value_t = 200)]
        candidates: usize,
        #[arg(long, default_value_t = 0)]
        threads: usize,
        #[arg(long, default_value_t = 1)]
        seed: u64,
    },
}

fn pool(threads: usize) {
    if threads > 0 {
        rayon::ThreadPoolBuilder::new().num_threads(threads).build_global().unwrap();
    }
}

/// |a - b|, 0 for equal infinities or both NaN
fn diff(a: f64, b: f64) -> f64 {
    if a == b || (a.is_nan() && b.is_nan()) {
        0.0
    } else {
        (a - b).abs()
    }
}

struct Row {
    cat: usize,
    params: Params,
    expect: Vec<(usize, f64)>, // (score column index, Python value)
    line: usize,
}

const SCORE_COLS: [&str; 4] = ["kge", "flow_kge", "et_ratio", "et_noah_mm"];

fn score_value(s: &Scores, j: usize) -> f64 {
    [s.score, s.flow_kge, s.et_ratio, s.et_noah_mm][j]
}

fn replay(bundle: PathBuf, config: PathBuf, history: PathBuf, csv: bool, tol: f64) -> Result<bool, String> {
    let b = Bundle::load(&bundle)?;
    let cfg = read_config(&config)?;
    let run = cfg.get("run").ok_or("config has no [run]")?;
    let mut scorer = Scorer::new(objective_from_run(run)?, &b);
    scorer.csv_emulation = csv;
    let prep: Vec<Prepared> = b.catchments.iter().map(|c| scorer.prepare(c)).collect::<Result<_, _>>()?;

    let text = std::fs::read_to_string(&history).map_err(|e| format!("{}: {e}", history.display()))?;
    let mut lines = text.lines();
    let header: Vec<&str> = lines.next().ok_or("empty history")?.split(',').collect();
    let col = |n: &str| header.iter().position(|h| *h == n);
    let cat_col = col("cat_id").ok_or("no cat_id column")?;
    let score_cols: Vec<(usize, usize)> =
        SCORE_COLS.iter().enumerate().filter_map(|(j, n)| col(n).map(|i| (j, i))).collect();
    let mut param_cols = Vec::new();
    for (i, h) in header.iter().enumerate() {
        if let Some(k) = h.strip_prefix("CFE.") {
            param_cols.push((i, param_for_key(k)?));
        } else if h.contains('.') {
            return Err(format!("history column {h}: only CFE parameters can be replayed"));
        }
    }
    let mut rows = Vec::new();
    for (ln, line) in lines.enumerate() {
        let f: Vec<&str> = line.split(',').collect();
        let cat = b.index_of(f[cat_col]).ok_or_else(|| format!("{}: not in bundle", f[cat_col]))?;
        let mut p = Params::from_config(&b.catchments[cat].cfg);
        for &(i, param) in &param_cols {
            // calibrate.py wrote these into realization JSON as numbers, which bmi-driver parsed
            // with serde_json's default float parser: parse them the same way
            let v: f64 = serde_json::from_str(f[i]).map_err(|e| format!("line {}: {}: {e}", ln + 2, header[i]))?;
            p.set_param(param, v);
        }
        let expect = score_cols
            .iter()
            .map(|&(j, i)| f[i].parse::<f64>().map(|v| (j, v)).map_err(|e| format!("line {}: {e}", ln + 2)))
            .collect::<Result<Vec<_>, _>>()?;
        rows.push(Row { cat, params: p, expect, line: ln + 2 });
    }

    let t0 = Instant::now();
    let got: Vec<Scores> = rows
        .par_iter()
        .map_init(
            || None::<Cfe>,
            |m, r| {
                let c = &b.catchments[r.cat];
                let model = m.get_or_insert_with(|| Cfe::new(&c.cfg, &r.params, Options::default()));
                scorer.evaluate(c, &prep[r.cat], &r.params, Options::default(), model)
            },
        )
        .collect();
    let wall = t0.elapsed().as_secs_f64();

    let mut worst = vec![(0.0f64, 0usize); SCORE_COLS.len()];
    let mut n_bad = 0;
    for (ri, (r, s)) in rows.iter().zip(&got).enumerate() {
        let mut bad = false;
        for &(j, v) in &r.expect {
            let d = diff(score_value(s, j), v);
            if d > worst[j].0 || d.is_nan() {
                worst[j] = (if d.is_nan() { f64::INFINITY } else { d }, ri);
            }
            bad |= !(d <= tol);
        }
        n_bad += bad as usize;
    }
    println!(
        "replay {} ({} rows, {} catchments){}: {:.2} s",
        history.display(),
        rows.len(),
        b.catchments.len(),
        if csv { ", CSV emulation" } else { ", exact f64" },
        wall
    );
    for &(j, _) in &score_cols {
        let (d, ri) = worst[j];
        let r = &rows[ri];
        let py = r.expect.iter().find(|e| e.0 == j).unwrap().1;
        println!(
            "  {:<11} max |rust - python| = {:.3e}  (line {}, {}: rust {:.17e}, python {:.17e})",
            SCORE_COLS[j], d, r.line, b.catchments[r.cat].id, score_value(&got[ri], j), py
        );
    }
    println!("  rows with any |difference| > {tol:e}: {n_bad} / {}", rows.len());
    Ok(n_bad == 0)
}

/// splitmix64
struct Rng(u64);
impl Rng {
    fn u(&mut self) -> f64 {
        self.0 = self.0.wrapping_add(0x9E3779B97F4A7C15);
        let mut z = self.0;
        z = (z ^ (z >> 30)).wrapping_mul(0xBF58476D1CE4E5B9);
        z = (z ^ (z >> 27)).wrapping_mul(0x94D049BB133111EB);
        ((z ^ (z >> 31)) >> 11) as f64 / (1u64 << 53) as f64
    }
}

fn bench(bundle: PathBuf, config: PathBuf, n: usize, seed: u64) -> Result<(), String> {
    let b = Bundle::load(&bundle)?;
    let cfg = read_config(&config)?;
    let run = cfg.get("run").ok_or("config has no [run]")?;
    let space = ParamSpace::from_toml(cfg.get("params").ok_or("config has no [params]")?)?;
    let scorer = Scorer::new(objective_from_run(run)?, &b);
    let t0 = Instant::now();
    let best: Vec<f64> = b
        .catchments
        .par_iter()
        .enumerate()
        .map(|(i, c)| {
            let prep = scorer.prepare(c).expect("prepare");
            let mut rng = Rng(seed ^ (i as u64).wrapping_mul(0x9E3779B97F4A7C15));
            let mut p = Params::from_config(&c.cfg);
            let mut model = Cfe::new(&c.cfg, &p, Options::default());
            let mut best = f64::NEG_INFINITY;
            for _ in 0..n {
                for j in 0..space.dim() {
                    p.set_param(space.params[j], space.from_unit(j, rng.u()));
                }
                best = best.max(scorer.evaluate(c, &prep, &p, Options::default(), &mut model).score);
            }
            best
        })
        .collect();
    let wall = t0.elapsed().as_secs_f64();
    let evals = (b.catchments.len() * n) as f64;
    let threads = rayon::current_num_threads();
    let steps = (scorer.k1 + 1) as f64;
    println!(
        "bench {}: {} catchments x {n} candidates, {} steps each ({:.2} simulated years), {threads} threads",
        bundle.display(),
        b.catchments.len(),
        scorer.k1 + 1,
        steps / 8766.0
    );
    println!(
        "  wall {wall:.2} s; {:.0} catchment-iterations/s; {:.3} ms wall per catchment-iteration; {:.3} core-ms per catchment-iteration ({:.4} us/step)",
        evals / wall,
        wall / evals * 1e3,
        wall * threads as f64 / evals * 1e3,
        wall * threads as f64 / evals / steps * 1e6
    );
    let mut s = best.clone();
    s.sort_by(|a, b| a.total_cmp(b));
    println!("  (best random-search score per catchment: median {:.3})", s[s.len() / 2]);
    Ok(())
}

fn score(
    bundle: PathBuf,
    config: PathBuf,
    params: PathBuf,
    start: &str,
    end: &str,
    fix: bool,
    out: Option<PathBuf>,
    cats: Option<PathBuf>,
    basin_series: Option<PathBuf>,
    catchment_series: Option<PathBuf>,
    diag: Option<PathBuf>,
) -> Result<(), String> {
    let mut b = Bundle::load(&bundle)?;
    if let Some(p) = &cats {
        b.keep_only(p)?;
    }
    let cfg = read_config(&config)?;
    let objective = objective_from_run(cfg.get("run").ok_or("config has no [run]")?)?;
    let mut scorer = Scorer::with_window(objective, &b, b.step_of(start)?, b.step_of(end)?)?;
    scorer.flow = cfe_calib::flowmetric::FlowMetric::from_run(cfg.get("run").unwrap())?;
    let text = std::fs::read_to_string(&params).map_err(|e| format!("{}: {e}", params.display()))?;
    let mut lines = text.lines();
    let header: Vec<&str> = lines.next().ok_or("empty params")?.split(',').collect();
    let ci = header.iter().position(|h| *h == "cat_id").ok_or("no cat_id")?;
    let mut by_cat = std::collections::HashMap::new();
    for l in lines {
        let f: Vec<&str> = l.split(',').collect();
        by_cat.insert(f[ci].to_string(), f.iter().map(|s| s.to_string()).collect::<Vec<_>>());
    }
    let opt = Options { fix_gw_init: fix };
    let keep_sim = basin_series.is_some() || catchment_series.is_some();
    let rows: Vec<Result<(String, Vec<f64>, String), String>> = b
        .catchments
        .par_iter()
        .map(|c| {
            let mut p = Params::from_config(&c.cfg);
            for (k, v) in &b.template_cfe_params {
                p.set_param(param_for_key(k)?, *v);
            }
            let f = by_cat.get(&c.id).ok_or_else(|| format!("{}: not in {}", c.id, params.display()))?;
            for (i, h) in header.iter().enumerate() {
                if let Some(k) = h.strip_prefix("CFE.") {
                    if let Ok(v) = f[i].parse::<f64>() {
                        if v.is_finite() {
                            p.set_param(param_for_key(k)?, v);
                        }
                    }
                }
            }
            let prep = scorer.prepare(c)?;
            let mut m = Cfe::new(&c.cfg, &p, opt);
            let s = scorer.evaluate(c, &prep, &p, opt, &mut m);
            // ET ratio of CFE alone, whatever the objective's scope
            let mut m2 = Cfe::new(&c.cfg, &p, opt);
            let s_cfe = cfe_calib::objective::Scorer::with_window(
                cfe_calib::objective::Objective::KgeEt { weight: 1.0, tolerance: 0.0, scope: cfe_calib::objective::EtScope::Cfe },
                &b, scorer.k0, scorer.k1,
            )?
            .evaluate(c, &prep, &p, opt, &mut m2);
            // diagnostics: daily KGE, KGE of sqrt(flow) (hourly), simulated / NWM volume
            use cfe_calib::flowmetric as fm;
            let sim = scorer.simulate(c, &p, opt, &mut m2);
            let diag_line = if diag.is_some() {
                let k = m2.counters;
                format!(
                    "{},{},{},{},{},{},{}",
                    c.id,
                    cfe_calib::run::py_float(m2.massbal.volin),
                    cfe_calib::run::py_float(m2.residuals()[0]),
                    k.soil_infil_capped,
                    k.soil_perc_deficit,
                    k.gw_perc_capped,
                    k.gw_flux_capped
                )
            } else {
                String::new()
            };
            let obs = &c.obs[scorer.k0..=scorer.k1];
            let kd = fm::metric(fm::Metric::Kge, &fm::aggregate(&sim, 24), &fm::aggregate(obs, 24), None);
            let ks = fm::metric(fm::Metric::Kge, &fm::transform(&sim, fm::Transform::Sqrt, 0.0), &fm::transform(obs, fm::Transform::Sqrt, 0.0), None);
            let vr = sim.iter().sum::<f64>() / obs.iter().sum::<f64>();
            let card = fm::scorecard(&sim, obs);
            let card_s: Vec<String> = card.iter().map(|v| cfe_calib::run::py_float(*v)).collect();
            Ok((format!(
                "{},{},{},{},{},{},{},{},{}",
                c.id,
                cfe_calib::run::py_float(s.flow_kge),
                cfe_calib::run::py_float(s_cfe.et_ratio),
                cfe_calib::run::py_float(s.score),
                cfe_calib::run::py_float(prep.et_obs_mm),
                cfe_calib::run::py_float(kd),
                cfe_calib::run::py_float(ks),
                cfe_calib::run::py_float(vr),
                card_s.join(",")
            ), if keep_sim { sim } else { Vec::new() }, diag_line))
        })
        .collect();
    let mut csv = format!(
        "cat_id,kge,et_ratio_cfe,score,et_nwm_mm,kge_daily,kge_sqrt,vol_ratio,{}\n",
        cfe_calib::flowmetric::SCORECARD_COLS.join(",")
    );
    let n = scorer.k1 - scorer.k0 + 1;
    let (mut sum_sim, mut sum_obs) = (vec![0.0; n], vec![0.0; n]);
    let mut series_f32: Vec<u8> = Vec::new();
    if catchment_series.is_some() {
        series_f32.reserve(b.catchments.len() * 2 * n * 4);
    }
    let mut diag_csv = String::from("cat_id,volin_m,residual_global_m,soil_infil_capped,soil_perc_deficit,gw_perc_capped,gw_flux_capped\n");
    for (r, c) in rows.into_iter().zip(&b.catchments) {
        let (line, sim, dl) = r?;
        diag_csv.push_str(&dl);
        diag_csv.push('\n');
        csv.push_str(&line);
        csv.push('\n');
        if catchment_series.is_some() {
            cfe_calib::series::push_catchment(&mut series_f32, &c.obs[scorer.k0..=scorer.k1], &sim);
        }
        if basin_series.is_some() {
            for i in 0..n {
                sum_sim[i] += sim[i];
                sum_obs[i] += c.obs[scorer.k0 + i];
            }
        }
    }
    if let Some(d) = &catchment_series {
        let ids: Vec<String> = b.catchments.iter().map(|c| c.id.clone()).collect();
        let header = cfe_calib::series::header(
            &ids,
            scorer.k0,
            scorer.k1,
            serde_json::json!({
                "bundle": b.dir.display().to_string(),
                "bundle_start_time": b.start_time,
                "bundle_n_steps": b.n_steps,
                "start": start,
                "end": end,
                "params": params.display().to_string(),
            }),
        );
        cfe_calib::series::write(d, &header, &series_f32)?;
    }
    if let Some(p) = &diag {
        std::fs::write(p, &diag_csv).map_err(|e| format!("{}: {e}", p.display()))?;
    }
    if let Some(p) = &basin_series {
        let mut s = String::from("hour,nwm,sim\n");
        for i in 0..n {
            s.push_str(&format!("{i},{},{}\n", cfe_calib::run::py_float(sum_obs[i]), cfe_calib::run::py_float(sum_sim[i])));
        }
        std::fs::write(p, s).map_err(|e| format!("{}: {e}", p.display()))?;
    }
    match out {
        Some(p) => std::fs::write(&p, csv).map_err(|e| format!("{}: {e}", p.display())),
        None => {
            print!("{csv}");
            Ok(())
        }
    }
}

fn main() {
    let cli = Cli::parse();
    let res = match cli.cmd {
        Cmd::Replay { bundle, config, history, csv_emulation, tol, threads } => {
            pool(threads);
            replay(bundle, config, history, csv_emulation, tol).map(|ok| if !ok { std::process::exit(1) })
        }
        Cmd::Calibrate { config, bundle, name, out_root, repo, iterations, seed, resume, fix_gw_init, block, threads, cats, no_checkpoint, no_realization } => {
            pool(threads);
            cfe_calib::run::calibrate(cfe_calib::run::RunArgs {
                config, bundle, name, out_root, repo, iterations, seed, resume, fix_gw_init, block, cats, checkpoint: !no_checkpoint, realization: !no_realization,
            })
        }
        Cmd::Score { bundle, config, params, start, end, fix_gw_init, out, cats, basin_series, catchment_series, diag } => {
            score(bundle, config, params, &start, &end, fix_gw_init, out, cats, basin_series, catchment_series, diag)
        }
        Cmd::Cluster { config, bundle, inputs, lambdas, member_lambdas, out, iterations, seed, heldout_start, heldout_end, repo, threads } => {
            pool(threads);
            cfe_calib::cluster::cluster(cfe_calib::cluster::ClusterArgs {
                config, bundle, inputs, lambdas, member_lambdas, out, iterations, seed, heldout: heldout_start.zip(heldout_end), repo,
            })
        }
        Cmd::Bench { bundle, config, candidates, threads, seed } => {
            pool(threads);
            bench(bundle, config, candidates, seed)
        }
    };
    if let Err(e) = res {
        eprintln!("error: {e}");
        std::process::exit(2);
    }
}
