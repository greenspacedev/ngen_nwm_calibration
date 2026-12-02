"""Calibration-method variants across finished ngencal runs, with the Rust kernel only.

For each run folder (an ngencal `basin` run with a bundle), build a variant of its stage-2 config,
calibrate on the run's existing bundle (seconds per basin), and score the calibration and held-out
windows with the kernel (bit-identical to the C model for Schaake CFE). No model runs, no copies of
basin data: each variant costs a few MB per basin.

    python scripts/variant_sweep.py --runs <ngencal workspace>/runs --glob 'sweep-*' \
        --variant wide --base stage2 --param refkdt=0.1,8 --param max_gw_storage=0.01,0.5 \
        --out <variants folder>

The brief's all-13 results: --variant all13_500x3 --base stage2_all --iterations 500 --seeds 3.

Variant knobs:
  --base stage2|stage2_all   the run's screened config, or all 13 CFE parameters
  --param NAME=LO,HI[,log]   set or add a CFE parameter range (e.g. pet_multiplier=0.3,1.5)
  --widen NAME=LO,HI[,log]   new range for a parameter only where the base config calibrates it
  --drop NAME                remove a parameter from the calibration
  --set KEY=VALUE            override a [run] key (et_tolerance=0.2, wy_volume_weight=0.5, ...)
  --iterations N, --seeds K  DDS budget; with K > 1 the best seed per catchment is kept (as ngencal)
  --seed-start S             first seed (default 1); --seed-start 2 --seeds 1 gives an independent replicate
  --split dev|confirm|all    only the basins on that side of the dev/confirm split (--split-file)
  --set optimizer=nsga2      search: dds (default), nsga2, nsga2_mo, padds (see rust/cfe-calib/src/optim.rs);
                             --set pop_size=N for NSGA-II; the budget is still --iterations + 1 evaluations
  --prune                    delete each seed's history.csv and checkpoint data once read (large budgets)

Writes <out>/<variant>/<gage>/{config.toml, seed*/, best_params.csv, score_calib.csv,
score_valid.csv} and appends one row per basin to <out>/<variant>/summary.csv: medians over
QA-passing catchments of flow KGE vs NWM (calib, valid) and of CFE ET / NWM ET (valid).
"""

import argparse
import json
import subprocess
import sys
import time
import tomllib
from pathlib import Path

import pandas as pd

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
from ngencal.method import to_toml  # noqa: E402

VALID = ("2019-10-01", "2021-09-30 23:00")


def num(s: str):
    return float(s) if any(c in s for c in ".eE") else int(s)


def parse_val(v: str):
    if v.lower() in ("true", "false"):
        return v.lower() == "true"
    try:
        return num(v)
    except ValueError:
        return v


def variant_config(base: dict, a) -> dict:
    cfg = json.loads(json.dumps(base))  # deep copy
    cfe = cfg["params"]["CFE"]
    for p in a.param:
        name, rng = p.split("=", 1)
        parts = rng.split(",")
        cfe[name] = [float(parts[0]), float(parts[1])] + (["log"] if len(parts) > 2 and parts[2] == "log" else [])
    for p in a.widen:  # only parameters the base config already calibrates
        name, rng = p.split("=", 1)
        if name in cfe:
            parts = rng.split(",")
            cfe[name] = [float(parts[0]), float(parts[1])] + (["log"] if len(parts) > 2 and parts[2] == "log" else [])
    for name in a.drop:
        cfe.pop(name, None)
    for kv in a.set:
        k, v = kv.split("=", 1)
        cfg["run"][k] = parse_val(v)
    return cfg


