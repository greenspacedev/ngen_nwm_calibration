"""Steps on the Rust CFE kernel (cfe-calib), which runs CFE from the bundle's saved Noah outputs:
screen     Morris screening of the method's CFE parameters; keeps the influential ones
calibrate  DDS per catchment with the kept parameters, one run per seed; per catchment the
           seed with the best calibration score is kept
"""

import json
import shutil
import subprocess
import sys

import numpy as np
import pandas as pd

from .. import ui
from ..engine import calib_lib, cfe_calib
from ..paths import SCRIPTS
from ..pipeline import Run, sh
from .model import stage2_config


def kernel(run: Run):
    x = cfe_calib()
    if not x:
        raise SystemExit("cfe-calib not found: run `ngencal setup` (needs cargo) or set NGENCAL_CFE_CALIB")
    return x


def bundle_cats(run: Run) -> list:
    return [c["id"] for c in json.loads((run.dir / "bundle" / "meta.json").read_text())["catchments"]]


def score(run: Run, cfg, params_csv, start: str, end: str, out) -> pd.DataFrame:
    """Per catchment: kge (flow vs NWM target), et_ratio_cfe, score (the config's objective)."""
    cmd = [kernel(run), "score", "--bundle", run.dir / "bundle", "--config", cfg, "--params", params_csv,
           "--start", start, "--end", end, "--out", out]
    r = subprocess.run(list(map(str, cmd)), capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"cfe-calib score failed: {r.stderr.strip()[-400:]}")
    return pd.read_csv(out)


# ---------------------------------------------------------------- screen
def screen(run: Run):
    sc, allp = run.method["screen"], run.method["calibrate"]["params"]["CFE"]
    if sc.get("params"):  # a fixed list (--params, or [screen].params in the method)
        names = list(sc["params"])
        bad = [n for n in names if n not in allp]
        if bad:
            raise SystemExit(f"--params: {', '.join(bad)} not in the method's CFE parameters ({', '.join(allp)})")
        return "skipped", f"fixed list: {', '.join(names)}", {"selected": names}
    if not sc["enabled"]:
        return "skipped", f"disabled in the method: calibrating all {len(allp)} parameters", {"selected": list(allp)}
    sys.path.insert(0, str(SCRIPTS))
    import screen_morris as SM  # noqa: E402
    C = calib_lib(run.engine)
    space = C.ParamSpace({"CFE": allp})
    cats = bundle_cats(run)
    cfg = run.dir / "stage2_all.toml"
    p = run.method["period"]
    d = run.dir / "screen"
    if d.exists():
        shutil.rmtree(d)  # this run's earlier screening (it takes seconds; redo it whole)
    d.mkdir()
    k, r = len(space.names), int(sc["trajectories"])
    pts, order, sign, delta = SM.make_design(len(cats), k, r, int(sc["levels"]), np.random.default_rng(int(sc["seed"])))
    np.savez(d / "design.npz", points=pts, order=order, sign=sign, delta=delta, names=np.array(space.columns()))
    n_steps = r * (k + 1)
    SM.METRICS = ["kge_b", "kge"]  # the kernel's score gives flow KGE only; analyze() ranks on kge_b
    m = np.full((n_steps, len(cats), len(SM.METRICS)), np.nan)
    for s in range(n_steps):
        t, j = divmod(s, k + 1)
        vals = space.from_unit(pts[:, t, j, :])
        pc = d / "point.csv"
        pd.DataFrame(vals, columns=space.columns(), index=pd.Index(cats, name="cat_id")).to_csv(pc)
        res = score(run, cfg, pc, p["calib_start"], p["calib_end"], d / "point_score.csv").set_index("cat_id").reindex(cats)
        kge = res["kge"].to_numpy(dtype=float)
        kb = np.where(np.isfinite(kge), kge / (2 - kge), -1.0)
        m[s, :, 0], m[s, :, 1] = kb, kge
        ui.progress(f"screen: {s + 1}/{n_steps} points")
    np.savez(d / "metrics.npz", m=m)
    for f in ("point.csv", "point_score.csv"):
        (d / f).unlink()
    summ, _ = SM.analyze(d, space, cats)
    rank = summ[summ.metric == "kge_b"].sort_values("median_mu_star", ascending=False)
    top = float(rank.median_mu_star.iloc[0])
    keep = rank[rank.median_mu_star >= float(sc["keep_frac"]) * top].param.tolist()
    for prm in rank.param:
        if len(keep) >= int(sc["keep_min"]):
            break
        if prm not in keep:
            keep.append(prm)
    names = [c.split(".", 1)[1] for c in keep]
    (d / "selected.txt").write_text("\n".join(names) + "\n")
    ui.detail("ranking (median mu*, bounded KGE): " + ", ".join(
        f"{r_.param.split('.', 1)[1]} {r_.median_mu_star:.3f}" for r_ in rank.itertuples()))
    return "done", f"kept {len(names)} of {k}: {', '.join(names)}", {"selected": names}


# ---------------------------------------------------------------- calibrate
def calibrate(run: Run):
    cm = run.method["calibrate"]
    names = run.info("screen").get("selected") or list(cm["params"]["CFE"])
    params = {n: cm["params"]["CFE"][n] for n in names}
    cfg = stage2_config(run, params, "stage2")
    out_root = run.dir / "calibrate"
    seeds = list(range(1, int(cm["seeds"]) + 1))
    per_seed = {}
    for s in seeds:
        name = f"seed{s}"
        sd = out_root / name
        if (sd / "best_params.csv").exists():
            per_seed[s] = pd.read_csv(sd / "best_params.csv")
            continue
        cmd = [kernel(run), "calibrate", cfg, "--bundle", run.dir / "bundle", "--out-root", out_root, "--name", name,
               "--seed", s, "--iterations", int(cm["iterations"]), "--threads", run.threads]
        if sd.exists():
            cmd.append("--resume")
        sh(cmd, run.dir / "logs" / f"calibrate_{name}.log", progress_prefix=f"calibrate seed {s}")
        per_seed[s] = pd.read_csv(sd / "best_params.csv")
    # per catchment, the seed with the best calibration-window score
    stack = pd.concat([df.assign(seed=s) for s, df in per_seed.items()])
    best = stack.sort_values("kge", ascending=False).groupby("cat_id", sort=False).head(1).set_index("cat_id")
    best = best.reindex(per_seed[seeds[0]].cat_id)
    best.reset_index().drop(columns="seed").to_csv(run.dir / "best_params.csv", index=False)
    best[["seed"]].to_csv(run.dir / "best_seed.csv")
    med = {s: float(df.kge.median()) for s, df in per_seed.items()}
    spread = f"; seeds {min(med.values()):.2f}-{max(med.values()):.2f}" if len(seeds) > 1 else ""
    return "done", (f"{len(names)} params, {cm['iterations']} iterations x {len(seeds)} seed(s); "
                    f"median calibration score {float(best.kge.median()):.2f}{spread}"), {"seed_medians": med}
