//! Hour masks for the objective (X3.17 ping-pong calibration; mask from X0.7's
//! `scripts/baseflow_flags.py`, format `baseflow-mask-1`).
//!
//! `[run]` keys (all optional; without `hour_mask` nothing changes, bit for bit):
//! - `hour_mask` = folder holding `baseflow_mask.json` + `baseflow_mask.u8` (or the `.u8` file itself),
//!   relative to `--repo` or absolute. uint8 [catchment][bundle step], catchments in the header's
//!   order (matched to the bundle by id); 1 = base-flow dominant, 0 = event, 255 = no data.
//! - `mask_select` = "baseflow" (flag 1) | "event" (flag 0). Hours flagged 255 are never selected.
//! - `mask_min_hours` (default 200): a catchment with fewer selected hours in the calibration window
//!   is scored on all its hours instead (counted and listed in mask_hours.csv).
//!
//! What the mask restricts (cluster.rs): the flow terms of the objective (the flow metric and its
//! volume band on the total flow, and on CFE's bucket flux for form m's B_i term) use only the
//! selected hours of the calibration window, with the normalizer = mean NWM flow over those hours
//! (floored at 1% of the whole-window mean, as cluster.rs floors it). The ET band stays on the whole
//! window (ET is a water-balance constraint, not a timing one), and so does the cluster surface term
//! S of form m (a sum over members whose masks differ). The model always runs over every step.

use serde_json::Value;
use std::fs;
use std::path::{Path, PathBuf};

#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Select {
    Baseflow,
    Event,
}

impl Select {
    fn flag(self) -> u8 {
        match self {
            Select::Baseflow => 1,
            Select::Event => 0,
        }
    }
}

pub struct HourMask {
    pub ids: Vec<String>,
    pub n_steps: usize,
    pub start_time: String,
    data: Vec<u8>,
}

impl HourMask {
    pub fn load(path: &Path) -> Result<HourMask, String> {
        let dir: PathBuf = if path.is_dir() { path.to_path_buf() } else { path.parent().map(Path::to_path_buf).unwrap_or_default() };
        let hp = dir.join("baseflow_mask.json");
        let h: Value = serde_json::from_str(&fs::read_to_string(&hp).map_err(|e| format!("{}: {e}", hp.display()))?)
            .map_err(|e| format!("{}: {e}", hp.display()))?;
        if h["format"].as_str() != Some("baseflow-mask-1") {
            return Err(format!("{}: format {:?}, expected baseflow-mask-1", hp.display(), h["format"]));
        }
        let ids: Vec<String> = h["catchments"].as_array().ok_or("mask header: no catchments")?.iter().map(|v| v.as_str().unwrap_or("").to_string()).collect();
        let n_steps = h["n_steps"].as_u64().ok_or("mask header: no n_steps")? as usize;
        let start_time = h["bundle_start_time"].as_str().unwrap_or("").to_string();
        let up = dir.join("baseflow_mask.u8");
        let data = fs::read(&up).map_err(|e| format!("{}: {e}", up.display()))?;
        if data.len() != ids.len() * n_steps {
            return Err(format!("{}: {} bytes, expected {} catchments x {n_steps} steps", up.display(), data.len(), ids.len()));
        }
        Ok(HourMask { ids, n_steps, start_time, data })
    }

    pub fn row(&self, id: &str) -> Option<&[u8]> {
        let i = self.ids.iter().position(|x| x == id)?;
        Some(&self.data[i * self.n_steps..(i + 1) * self.n_steps])
    }
}

/// Window-relative indices of steps k0..=k1 whose flag is the selected one.
pub fn select(row: &[u8], k0: usize, k1: usize, sel: Select) -> Vec<usize> {
    let f = sel.flag();
    (k0..=k1).filter(|&k| row[k] == f).map(|k| k - k0).collect()
}

pub struct MaskSpec {
    pub mask: HourMask,
    pub select: Select,
    pub min_hours: usize,
    pub path: PathBuf,
}

impl MaskSpec {
    /// The mask settings of a `[run]` table (None without `hour_mask`).
    pub fn from_run(run: &toml::Value, repo: &Path) -> Result<Option<MaskSpec>, String> {
        let Some(p) = run.get("hour_mask").and_then(|v| v.as_str()) else {
            if run.get("mask_select").is_some() {
                return Err("mask_select needs hour_mask".into());
            }
            return Ok(None);
        };
        let select = match run.get("mask_select").and_then(|v| v.as_str()) {
            Some("baseflow") => Select::Baseflow,
            Some("event") => Select::Event,
            o => return Err(format!("mask_select must be \"baseflow\" or \"event\", not {o:?}")),
        };
        let min_hours = run.get("mask_min_hours").and_then(|v| v.as_integer()).unwrap_or(200);
        if min_hours < 0 {
            return Err("mask_min_hours must be >= 0".into());
        }
        let path = repo.join(p);
        Ok(Some(MaskSpec { mask: HourMask::load(&path)?, select, min_hours: min_hours as usize, path }))
    }

    /// Selected window-relative hours of one catchment over k0..=k1, or None (all hours) when fewer
    /// than min_hours are selected. Errors if the catchment isn't in the mask.
    pub fn hours(&self, id: &str, k0: usize, k1: usize) -> Result<(Option<Vec<usize>>, usize), String> {
        let row = self.mask.row(id).ok_or_else(|| format!("{id} is not in the mask {}", self.path.display()))?;
        let s = select(row, k0, k1, self.select);
        let n = s.len();
        Ok(((n >= self.min_hours).then_some(s), n))
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn select_flags_and_nodata() {
        let row = [1u8, 0, 255, 1, 1, 0, 255, 0];
        assert_eq!(select(&row, 0, 7, Select::Baseflow), vec![0, 3, 4]);
        assert_eq!(select(&row, 0, 7, Select::Event), vec![1, 5, 7]);
        // window-relative indices inside k0..=k1
        assert_eq!(select(&row, 2, 6, Select::Baseflow), vec![1, 2]);
        assert_eq!(select(&row, 2, 6, Select::Event), vec![3]);
    }
}
