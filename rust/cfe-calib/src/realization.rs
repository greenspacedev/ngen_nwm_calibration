//! `best_realization.json` as calibrate.py `write_realization` (routing=False) builds it: the
//! template with t-route and nexus output removed, the forcing cache on, the output variables of
//! the objective, and one catchments entry per catchment holding its fixed and best parameters.

use crate::bundle::{epoch_s, Bundle};
use crate::objective::{EtScope, Objective};
use crate::space::ParamSpace;
use serde_json::{json, Value};
use std::collections::BTreeMap;
use std::path::Path;

/// "YYYY-MM-DD HH:MM:SS" from seconds since 1970 (UTC).
pub fn fmt_epoch(t: i64) -> String {
    let (days, secs) = (t.div_euclid(86400), t.rem_euclid(86400));
    // civil from days (H. Hinnant)
    let z = days + 719468;
    let era = if z >= 0 { z } else { z - 146096 } / 146097;
    let doe = z - era * 146097;
    let yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
    let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    let mp = (5 * doy + 2) / 153;
    let d = doy - (153 * mp + 2) / 5 + 1;
    let m = if mp < 10 { mp + 3 } else { mp - 9 };
    let y = yoe + era * 400 + if m <= 2 { 1 } else { 0 };
    format!("{y:04}-{m:02}-{d:02} {:02}:{:02}:{:02}", secs / 3600, secs / 60 % 60, secs % 60)
}

#[allow(clippy::too_many_arguments)]
pub fn write_best(
    repo: &Path,
    cfg: &toml::Value,
    b: &Bundle,
    space: &ParamSpace,
    best: &[Vec<f64>],
    fixed: &BTreeMap<String, Vec<(String, f64)>>,
    objective: &Objective,
    path: &Path,
) -> Result<(), String> {
    let rc = &cfg["run"];
    let tp = repo.join(&b.basin).join("config/realization.json");
    let mut real: Value = serde_json::from_str(&std::fs::read_to_string(&tp).map_err(|e| format!("{}: {e}", tp.display()))?)
        .map_err(|e| e.to_string())?;
    if rc.get("stop_at_score_end").and_then(|v| v.as_bool()).unwrap_or(true) {
        let end = epoch_s(rc["score_end"].as_str().ok_or("score_end")?)?;
        real["time"]["end_time"] = json!(fmt_epoch(end));
    }
    let obj = real.as_object_mut().ok_or("template is not an object")?;
    obj.remove("routing");
    obj.remove("output_root");
    obj.insert("output".into(), json!({"root": "./outputs/ngen/", "catchment": {"enable": true}, "nexus": {"enable": false}}));
    let mut out_vars = vec!["Q_OUT"];
    if let Objective::KgeEt { scope, .. } = objective {
        out_vars.push("ACTUAL_ET");
        if *scope == EtScope::Total {
            out_vars.extend(["QINSUR", "SNEQV"]);
        }
    }
    real["global"]["formulations"][0]["params"]["output_variables"] = json!(out_vars);
    real["global"]["forcing"]["enable_cache"] = json!(true);
    let glob_form = real["global"]["formulations"][0].clone();
    let forcing = real["global"]["forcing"].clone();
    let mut cats = serde_json::Map::new();
    for (i, c) in b.catchments.iter().enumerate() {
        let mut form = glob_form.clone();
        for m in form["params"]["modules"].as_array_mut().ok_or("modules")? {
            let p = m["params"].as_object_mut().ok_or("module params")?;
            if let Some(Value::String(ic)) = p.get("init_config") {
                let s = ic.replace("{{id}}", &c.id);
                p.insert("init_config".into(), json!(s));
            }
            let mt = p.get("model_type_name").and_then(|v| v.as_str()).unwrap_or("").to_string();
            let mut set = |name: &str, v: f64| {
                let mp = p.entry("model_params").or_insert_with(|| json!({}));
                mp[name] = json!(v);
            };
            for (col, v) in fixed.get(&c.id).into_iter().flatten() {
                if let Some((model, name)) = col.split_once('.') {
                    if model == mt {
                        set(name, *v);
                    }
                }
            }
            for (j, col) in space.columns.iter().enumerate() {
                let (model, name) = col.split_once('.').unwrap();
                if model == mt {
                    set(name, best[i][j]);
                }
            }
        }
        cats.insert(c.id.clone(), json!({"formulations": [form], "forcing": forcing.clone()}));
    }
    real["catchments"] = Value::Object(cats);
    std::fs::write(path, serde_json::to_string_pretty(&real).unwrap()).map_err(|e| e.to_string())
}

#[cfg(test)]
mod tests {
    #[test]
    fn epoch_roundtrip() {
        for t in ["2019-09-30 23:00:00", "2016-10-01 00:00:00", "2000-02-29 12:34:56"] {
            assert_eq!(super::fmt_epoch(crate::bundle::epoch_s(t).unwrap()), t);
        }
    }
}
