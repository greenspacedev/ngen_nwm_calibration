"""Input bundle for the Rust calibration kernel (cfe-calib), from a calibration config and saved
Noah outputs. Phase 2 reads the Noah series from the golden data; phase 4 will write the same
bundle from a Noah-only bmi-driver pass.

Bundle layout (<out>/), format cfe-bundle-2:
    meta.json    per catchment: id, area_km2, CFE .ini text, et_obs_mm, p_win_mm; plus start time,
                 n_steps, the config's score window as step indices k0..k1 (inclusive), basin,
                 the template's global CFE model_params and the config's fixed_params (which Noah
                 parameters the Noah series were made with). Floats are repr strings so Rust reads
                 exactly these values.
    noah.f64     little-endian f64, [cat][QINSUR, EVAPOTRANS, SNEQV][n_steps]
    series.f64   little-endian f64, [cat][OBS, ET_NWM, PRECIP][n_steps], for scoring any window:
                 OBS     NWM qSfcLatRunoff + qBucket at each step's time (m3/s; NaN where missing)
                 ET_NWM  NWM ET_3h (mm) at the step of its valid time, 0 elsewhere
                 PRECIP  AORC precipitation of the forcing row at the step's time (mm; drives
                         the step to the next hour)

Window sums use calibrate.py's own functions so the objectives match its definitions:
    et_obs_mm = NWM ET_3h summed over (score_start, score_end]   (load_land)
    p_win_mm  = AORC precipitation over the same steps          (load_precip)

Usage (repo root):
    uv run --no-project --with "pandas,numpy,xarray,netcdf4" python rust/validation/make_bundle.py \
        runs/stage2_10154200/config.toml runs/golden_cfe_v1/gage-10154200/stage2/run runs/bundles/stage2_10154200
"""

import argparse
import json
import sys
import tomllib
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts"))
import xarray as xr  # noqa: E402
from calibrate import load_land, load_precip, load_target, load_template  # noqa: E402

NOAH = ["QINSUR", "EVAPOTRANS", "SNEQV"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("config", help="calibration config (TOML): basin, nwm_dir, score window")
    ap.add_argument("noah_dir", help="directory of <cat>.f64/.json with QINSUR, EVAPOTRANS, SNEQV columns")
    ap.add_argument("out")
    args = ap.parse_args()

    rc = tomllib.loads((REPO / args.config).read_text())["run"]
    basin = REPO / rc["basin"]
    nwm = REPO / rc["nwm_dir"]
    noah_dir = REPO / args.noah_dir
    out = REPO / args.out
    if out.exists():
        sys.exit(f"{out} exists")

    template, area = load_template(basin)
    cats = list(area.index)
    if "select_metrics" in rc:
        sys.exit("select_query configs are not supported yet")
    start = pd.Timestamp(template["time"]["start_time"])
    idx = pd.date_range(rc["score_start"], rc["score_end"], freq="h")
    k0 = int((idx[0] - start) / pd.Timedelta("1h"))
    k1 = int((idx[-1] - start) / pd.Timedelta("1h"))

    obs = load_target(nwm, cats, idx)
    if np.isnan(obs).any():
        sys.exit("NWM target has gaps in the scoring window")
    land = load_land(nwm, cats)
    et_obs = land["ET_3h"].sel(time=slice(idx[0] + pd.Timedelta("1s"), idx[-1])).sum("time").values
    p_win = load_precip(basin, cats, idx)

    series, n_steps = [], None
    for c in cats:
        meta = json.loads((noah_dir / f"{c}.json").read_text())
        a = np.fromfile(noah_dir / f"{c}.f64", dtype="<f8").reshape(len(meta["columns"]), meta["n_steps"])
        if meta["start_epoch"] != int(start.timestamp()) or meta["interval"] != 3600:
            sys.exit(f"{c}: Noah series start/interval doesn't match the template")
        n_steps = meta["n_steps"] if n_steps is None else min(n_steps, meta["n_steps"])
        series.append(np.stack([a[meta["columns"].index(v)] for v in NOAH]))
    if n_steps <= k1:
        sys.exit(f"Noah series has {n_steps} steps; the score window ends at step {k1}")

    # full-period series for scoring other windows (held-out evaluation)
    full = pd.date_range(start, periods=n_steps, freq="h")
    obs_full = load_target(nwm, cats, full)  # NaN where NWM has no value
    if not np.array_equal(obs_full[k0:k1 + 1], obs, equal_nan=True):
        sys.exit("full-period target disagrees with the window target")
    et_full = np.zeros((n_steps, len(cats)))
    et3 = land["ET_3h"].transpose("time", "cat_id").values
    for i, t in enumerate(pd.DatetimeIndex(land.time.values)):
        k = int((t - start) / pd.Timedelta("1h"))
        if 0 <= k < n_steps:
            et_full[k] = et3[i]
    pr_full = np.full((n_steps, len(cats)), np.nan)
    with xr.open_dataset(basin / "forcings" / "forcings.nc") as fz:
        ids = [str(i) for i in fz["ids"].values]
        tf = pd.to_datetime(fz["Time"].isel({fz["Time"].dims[0]: 0}).values, unit="s")
        ap = fz["APCP_surface"].values
        pos = [ids.index(c) for c in cats]
        for j, t in enumerate(tf):
            k = int((t - start) / pd.Timedelta("1h"))
            if 0 <= k < n_steps:
                pr_full[k] = ap[pos, j]
    tmpl_cfe = {}
    for m in template["global"]["formulations"][0]["params"]["modules"]:
        if m["params"]["model_type_name"] == "CFE":
            tmpl_cfe = {k: repr(float(v)) for k, v in m["params"].get("model_params", {}).items()}

    out.mkdir(parents=True)
    with open(out / "noah.f64", "wb") as f:
        for s in series:
            f.write(np.ascontiguousarray(s[:, :n_steps], dtype="<f8").tobytes())
    with open(out / "series.f64", "wb") as f:
        for i in range(len(cats)):
            f.write(np.ascontiguousarray(np.stack([obs_full[:, i], et_full[:, i], pr_full[:, i]]), dtype="<f8").tobytes())
    ini_dir = basin / "config" / "cat_config" / "CFE"
    meta = {
        "format": "cfe-bundle-2",
        "config": str(args.config),
        "basin": rc["basin"],
        "fixed_params": rc.get("fixed_params"),
        "template_cfe_params": tmpl_cfe,
        "noah_dir": str(args.noah_dir),
        "start_time": start.strftime("%Y-%m-%d %H:%M:%S"),
        "n_steps": int(n_steps),
        "score_start": idx[0].strftime("%Y-%m-%d %H:%M:%S"),
        "score_end": idx[-1].strftime("%Y-%m-%d %H:%M:%S"),
        "k0": k0,
        "k1": k1,
        "noah_vars": NOAH,
        "catchments": [
            {
                "id": c,
                "area_km2": repr(float(area[c])),
                "et_obs_mm": repr(float(et_obs[i])),
                "p_win_mm": repr(float(p_win[i])),
                "ini": (ini_dir / f"{c}.ini").read_text(),
            }
            for i, c in enumerate(cats)
        ],
    }
    (out / "meta.json").write_text(json.dumps(meta, indent=1))
    print(f"{out}: {len(cats)} catchments, {n_steps} steps, window {k0}..{k1}")


if __name__ == "__main__":
    main()
