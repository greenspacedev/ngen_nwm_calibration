"""X3.15 pipeline-structure variants 3 and 4 (docs/layers/L3_method.md): calibrating Noah against flow.

Starts from a finished ngencal basin run of the current design (v0: stage 1 Noah vs NWM SWE where
gated in, then CFE in the Rust kernel), made with this commit, and adds:

  v3  second round: Noah's snow parameters calibrated against flow + ET (kge_et) with the coupled
      model (bmi-driver, Noah + C CFE) and CFE fixed at v0's values, warm-started from stage 1;
      then CFE recalibrated in the kernel on the new Noah outputs (same budget as v0).
  v4  joint: Noah's snow parameters and all CFE parameters in one coupled DDS search against
      flow + ET, cold start from the defaults.

Each arm ends with the same scoring as variant_sweep.py: a bundle made with the arm's Noah values,
the arm's CFE values scored by the kernel in the calibration and held-out windows. Output per arm:
<out>/<arm>/<gage>/{config.toml, best_params.csv, noah_params.csv, score_calib.csv, score_valid.csv,
log.txt}, a summary.csv row per gage, and bundle/ (deleted unless --keep-bundle). Arms: v0 (the
base run rescored the same way), v3_s<seed>, v4_s<seed>. scripts/optimizer_compare.py and
scripts/scorecard.py (--bundle-from needs the bundle) read these folders.

    python scripts/experiments/X3.15/structure_runner.py GAGE --variant v3 --seed 1 \
        --workspace ~/cal/ngencal/workspace --base-run x315-GAGE --out ~/cal/structure/x315

The base run: `ngencal basin GAGE --name x315-GAGE --params <all 13> --iterations 500 --seeds 3`.
The coupled searches use calibrate.py (DDS, lockstep over catchments, one model run per iteration),
with CAL_NATIVE_ENGINE set for the native engine.
"""

import argparse
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import time
import tomllib
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO))
from ngencal.method import to_toml  # noqa: E402

NOAH_VARS = ("QINSUR", "EVAPOTRANS", "SNEQV")
VALID = ("2019-10-01", "2021-09-30 23:00")


