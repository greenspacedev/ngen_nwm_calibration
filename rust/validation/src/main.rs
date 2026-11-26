//! Bit-for-bit comparison of cfe-core against the golden C CFE output made by
//! `rust/validation/make_golden.py` (bmi-driver, lossless f64 output).
//!
//! For every (basin, set, run, catchment): read the catchment's CFE `.ini` from the basin, apply
//! the run's `params.json` overrides, drive cfe-core with the same Noah QINSUR/EVAPOTRANS that C
//! CFE got (the run's own columns, or the basin's baseline run for the random draws: phase 0
//! checked they are bit-identical), and compare every stored CFE variable at every step by bit
//! pattern. On a mismatch it reports the first differing step and variable and the largest
//! relative difference; there is no tolerance.
//!
//! Usage: golden [--golden DIR] [--repo DIR] [--filter SUBSTR] [--threads N] [--verbose]

use cfe_core::{Cfe, CfeConfig, Options, Params, StepOut};
use rayon::prelude::*;
use serde_json::Value;
use std::collections::BTreeMap;
use std::fs;
use std::path::{Path, PathBuf};
use std::time::Instant;

struct Case {
    basin: String,
    set: String,
    run: String,
    cat: String,
    dir: PathBuf,
    params: Vec<(String, f64)>,
}

struct Mismatch {
    step: usize,
    var: String,
    golden: f64,
    rust: f64,
    n_diff_values: usize,
    max_rel: f64,
    qinsur: f64,
    evapotrans: f64,
}

struct Outcome {
    n_steps: usize,
    n_vars: usize,
    kernel_s: f64,
    mismatch: Option<Mismatch>,
    global_residual_rel: f64,
    perc_deficit_steps: u64,
    gw_flux_capped: u64,
}

fn read_f64(dir: &Path, cat: &str) -> Result<(Vec<String>, usize, Vec<f64>), String> {
    let meta: Value = serde_json::from_str(
        &fs::read_to_string(dir.join(format!("{cat}.json"))).map_err(|e| format!("{}: {e}", dir.display()))?,
    )
    .map_err(|e| e.to_string())?;
    let cols: Vec<String> = meta["columns"]
        .as_array()
        .ok_or("no columns")?
        .iter()
        .map(|v| v.as_str().unwrap().to_string())
        .collect();
    let n = meta["n_steps"].as_u64().ok_or("no n_steps")? as usize;
    let bytes = fs::read(dir.join(format!("{cat}.f64"))).map_err(|e| e.to_string())?;
    if bytes.len() != cols.len() * n * 8 {
        return Err(format!("{}/{cat}.f64: size {} != {}x{}x8", dir.display(), bytes.len(), cols.len(), n));
    }
    let vals = bytes
        .chunks_exact(8)
        .map(|c| f64::from_le_bytes(c.try_into().unwrap()))
        .collect();
    Ok((cols, n, vals))
}

fn column<'a>(cols: &[String], n: usize, vals: &'a [f64], name: &str) -> Option<&'a [f64]> {
    cols.iter().position(|c| c == name).map(|j| &vals[j * n..(j + 1) * n])
}

