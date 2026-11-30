//! Input bundle (format `cfe-bundle-2`, written by `rust/validation/make_bundle.py`): per catchment
//! the CFE `.ini`, Noah's QINSUR / EVAPOTRANS / SNEQV series, the NWM flow target, NWM ET and AORC
//! precipitation per step (all f64), and the calibration window's ET and precipitation sums as
//! calibrate.py computes them.

use cfe_core::CfeConfig;
use serde_json::Value;
use std::fs;
use std::path::{Path, PathBuf};

pub struct Catchment {
    pub id: String,
    pub area_km2: f64,
    pub cfg: CfeConfig,
    /// Noah QINSUR [m/s], one value per model step (step k is the hour starting start + k h)
    pub qinsur: Vec<f64>,
    /// Noah EVAPOTRANS [m/s] (PET)
    pub evapotrans: Vec<f64>,
    /// Noah SNEQV [mm]
    pub sneqv: Vec<f64>,
    /// NWM qSfcLatRunoff + qBucket [m3/s] at each step's time (NaN where missing)
    pub obs: Vec<f64>,
    /// NWM ET_3h [mm] at the step of its valid time, 0 elsewhere
    pub et_nwm: Vec<f64>,
    /// AORC precipitation [mm] of the forcing row at each step's time
    pub precip: Vec<f64>,
    /// NWM ET over the calibration window's steps (score_start, score_end] [mm], from calibrate.py
    pub et_obs_mm: f64,
    /// AORC precipitation over the same steps [mm], from calibrate.py `load_precip`
    pub p_win_mm: f64,
}

pub struct Bundle {
    pub dir: PathBuf,
    pub start_time: String,
    pub n_steps: usize,
    /// first and last step of the config's scoring window (inclusive)
    pub k0: usize,
    pub k1: usize,
    /// basin folder (relative to the repo root), the template's global CFE model_params, and the
    /// fixed_params file the Noah series were made with
    pub basin: String,
    pub template_cfe_params: Vec<(String, f64)>,
    pub fixed_params: Option<String>,
    pub catchments: Vec<Catchment>,
}

fn read_f64s(p: &Path) -> Result<Vec<f64>, String> {
    let b = fs::read(p).map_err(|e| format!("{}: {e}", p.display()))?;
    if b.len() % 8 != 0 {
        return Err(format!("{}: size not a multiple of 8", p.display()));
    }
    Ok(b.chunks_exact(8).map(|c| f64::from_le_bytes(c.try_into().unwrap())).collect())
}

fn num(v: &Value, what: &str) -> Result<f64, String> {
    // floats are repr strings (exact); parse with the correctly rounded std parser
    v.as_str()
        .ok_or_else(|| format!("{what}: expected a string"))?
        .parse::<f64>()
        .map_err(|e| format!("{what}: {e}"))
}

impl Bundle {
    pub fn load(dir: impl AsRef<Path>) -> Result<Bundle, String> {
        let dir = dir.as_ref().to_path_buf();
        let meta: Value = serde_json::from_str(
            &fs::read_to_string(dir.join("meta.json")).map_err(|e| format!("{}: {e}", dir.display()))?,
        )
        .map_err(|e| e.to_string())?;
        if meta["format"] != "cfe-bundle-2" {
            return Err(format!("{}: not a cfe-bundle-2 (regenerate with make_bundle.py)", dir.display()));
        }
        let get = |k: &str| meta[k].as_u64().map(|v| v as usize).ok_or_else(|| format!("meta.{k}"));
        let (n_steps, k0, k1) = (get("n_steps")?, get("k0")?, get("k1")?);
        if !(k0 < k1 && k1 < n_steps) {
            return Err(format!("bad window {k0}..{k1} for {n_steps} steps"));
        }
        let vars: Vec<&str> = meta["noah_vars"].as_array().ok_or("noah_vars")?.iter().filter_map(|v| v.as_str()).collect();
        if vars != ["QINSUR", "EVAPOTRANS", "SNEQV"] {
            return Err(format!("unexpected noah_vars {vars:?}"));
        }
        let cats = meta["catchments"].as_array().ok_or("catchments")?;
        let noah = read_f64s(&dir.join("noah.f64"))?;
        let series = read_f64s(&dir.join("series.f64"))?;
        if noah.len() != cats.len() * 3 * n_steps || series.len() != cats.len() * 3 * n_steps {
            return Err("noah.f64 / series.f64 sizes don't match meta.json".into());
        }
        let mut out = Vec::with_capacity(cats.len());
        for (i, c) in cats.iter().enumerate() {
            let id = c["id"].as_str().ok_or("id")?.to_string();
            let cfg = CfeConfig::parse(c["ini"].as_str().ok_or("ini")?).map_err(|e| format!("{id}: {e}"))?;
            let base = i * 3 * n_steps;
            out.push(Catchment {
                area_km2: num(&c["area_km2"], &format!("{id}.area_km2"))?,
                et_obs_mm: num(&c["et_obs_mm"], &format!("{id}.et_obs_mm"))?,
                p_win_mm: num(&c["p_win_mm"], &format!("{id}.p_win_mm"))?,
                cfg,
                qinsur: noah[base..base + n_steps].to_vec(),
                evapotrans: noah[base + n_steps..base + 2 * n_steps].to_vec(),
                sneqv: noah[base + 2 * n_steps..base + 3 * n_steps].to_vec(),
                obs: series[base..base + n_steps].to_vec(),
                et_nwm: series[base + n_steps..base + 2 * n_steps].to_vec(),
                precip: series[base + 2 * n_steps..base + 3 * n_steps].to_vec(),
                id,
            });
        }
        Ok(Bundle {
            dir,
            start_time: meta["start_time"].as_str().unwrap_or("").to_string(),
            n_steps,
            k0,
            k1,
            basin: meta["basin"].as_str().ok_or("meta.basin")?.to_string(),
            template_cfe_params: meta["template_cfe_params"]
                .as_object()
                .ok_or("meta.template_cfe_params")?
                .iter()
                .map(|(k, v)| num(v, k).map(|x| (k.clone(), x)))
                .collect::<Result<_, _>>()?,
            fixed_params: meta["fixed_params"].as_str().map(String::from),
            catchments: out,
        })
    }

