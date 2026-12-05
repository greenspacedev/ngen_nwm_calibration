//! Per-catchment hourly series written by `cfe-calib score --catchment-series <dir>` (X0.7):
//! `series.f32` holds, per catchment in bundle order, the window's NWM target then the simulated
//! flow [m3/s] as little-endian f32; `series.json` is the header (format `cfe-catchment-series-1`,
//! catchment ids, window steps). Read it in Python with
//! `np.fromfile(d / "series.f32", "<f4").reshape(n_catchments, 2, n_steps)`.

use serde_json::Value;
use std::path::Path;

pub const FORMAT: &str = "cfe-catchment-series-1";

/// Append one catchment's block (target then simulation, each `n_steps` long) as f32.
pub fn push_catchment(buf: &mut Vec<u8>, obs: &[f64], sim: &[f64]) {
    assert_eq!(obs.len(), sim.len(), "target and simulation lengths differ");
    for v in obs.iter().chain(sim) {
        buf.extend_from_slice(&(*v as f32).to_le_bytes());
    }
}

/// The header: catchment ids in bundle order and the window (bundle steps k0..=k1).
pub fn header(ids: &[String], k0: usize, k1: usize, extra: Value) -> Value {
    let mut h = serde_json::json!({
        "format": FORMAT,
        "dtype": "<f4",
        "layout": "[catchment][var][step]: per catchment (bundle order) n_steps NWM target values, then n_steps simulated values",
        "vars": ["nwm", "sim"],
        "units": "m3/s",
        "catchments": ids,
        "n_steps": k1 - k0 + 1,
        "k0": k0,
        "k1": k1,
    });
    if let (Some(m), Value::Object(e)) = (h.as_object_mut(), extra) {
        m.extend(e);
    }
    h
}

pub fn write(dir: &Path, header: &Value, data: &[u8]) -> Result<(), String> {
    let n = header["n_steps"].as_u64().unwrap_or(0) as usize;
    let c = header["catchments"].as_array().map_or(0, |a| a.len());
    if data.len() != c * 2 * n * 4 {
        return Err(format!("catchment series: {} bytes for {c} catchments x {n} steps", data.len()));
    }
    std::fs::create_dir_all(dir).map_err(|e| format!("{}: {e}", dir.display()))?;
    let hp = dir.join("series.json");
    std::fs::write(&hp, serde_json::to_string_pretty(header).unwrap()).map_err(|e| format!("{}: {e}", hp.display()))?;
    let sp = dir.join("series.f32");
    std::fs::write(&sp, data).map_err(|e| format!("{}: {e}", sp.display()))
}

/// Read a series folder back: (header, values as f32 in file order).
pub fn read(dir: &Path) -> Result<(Value, Vec<f32>), String> {
    let hp = dir.join("series.json");
    let h: Value = serde_json::from_str(&std::fs::read_to_string(&hp).map_err(|e| format!("{}: {e}", hp.display()))?)
        .map_err(|e| e.to_string())?;
    if h["format"] != FORMAT {
        return Err(format!("{}: not a {FORMAT}", hp.display()));
    }
    let sp = dir.join("series.f32");
    let b = std::fs::read(&sp).map_err(|e| format!("{}: {e}", sp.display()))?;
    Ok((h, b.chunks_exact(4).map(|c| f32::from_le_bytes(c.try_into().unwrap())).collect()))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn round_trip() {
        let ids = vec!["cat-1".to_string(), "cat-2".to_string()];
        let (obs1, sim1) = (vec![1.0, 2.0, 3.0], vec![1.5, 2.5, f64::NAN]);
        let (obs2, sim2) = (vec![0.1, 0.2, 0.3], vec![1e-5, 0.0, 7.25]);
        let mut buf = Vec::new();
        push_catchment(&mut buf, &obs1, &sim1);
        push_catchment(&mut buf, &obs2, &sim2);
        let h = header(&ids, 10, 12, serde_json::json!({"start": "2019-10-01"}));
        let dir = std::env::temp_dir().join(format!("cfe-series-test-{}", std::process::id()));
        write(&dir, &h, &buf).unwrap();
        let (h2, v) = read(&dir).unwrap();
        std::fs::remove_dir_all(&dir).unwrap();
        assert_eq!(h2["n_steps"], 3);
        assert_eq!(h2["start"], "2019-10-01");
        assert_eq!(h2["catchments"][1], "cat-2");
        let want: Vec<f64> = [obs1, sim1, obs2, sim2].concat();
        assert_eq!(v.len(), want.len());
        for (a, b) in v.iter().zip(&want) {
            assert!((b.is_nan() && a.is_nan()) || *a == *b as f32);
        }
        // wrong size is refused
        assert!(write(&dir, &h, &buf[..8]).is_err());
    }
}