fn run_case(repo: &Path, golden: &Path, c: &Case) -> Result<Outcome, String> {
    let (cols, n, vals) = read_f64(&c.dir, &c.cat)?;
    // Noah inputs: the run's own columns, else the baseline run's (identical; checked in phase 0)
    let base;
    let (qinsur, evap) = match (column(&cols, n, &vals, "QINSUR"), column(&cols, n, &vals, "EVAPOTRANS")) {
        (Some(q), Some(e)) => (q, e),
        _ => {
            base = read_f64(&golden.join(&c.basin).join("baseline/run"), &c.cat)?;
            let (bc, bn, bv) = (&base.0, base.1, &base.2);
            if bn < n {
                return Err(format!("baseline shorter ({bn}) than run ({n})"));
            }
            (
                &column(bc, bn, bv, "QINSUR").ok_or("baseline lacks QINSUR")?[..n],
                &column(bc, bn, bv, "EVAPOTRANS").ok_or("baseline lacks EVAPOTRANS")?[..n],
            )
        }
    };
    let gage = c.basin.trim_start_matches("gage-");
    let ini = repo.join(format!("basins/gage-{gage}_5yr/config/cat_config/CFE/{}.ini", c.cat));
    let cfg = CfeConfig::from_file(&ini).map_err(|e| format!("{}: {e}", ini.display()))?;
    let mut p = Params::from_config(&cfg);
    for (k, v) in &c.params {
        p.set(k, *v).map_err(|e| e.to_string())?;
    }
    let mut m = Cfe::new(&cfg, &p, Options::default());

    let t0 = Instant::now();
    let mut out: Vec<StepOut> = Vec::with_capacity(n);
    for k in 0..n {
        out.push(m.step(qinsur[k], evap[k]));
    }
    let kernel_s = t0.elapsed().as_secs_f64();

    // compare every CFE column the golden file has
    let cfe_cols: Vec<(usize, &String)> = cols
        .iter()
        .enumerate()
        .filter(|(_, c)| StepOut::default().get(c).is_some())
        .collect();
    let mut mismatch: Option<Mismatch> = None;
    let mut n_diff = 0usize;
    let mut max_rel = 0.0f64;
    for k in 0..n {
        for &(j, name) in &cfe_cols {
            let g = vals[j * n + k];
            let r = out[k].get(name).unwrap();
            if g.to_bits() != r.to_bits() {
                n_diff += 1;
                let rel = if g == r {
                    0.0 // +0 vs -0
                } else {
                    (r - g).abs() / g.abs().max(r.abs())
                };
                if rel > max_rel || rel.is_nan() {
                    max_rel = if rel.is_nan() { f64::INFINITY } else { rel };
                }
                if mismatch.is_none() {
                    mismatch = Some(Mismatch {
                        step: k,
                        var: name.clone(),
                        golden: g,
                        rust: r,
                        n_diff_values: 0,
                        max_rel: 0.0,
                        qinsur: qinsur[k],
                        evapotrans: evap[k],
                    });
                }
            }
        }
    }
    if let Some(mm) = mismatch.as_mut() {
        mm.n_diff_values = n_diff;
        mm.max_rel = max_rel;
    }
    let vin = m.massbal.volin;
    Ok(Outcome {
        n_steps: n,
        n_vars: cfe_cols.len(),
        kernel_s,
        mismatch,
        global_residual_rel: if vin > 0.0 { m.residuals()[0] / vin } else { 0.0 },
        perc_deficit_steps: m.counters.soil_perc_deficit,
        gw_flux_capped: m.counters.gw_flux_capped,
    })
}

fn load_cases(golden: &Path, filter: &str) -> Result<Vec<Case>, String> {
    let mut cases = Vec::new();
    let mut basins: Vec<_> = fs::read_dir(golden)
        .map_err(|e| format!("{}: {e}", golden.display()))?
        .filter_map(|e| e.ok())
        .map(|e| e.file_name().to_string_lossy().to_string())
        .filter(|n| n.starts_with("gage-"))
        .collect();
    basins.sort();
    for basin in basins {
        for set in ["baseline", "calib15", "stage2", "random"] {
            let sdir = golden.join(&basin).join(set);
            let Ok(rd) = fs::read_dir(&sdir) else { continue };
            let mut runs: Vec<String> = rd.filter_map(|e| e.ok()).map(|e| e.file_name().to_string_lossy().to_string()).collect();
            runs.sort();
            for run in runs {
                let dir = sdir.join(&run);
                let pj: Value = serde_json::from_str(
                    &fs::read_to_string(dir.join("params.json")).map_err(|e| format!("{}: {e}", dir.display()))?,
                )
                .map_err(|e| e.to_string())?;
                for (cat, models) in pj.as_object().ok_or("params.json not an object")? {
                    let id = format!("{basin}/{set}/{run}/{cat}");
                    if !id.contains(filter) {
                        continue;
                    }
                    let mut params = Vec::new();
                    if let Some(cfe) = models.get("CFE").and_then(|v| v.as_object()) {
                        for (k, v) in cfe {
                            // golden params are repr strings (exact); parse like bmi-driver does
                            let x = match v {
                                Value::String(s) => s.parse::<f64>().map_err(|e| format!("{id}: {k}={s}: {e}"))?,
                                other => return Err(format!("{id}: {k} is not a string: {other}")),
                            };
                            params.push((k.clone(), x));
                        }
                    }
                    cases.push(Case { basin: basin.clone(), set: set.into(), run: run.clone(), cat: cat.clone(), dir: dir.clone(), params });
                }
            }
        }
    }
    Ok(cases)
}