def run(cmd, log: Path):
    with open(log, "a") as f:
        f.write("$ " + " ".join(map(str, cmd)) + "\n")
        f.flush()
        r = subprocess.run([str(c) for c in cmd], stdout=f, stderr=subprocess.STDOUT)
    if r.returncode != 0:
        raise RuntimeError(f"{cmd[1]} failed (exit {r.returncode}); see {log}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--runs", required=True)
    ap.add_argument("--glob", default="sweep-*")
    ap.add_argument("--variant", required=True)
    ap.add_argument("--base", choices=["stage2", "stage2_all"], default="stage2")
    ap.add_argument("--param", action="append", default=[])
    ap.add_argument("--widen", action="append", default=[], help="NAME=LO,HI: new range, only where already calibrated")
    ap.add_argument("--drop", action="append", default=[])
    ap.add_argument("--set", action="append", default=[])
    ap.add_argument("--iterations", type=int)
    ap.add_argument("--seeds", type=int, default=1)
    ap.add_argument("--seed-start", type=int, default=1, help="first seed (noise-floor runs: --seed-start 2 --seeds 1)")
    ap.add_argument("--split", choices=["dev", "confirm", "all"], default="all")
    ap.add_argument("--split-file", help="CSV gage,split (dev/confirm)")
    ap.add_argument("--exclude", nargs="*", default=[])
    ap.add_argument("--cfe-calib", default=str(REPO / "rust" / "target" / "release" / "cfe-calib"))
    ap.add_argument("--threads", type=int, default=0)
    ap.add_argument("--prune", action="store_true", help="delete history.csv and checkpoint data per seed")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()

    out = Path(a.out).expanduser() / a.variant
    out.mkdir(parents=True, exist_ok=True)
    (out / "variant.json").write_text(json.dumps(vars(a), indent=1))
    split = {}
    if a.split_file:
        s = pd.read_csv(a.split_file, dtype=str)
        split = dict(zip(s.gage, s.split))
    summary = out / "summary.csv"
    done = set(pd.read_csv(summary, dtype={"gage": str}).gage) if summary.exists() else set()

    for rd in sorted(Path(a.runs).expanduser().glob(a.glob)):
        st_f = rd / "state.json"
        if not st_f.exists():
            continue
        st = json.loads(st_f.read_text())
        g = st["gage"]
        if st["steps"].get("evaluate", {}).get("status") != "done" or g in a.exclude or g in done:
            continue
        if a.split != "all" and split.get(g) != a.split:
            continue
        base_f = rd / f"{a.base}.toml"
        if not base_f.exists() or not (rd / "bundle" / "meta.json").exists():
            print(f"{g}: no {base_f.name} or bundle, skipped")
            continue
        t0 = time.time()
        gd = out / g
        gd.mkdir(exist_ok=True)
        log = gd / "log.txt"
        cfg = variant_config(tomllib.loads(base_f.read_text()), a)
        if a.iterations:
            cfg["run"]["iterations"] = a.iterations
        cfg_f = gd / "config.toml"
        cfg_f.write_text(f"# variant {a.variant} of {base_f}\n" + to_toml(cfg))
        per = []
        for s in range(a.seed_start, a.seed_start + a.seeds):
            sd = gd / f"seed{s}"
            if not (sd / "best_params.csv").exists():
                run([a.cfe_calib, "calibrate", cfg_f, "--bundle", rd / "bundle", "--name", f"seed{s}",
                     "--out-root", gd, "--repo", "/", "--seed", s, "--threads", a.threads], log)
            per.append(pd.read_csv(sd / "best_params.csv").assign(seed=s))
            if a.prune:
                (sd / "history.csv").unlink(missing_ok=True)
                for f in (sd / "checkpoint").glob("*.f64"):
                    f.unlink()
        best = (pd.concat(per).sort_values("kge", ascending=False).groupby("cat_id", sort=False).head(1)
                .drop(columns="seed").sort_values("cat_id"))
        best.to_csv(gd / "best_params.csv", index=False)
        scores = {}
        for w, (t_a, t_b) in {"calib": (cfg["run"]["score_start"], cfg["run"]["score_end"]), "valid": VALID}.items():
            f = gd / f"score_{w}.csv"
            run([a.cfe_calib, "score", "--bundle", rd / "bundle", "--config", cfg_f, "--params", gd / "best_params.csv",
                 "--start", t_a, "--end", t_b, "--out", f], log)
            scores[w] = pd.read_csv(f).set_index("cat_id")
        tc = pd.read_csv(Path(cfg["run"]["nwm_dir"]) / "target_check.csv").set_index("divide_id")["flag"]
        ok = [c for c in scores["valid"].index if not bool(tc.get(c, True))]
        row = {"gage": g, "variant": a.variant, "catchments": len(scores["valid"]), "scored": len(ok),
               "kge_calib": round(float(scores["calib"].loc[ok, "kge"].median()), 4),
               "kge_valid": round(float(scores["valid"].loc[ok, "kge"].median()), 4),
               "et_ratio_valid": round(float(scores["valid"].loc[ok, "et_ratio_cfe"].median()), 4),
               "n_params": len(cfg["params"]["CFE"]), "seconds": round(time.time() - t0, 1)}
        pd.DataFrame([row]).to_csv(summary, mode="a", header=not summary.exists(), index=False)
        print(f"{g}: calib {row['kge_calib']:.3f}  valid {row['kge_valid']:.3f}  ET {row['et_ratio_valid']:.2f}  "
              f"({row['seconds']:.0f}s)", flush=True)


if __name__ == "__main__":
    main()
