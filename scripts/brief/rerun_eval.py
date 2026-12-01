"""Evaluate a kernel-only variant (variant_sweep.py output) with the real model, like ngencal's evaluate.

For each basin: one bmi-driver pass with the variant's best_params (and the sweep run's stage-1 snow
values) in a separate work folder (config copied, forcings/metadata symlinked; the sweep run is not
touched). Writes <out>/<gage>/:
  basin_hourly.csv   unrouted basin sums: nwm, sweep (the sweep's calibrated pass), variant
  per_catchment.csv  held-out and calibration KGE vs NWM per catchment from the model run
  eval.json          daily + hourly KGE vs USGS (held-out), and the kernel-vs-model check
Model output CSVs are deleted after reading (disk).

usage (repo root, ngencal environment):
  python scripts/brief/rerun_eval.py --workspace <ngencal workspace> --variant <variant_sweep output> \
      --out <eval folder>
"""

import argparse
import json
import os
import shutil
import sys
import tomllib
from pathlib import Path

import numpy as np
import pandas as pd

os.environ.setdefault("CAL_NATIVE_ENGINE", str(Path(os.environ.get("NGENCAL_ENGINE", "~/.ngencal/engine")).expanduser().resolve()))
sys.path.insert(0, str(Path.home() / "cal/ngencal/scripts"))
import calibrate as C  # noqa: E402

sys.path.insert(0, str(Path(__file__).parent))
from usgs_hourly import fetch_iv, kge  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workspace", required=True)
    ap.add_argument("--variant", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--threads", type=int, default=8)
    ap.add_argument("--only", nargs="*")
    a = ap.parse_args()
    ws, V, OUT = Path(a.workspace), Path(a.variant), Path(a.out)
    for vd in sorted(p for p in V.iterdir() if (p / "best_params.csv").exists()):
        g = vd.name
        if a.only and g not in a.only:
            continue
        o = OUT / g
        if (o / "eval.json").exists():
            continue
        R = ws / "runs" / f"sweep-{g}"
        try:
            method = tomllib.loads((R / "method.toml").read_text())
            p = method["period"]
            full = pd.date_range(p["calib_start"], p["valid_end"], freq="h")
            _, area = C.load_template(R / "work")
            cats = list(area.index)
            # separate work folder
            w = o / "work"
            if w.exists():
                shutil.rmtree(w)
            (w / "outputs" / "bmi-driver").mkdir(parents=True)
            shutil.copytree(R / "work" / "config", w / "config")
            for d in ("forcings", "metadata"):
                (w / d).symlink_to((R / "work" / d).resolve())
            cfg = tomllib.loads((vd / "config.toml").read_text())
            best = pd.read_csv(vd / "best_params.csv").set_index("cat_id").reindex(cats)
            names = [c.split(".", 1)[1] for c in best.columns if c.startswith("CFE.")]
            space = C.ParamSpace({"CFE": {n: cfg["params"]["CFE"][n] for n in names}})
            values = best[[f"CFE.{n}" for n in names]].to_numpy()
            st = json.loads((R / "state.json").read_text())
            fixed = (C.load_fixed(R / "stage1" / "best_params.csv", cats, [])
                     if st["steps"].get("snow", {}).get("status") == "done" else None)
            template = json.loads((w / "config" / "realization.template.json").read_text())
            C.write_realization(template, cats, values, space, w / "config" / "realization.json",
                                output_variables=("Q_OUT",), fixed=fixed)
            secs = C.run_bmi_driver(w, method["engine"]["bmi_driver_image"], a.threads, o / "bmi_driver.log")
            sim = pd.DataFrame(C.read_sim(w, cats, area, full, engine="bmi-driver"), index=full, columns=cats)
            sweep = pd.DataFrame(C.read_sim(R / "work", cats, area, full, engine="bmi-driver"), index=full, columns=cats)
            obs = pd.DataFrame(C.load_target(ws / "data/nwm" / f"gage-{g}_WY2017-2021", cats, full), index=full, columns=cats)
            shutil.rmtree(w)  # model CSVs: hundreds of MB per basin

            win = {"calib": (p["calib_start"], p["calib_end"]), "valid": (p["valid_start"], p["valid_end"])}
            per = pd.DataFrame({"cat_id": cats} | {
                f"kge_{k}_{t}": [kge(s.loc[lo:hi, c].to_numpy(), obs.loc[lo:hi, c].to_numpy()) for c in cats]
                for k, (lo, hi) in win.items() for t, s in (("variant", sim), ("sweep", sweep))})
            per.to_csv(o / "per_catchment.csv", index=False)
            basin = pd.DataFrame({"nwm": obs.sum(1), "sweep": sweep.sum(1), "variant": sim.sum(1)})
            basin.to_csv(o / "basin_hourly.csv")

            vs, ve = win["valid"]
            out = {"gage": g, "model_seconds": round(secs, 1), "catchments": len(cats)}
            # kernel vs model: the variant's kernel held-out KGE should match the model's
            kv = pd.read_csv(vd / "score_valid.csv")
            kcol = next(c for c in ("flow_kge", "kge") if c in kv)
            m = per.set_index("cat_id")["kge_valid_variant"].reindex(kv.cat_id).to_numpy()
            out["kernel_vs_model_kge_diff_median"] = float(np.nanmedian(np.abs(m - kv[kcol].to_numpy())))
            bv = basin.loc[vs:ve]
            daily_f = ws / "data/usgs" / f"usgs_{g}_daily_cms.csv"
            if daily_f.exists():
                ud = pd.read_csv(daily_f, index_col=0, parse_dates=True)["q_cms"].loc[vs:ve]
                out["usgs_daily"] = {k: kge(bv[k].resample("D").mean().reindex(ud.index).to_numpy(), ud.to_numpy())
                                     for k in bv}
            iv = fetch_iv(g, pd.Timestamp(vs).strftime("%Y-%m-%dT%H:%M:%SZ"),
                          (pd.Timestamp(ve) - pd.Timedelta("1h")).strftime("%Y-%m-%dT%H:%M:%SZ"),
                          ws / "data/usgs" / f"usgs_{g}_iv_cms.csv")
            if iv is not None:
                uh = iv.resample("h", label="right", closed="right").mean().reindex(bv.index)
                out["usgs_hourly"] = {k: kge(bv[k].to_numpy(), uh.to_numpy()) for k in bv}
            (o / "eval.json").write_text(json.dumps(out, indent=1, default=float))
            print(g, json.dumps(out, default=float), flush=True)
        except Exception as ex:
            o.mkdir(parents=True, exist_ok=True)
            print(g, "FAILED", type(ex).__name__, ex, flush=True)


if __name__ == "__main__":
    main()