    /// Step index of a time "YYYY-MM-DD[ HH[:MM[:SS]]]" (hourly steps from start_time).
    pub fn step_of(&self, t: &str) -> Result<usize, String> {
        let s = epoch_s(t)? - epoch_s(&self.start_time)?;
        if s < 0 || s % 3600 != 0 {
            return Err(format!("{t}: not an hourly step after {}", self.start_time));
        }
        Ok((s / 3600) as usize)
    }

    pub fn index_of(&self, id: &str) -> Option<usize> {
        self.catchments.iter().position(|c| c.id == id)
    }

    /// Keep only the catchments listed in `path` (a CSV with a cat_id column, or one id per line),
    /// in bundle order. Every listed id must be in the bundle. Results per catchment don't change:
    /// catchments are independent and DDS streams are seeded by catchment id.
    pub fn keep_only(&mut self, path: &Path) -> Result<(), String> {
        let ids = read_ids(path)?;
        let have: std::collections::HashSet<&str> = self.catchments.iter().map(|c| c.id.as_str()).collect();
        if let Some(m) = ids.iter().find(|i| !have.contains(i.as_str())) {
            return Err(format!("{}: {m} is not in the bundle", path.display()));
        }
        let want: std::collections::HashSet<String> = ids.into_iter().collect();
        self.catchments.retain(|c| want.contains(&c.id));
        if self.catchments.is_empty() {
            return Err(format!("{}: no catchments", path.display()));
        }
        Ok(())
    }
}

/// Catchment ids from a CSV with a cat_id column, or one id per line.
pub fn read_ids(path: &Path) -> Result<Vec<String>, String> {
    let text = fs::read_to_string(path).map_err(|e| format!("{}: {e}", path.display()))?;
    let mut lines = text.lines().map(str::trim).filter(|l| !l.is_empty());
    let first = lines.next().ok_or_else(|| format!("{}: empty", path.display()))?;
    if first.contains(',') || first == "cat_id" {
        let ci = first.split(',').position(|h| h == "cat_id").ok_or_else(|| format!("{}: no cat_id column", path.display()))?;
        Ok(lines.map(|l| l.split(',').nth(ci).unwrap_or("").to_string()).collect())
    } else {
        Ok(std::iter::once(first).chain(lines).map(String::from).collect())
    }
}

/// Seconds since 1970-01-01 for "YYYY-MM-DD[ HH[:MM[:SS]]]" (UTC, proleptic Gregorian).
pub fn epoch_s(t: &str) -> Result<i64, String> {
    let bad = || format!("bad time {t:?}");
    let (date, time) = t.trim().split_once(' ').unwrap_or((t.trim(), "00:00:00"));
    let d: Vec<i64> = date.split('-').map(|x| x.parse().map_err(|_| bad())).collect::<Result<_, _>>()?;
    let mut hms: Vec<i64> = time.split(':').map(|x| x.parse().map_err(|_| bad())).collect::<Result<_, _>>()?;
    if d.len() != 3 || hms.is_empty() || hms.len() > 3 {
        return Err(bad());
    }
    hms.resize(3, 0);
    // days from civil (H. Hinnant)
    let (y, m, dd) = (if d[1] <= 2 { d[0] - 1 } else { d[0] }, d[1], d[2]);
    let era = if y >= 0 { y } else { y - 399 } / 400;
    let yoe = y - era * 400;
    let doy = (153 * (if m > 2 { m - 3 } else { m + 9 }) + 2) / 5 + dd - 1;
    let doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
    let days = era * 146097 + doe - 719468;
    Ok(days * 86400 + hms[0] * 3600 + hms[1] * 60 + hms[2])
}

#[cfg(test)]
mod tests {
    #[test]
    fn epoch() {
        assert_eq!(super::epoch_s("1970-01-01").unwrap(), 0);
        assert_eq!(super::epoch_s("2016-10-01 00:00:00").unwrap(), 1475280000);
        assert_eq!(super::epoch_s("2019-09-30 23:00").unwrap() - super::epoch_s("2016-10-01").unwrap(), 26279 * 3600);
    }
}
