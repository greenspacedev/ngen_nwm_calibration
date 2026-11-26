//! Input bundle (format `cfe-bundle-1`, written by `rust/validation/make_bundle.py`): per catchment
//! the CFE `.ini`, Noah's QINSUR / EVAPOTRANS / SNEQV series (f64), the NWM flow target over the
//! scoring window, and window sums of NWM ET and AORC precipitation.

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
    /// NWM qSfcLatRunoff + qBucket [m3/s] at steps k0..=k1
    pub obs: Vec<f64>,
    /// NWM ET over the steps ending in the window, (score_start, score_end] [mm]
    pub et_obs_mm: f64,
    /// AORC precipitation over the same steps [mm]
    pub p_win_mm: f64,
}

pub struct Bundle {
    pub dir: PathBuf,
    pub start_time: String,
    pub n_steps: usize,
    /// first and last step of the scoring window (inclusive)
    pub k0: usize,
    pub k1: usize,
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
        if meta["format"] != "cfe-bundle-1" {
            return Err(format!("{}: not a cfe-bundle-1", dir.display()));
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
        let obs = read_f64s(&dir.join("obs.f64"))?;
        let nw = k1 - k0 + 1;
        if noah.len() != cats.len() * 3 * n_steps || obs.len() != cats.len() * nw {
            return Err("noah.f64 / obs.f64 sizes don't match meta.json".into());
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
                obs: obs[i * nw..(i + 1) * nw].to_vec(),
                id,
            });
        }
        Ok(Bundle {
            dir,
            start_time: meta["start_time"].as_str().unwrap_or("").to_string(),
            n_steps,
            k0,
            k1,
            catchments: out,
        })
    }

    pub fn index_of(&self, id: &str) -> Option<usize> {
        self.catchments.iter().position(|c| c.id == id)
    }
}