fn main() {
    let mut golden: Option<PathBuf> = None;
    let mut repo = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../..");
    let mut filter = String::new();
    let mut threads = 0usize;
    let mut verbose = false;
    let mut args = std::env::args().skip(1);
    while let Some(a) = args.next() {
        match a.as_str() {
            "--golden" => golden = Some(args.next().expect("--golden DIR").into()),
            "--repo" => repo = args.next().expect("--repo DIR").into(),
            "--filter" => filter = args.next().expect("--filter SUBSTR"),
            "--threads" => threads = args.next().expect("--threads N").parse().expect("N"),
            "--verbose" => verbose = true,
            _ => {
                eprintln!("usage: golden [--golden DIR] [--repo DIR] [--filter SUBSTR] [--threads N] [--verbose]");
                std::process::exit(2);
            }
        }
    }
    let repo = repo.canonicalize().expect("repo dir");
    let golden = golden.unwrap_or_else(|| repo.join("runs/golden_cfe_v1"));
    if threads > 0 {
        rayon::ThreadPoolBuilder::new().num_threads(threads).build_global().unwrap();
    }

    let t0 = Instant::now();
    let cases = load_cases(&golden, &filter).unwrap_or_else(|e| {
        eprintln!("error: {e}");
        std::process::exit(2)
    });
    let results: Vec<(usize, Result<Outcome, String>)> =
        cases.par_iter().enumerate().map(|(i, c)| (i, run_case(&repo, &golden, c))).collect();
    let wall = t0.elapsed().as_secs_f64();

    // summary per (basin, set)
    let mut groups: BTreeMap<(String, String), (usize, usize, usize, usize)> = BTreeMap::new(); // (cases, ok, steps, values)
    let mut failures = Vec::new();
    let mut errors = Vec::new();
    let (mut kernel_s, mut steps_total) = (0.0, 0usize);
    let mut worst_resid = 0.0f64;
    let (mut perc_def_cases, mut perc_def_steps, mut gw_cap_steps) = (0usize, 0u64, 0u64);
    for (i, r) in &results {
        let c = &cases[*i];
        let g = groups.entry((c.basin.clone(), c.set.clone())).or_default();
        g.0 += 1;
        match r {
            Ok(o) => {
                kernel_s += o.kernel_s;
                steps_total += o.n_steps;
                g.2 += o.n_steps;
                g.3 += o.n_steps * o.n_vars;
                worst_resid = worst_resid.max(o.global_residual_rel.abs());
                if o.perc_deficit_steps > 0 {
                    perc_def_cases += 1;
                }
                perc_def_steps += o.perc_deficit_steps;
                gw_cap_steps += o.gw_flux_capped;
                match &o.mismatch {
                    None => g.1 += 1,
                    Some(m) => failures.push((c, m)),
                }
            }
            Err(e) => errors.push(format!("{}/{}/{}/{}: {e}", c.basin, c.set, c.run, c.cat)),
        }
    }
    println!("{:<16} {:<9} {:>7} {:>7} {:>13} {:>15}", "basin", "set", "cases", "bit-eq", "steps", "values");
    for ((b, s), (n, ok, st, nv)) in &groups {
        println!("{b:<16} {s:<9} {n:>7} {ok:>7} {st:>13} {nv:>15}");
    }
    let n_ok = groups.values().map(|g| g.1).sum::<usize>();
    let n_vals = groups.values().map(|g| g.3).sum::<usize>();
    println!(
        "\ntotal: {n_ok}/{} catchment-runs bit-identical on every variable and step ({n_vals} values compared)",
        cases.len()
    );
    println!(
        "kernel time: {kernel_s:.2} core-s for {steps_total} steps = {:.3} us/step = {:.2} ms per catchment-year (8766 h)",
        kernel_s / steps_total.max(1) as f64 * 1e6,
        kernel_s / steps_total.max(1) as f64 * 8766.0 * 1e3
    );
    println!("wall time incl. I/O: {wall:.1} s on {} threads", rayon::current_num_threads());
    println!(
        "diagnostics: max |global mass residual| / volin = {worst_resid:.3e}; cfe.c:189 branch fired in {perc_def_cases} runs ({perc_def_steps} steps); GW outflow capped in {gw_cap_steps} steps"
    );
    if !errors.is_empty() {
        println!("\n{} errors:", errors.len());
        for e in errors.iter().take(20) {
            println!("  {e}");
        }
    }
    if !failures.is_empty() {
        failures.sort_by_key(|(c, m)| (c.basin.clone(), c.set.clone(), c.run.clone(), m.step));
        println!("\n{} catchment-runs differ. First differing step and variable (first 30):", failures.len());
        for (c, m) in failures.iter().take(if verbose { usize::MAX } else { 30 }) {
            println!(
                "  {}/{}/{}/{}: step {} {}: C {:e} ({:#018x}) vs Rust {:e} ({:#018x}); inputs QINSUR {:e} EVAPOTRANS {:e}; {} values differ, max rel diff {:.3e}",
                c.basin, c.set, c.run, c.cat, m.step, m.var, m.golden, m.golden.to_bits(), m.rust, m.rust.to_bits(),
                m.qinsur, m.evapotrans, m.n_diff_values, m.max_rel
            );
        }
    }
    if !failures.is_empty() || !errors.is_empty() {
        std::process::exit(1);
    }
}