def calib_module():
    """scripts/calibrate.py as a module (reads CAL_NATIVE_ENGINE at import)."""
    spec = importlib.util.spec_from_file_location("calibrate", REPO / "scripts" / "calibrate.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def sh(cmd, log: Path, env=None):
    with open(log, "a") as f:
        f.write("$ " + " ".join(map(str, cmd)) + "\n")
        f.flush()
        t0 = time.time()
        r = subprocess.run([str(c) for c in cmd], stdout=f, stderr=subprocess.STDOUT, env=env)
        f.write(f"# exit {r.returncode} after {time.time() - t0:.0f}s\n")
    if r.returncode != 0:
        raise RuntimeError(f"{Path(str(cmd[1])).name} failed (exit {r.returncode}); see {log}")


def noah_pass(C, base: Path, noah_csv: Path, tag: str, threads: int, log: Path) -> Path:
    """Coupled pass over the full period with the Noah values of noah_csv (blank = template), f64
    outputs QINSUR / EVAPOTRANS / SNEQV, like ngencal's model_pass. Uses the base run's work copy."""
    w = base / "work"
    template, area = C.load_template(w)
    cats = list(area.index)
    real_path, orig = w / "config" / "realization.json", w / "config" / "realization.template.json"
    if not orig.exists():
        shutil.copy(real_path, orig)
    template = json.loads(orig.read_text())
    fixed = C.load_fixed(noah_csv, cats, [])
    C.write_realization(template, cats, np.empty((len(cats), 0)), C.ParamSpace({}), real_path,
                        output_variables=NOAH_VARS, fixed=fixed)
    out_rel = f"outputs/{tag}"
    real = json.loads(real_path.read_text())
    real["output_format"], real["output_root"] = "f64", out_rel
    real_path.write_text(json.dumps(real, indent=1))
    out = w / out_rel
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    try:
        C.run_bmi_driver(w, C.BMI_DRIVER_IMAGE, threads, log)
    finally:
        shutil.copy(orig, real_path)
    return out


def noah_columns(bp: pd.DataFrame) -> pd.DataFrame:
    return bp[["cat_id"] + [c for c in bp.columns if c.startswith("NoahOWP.")]]


def score_arm(a, C, base: Path, arm: str, cfe_params: Path, noah_csv: Path | None, cfg0: dict, t0: float,
              extra: dict):
    """Bundle with the arm's Noah values, kernel scores of its CFE values, summary row."""
    gd = Path(a.out).expanduser() / arm / a.gage
    gd.mkdir(parents=True, exist_ok=True)
    log = gd / "log.txt"
    cfg = json.loads(json.dumps(cfg0))
    if noah_csv is not None:
        cfg["run"]["fixed_params"] = str(noah_csv)
    else:
        cfg["run"].pop("fixed_params", None)
    cfg_f = gd / "config.toml"
    cfg_f.write_text(f"# X3.15 arm {arm}, base run {base}\n" + to_toml(cfg))
    if noah_csv is not None:
        noah = noah_pass(C, base, noah_csv, f"x315_{arm}", a.threads, log)
    else:
        noah = base / "work" / "outputs" / "noah_baseline"
    b = gd / "bundle"
    if b.exists():
        shutil.rmtree(b)
    sh([sys.executable, REPO / "rust" / "validation" / "make_bundle.py", cfg_f, noah, b], log)
    if noah_csv is not None:
        shutil.rmtree(noah)  # the bundle holds what scoring needs
    if cfe_params is None:  # recalibrate CFE in the kernel, as ngencal does (seeds 1..3, best per catchment)
        per = []
        for s in range(1, a.cfe_seeds + 1):
            sd = gd / f"cfe_seed{s}"
            if sd.exists():
                shutil.rmtree(sd)
            sh([a.kernel, "calibrate", cfg_f, "--bundle", b, "--name", f"cfe_seed{s}", "--out-root", gd, "--repo", "/",
                "--seed", s, "--iterations", a.cfe_iterations, "--threads", a.threads], log)
            per.append(pd.read_csv(sd / "best_params.csv").assign(seed=s))
            (sd / "history.csv").unlink(missing_ok=True)
            for f in (sd / "checkpoint").glob("*.f64"):
                f.unlink()
        best = (pd.concat(per).sort_values("kge", ascending=False).groupby("cat_id", sort=False).head(1)
                .drop(columns="seed").sort_values("cat_id"))
        cfe_params = gd / "best_params.csv"
        best.to_csv(cfe_params, index=False)
    elif cfe_params != gd / "best_params.csv":
        shutil.copy(cfe_params, gd / "best_params.csv")
    scores = {}
    for w, (s0, s1) in {"calib": (cfg["run"]["score_start"], cfg["run"]["score_end"]), "valid": VALID}.items():
        f = gd / f"score_{w}.csv"
        sh([a.kernel, "score", "--bundle", b, "--config", cfg_f, "--params", gd / "best_params.csv",
            "--start", s0, "--end", s1, "--out", f], log)
        scores[w] = pd.read_csv(f).set_index("cat_id")
    tc = pd.read_csv(Path(cfg["run"]["nwm_dir"]) / "target_check.csv").set_index("divide_id")["flag"]
    ok = [c for c in scores["valid"].index if not bool(tc.get(c, True))]
    row = {"gage": a.gage, "arm": arm, "catchments": len(scores["valid"]), "scored": len(ok),
           "kge_calib": round(float(scores["calib"].loc[ok, "kge"].median()), 4),
           "kge_valid": round(float(scores["valid"].loc[ok, "kge"].median()), 4),
           "et_ratio_valid": round(float(scores["valid"].loc[ok, "et_ratio_cfe"].median()), 4),
           "seconds": round(time.time() - t0, 1), **extra}
    summ = Path(a.out).expanduser() / arm / "summary.csv"
    pd.DataFrame([row]).to_csv(summ, mode="a", header=not summ.exists(), index=False)
    if not a.keep_bundle:
        shutil.rmtree(b)
    print(f"{a.gage} {arm}: calib {row['kge_calib']:.3f} valid {row['kge_valid']:.3f} ET {row['et_ratio_valid']:.2f} "
          f"({row['seconds']:.0f}s)", flush=True)


def coupled_search(a, base: Path, cfg0: dict, params: dict, name: str, iterations: int, fixed: Path | None,
                   init_from: Path | None) -> Path:
    """calibrate.py, coupled Noah + CFE, flow + ET; returns its best_params.csv."""
    rc = cfg0["run"]
    run = {"basin": str(a.basin), "nwm_dir": rc["nwm_dir"], "target": "flow",
           "score_start": rc["score_start"], "score_end": rc["score_end"], "iterations": iterations,
           "seed": a.seed, "procs": a.threads, "engine": "bmi-driver", "image": rc.get("image", "awiciroh/ngiab"),
           "objective": rc["objective"], "et_weight": rc["et_weight"], "et_tolerance": rc["et_tolerance"],
           "dds_r": rc["dds_r"]}
    if fixed is not None:
        run["fixed_params"] = str(fixed)
    if init_from is not None:
        run["init_from"] = str(init_from)
    root = Path(a.out).expanduser() / "_coupled" / a.gage
    root.mkdir(parents=True, exist_ok=True)
    cfg_f = root / f"{name}.toml"
    cfg_f.write_text(f"# X3.15 coupled search {name}\n" + to_toml({"run": run, "params": params}))
    rd = root / name
    if (rd / "best_params.csv").exists():
        return rd / "best_params.csv"
    if rd.exists():
        shutil.rmtree(rd)  # an unfinished search of this script
    env = dict(os.environ)
    if a.native_engine:
        env["CAL_NATIVE_ENGINE"] = a.native_engine
    sh([sys.executable, REPO / "scripts" / "calibrate.py", cfg_f, "--name", name, "--out-root", root], root / f"{name}.log",
       env=env)
    shutil.rmtree(rd / "ngiab", ignore_errors=True)  # its copy of the basin
    return rd / "best_params.csv"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("gage")
    ap.add_argument("--variant", choices=["v0", "v3", "v4"], required=True)
    ap.add_argument("--seed", type=int, default=1, help="seed of the coupled search")
    ap.add_argument("--workspace", required=True)
    ap.add_argument("--base-run", help="ngencal run name (default x315-<gage>)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--noah-iterations", type=int, default=300, help="v3: coupled Noah-vs-flow iterations")
    ap.add_argument("--joint-iterations", type=int, default=1502, help="v4: coupled joint iterations (+1 start)")
    ap.add_argument("--cfe-iterations", type=int, default=500)
    ap.add_argument("--cfe-seeds", type=int, default=3)
    ap.add_argument("--threads", type=int, default=4)
    ap.add_argument("--kernel", default=str(REPO / "rust" / "target" / "release" / "cfe-calib"))
    ap.add_argument("--native-engine", default=os.environ.get("CAL_NATIVE_ENGINE"),
                    help="native engine folder (default $CAL_NATIVE_ENGINE; unset = Docker)")
    ap.add_argument("--keep-bundle", action="store_true")
    a = ap.parse_args()
    if a.native_engine:
        os.environ["CAL_NATIVE_ENGINE"] = a.native_engine
    C = calib_module()

    ws = Path(a.workspace).expanduser()
    base = ws / "runs" / (a.base_run or f"x315-{a.gage}")
    st = json.loads((base / "state.json").read_text())
    if st["steps"].get("evaluate", {}).get("status") != "done":
        sys.exit(f"{base}: the base ngencal run isn't finished")
    a.basin = ws / "basins" / f"gage-{a.gage}_WY2017-2021"
    if not (a.basin / "config" / "realization.json").exists():
        sys.exit(f"{a.basin}: no NGIAB folder")
    cfg0 = tomllib.loads((base / "stage2_all.toml").read_text())
    method = tomllib.loads((base / "method.toml").read_text())
    noah_space = method["snow"]["params"]  # {"NoahOWP": {...}}: stage 1's parameters and ranges
    t0 = time.time()
    snow_done = st["steps"].get("snow", {}).get("status") == "done"
    stage1 = base / "stage1" / "best_params.csv"

    if a.variant == "v0":
        noah = None
        if snow_done:
            noah = Path(a.out).expanduser() / "v0" / a.gage / "noah_params.csv"
            noah.parent.mkdir(parents=True, exist_ok=True)
            noah_columns(pd.read_csv(stage1)).to_csv(noah, index=False)
        score_arm(a, C, base, "v0", base / "best_params.csv", noah, cfg0, t0, {"stage1": snow_done})
    elif a.variant == "v3":
        # Noah vs flow + ET with CFE fixed at v0's values; warm start from stage 1 where it ran
        bp = coupled_search(a, base, cfg0, noah_space, f"v3_noah_s{a.seed}", a.noah_iterations,
                            fixed=base / "best_params.csv", init_from=base / "best_params.csv")
        arm = f"v3_s{a.seed}"
        noah = Path(a.out).expanduser() / arm / a.gage / "noah_params.csv"
        noah.parent.mkdir(parents=True, exist_ok=True)
        noah_columns(pd.read_csv(bp)).to_csv(noah, index=False)
        score_arm(a, C, base, arm, None, noah, cfg0, t0, {"coupled_iterations": a.noah_iterations})
    else:
        # joint: Noah snow + all CFE parameters, cold start
        params = {"NoahOWP": noah_space["NoahOWP"], "CFE": cfg0["params"]["CFE"]}
        bp = coupled_search(a, base, cfg0, params, f"v4_joint_s{a.seed}", a.joint_iterations, fixed=None, init_from=None)
        arm = f"v4_s{a.seed}"
        gd = Path(a.out).expanduser() / arm / a.gage
        gd.mkdir(parents=True, exist_ok=True)
        joint = pd.read_csv(bp)
        noah = gd / "noah_params.csv"
        noah_columns(joint).to_csv(noah, index=False)
        cfe = gd / "best_params.csv"
        joint[["cat_id", "kge"] + [c for c in joint.columns if c.startswith("CFE.")]].to_csv(cfe, index=False)
        score_arm(a, C, base, arm, cfe, noah, cfg0, t0, {"coupled_iterations": a.joint_iterations})


if __name__ == "__main__":
    main()
