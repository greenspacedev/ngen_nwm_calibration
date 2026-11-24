"""Morris elementary-effects screening of Noah-OWP + CFE parameters against NWM.

Each catchment gets its own Morris trajectories, and one ngen run evaluates the current point of
every catchment's trajectory at once (catchments don't interact without routing). So the cost is
trajectories * (n_params + 1) ngen runs, regardless of the number of catchments.

Usage (from the nwm-calibration directory):
    uv run --no-project --with "pandas,numpy,xarray,netcdf4" python scripts/screen_morris.py \
        config/screen_gage-10154200.toml [--name RUN_NAME] [--resume] [--analyze-only]

Writes to runs/<name>/:
    design.npz              trajectories (unit cube), parameter order, step signs
    metrics.npz             metrics for every completed step (resume point)
    steps.log               timing per step
    sensitivity_per_catchment.csv   mu*, mu, sigma per (catchment, parameter, metric)
    sensitivity_summary.csv         basin-wide ranking (median and mean mu* across catchments)

Metrics per catchment (vs NWM qSfcLatRunoff + qBucket, scoring window only):
    kge_b  bounded KGE, KGE / (2 - KGE), in (-1, 1]; robust to the huge negative KGEs extreme
           parameters produce, so it is the ranking metric
    kge, r (correlation), alpha (std ratio), beta (mean ratio), mean_q (m3/s)
"""

import argparse
import json
import shutil
import sys
import time
import tomllib
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from calibrate import ROOT, ParamSpace, load_target, load_template, read_sim, run_model, write_realization  # noqa: E402

METRICS = ["kge_b", "kge", "r", "alpha", "beta", "mean_q"]


def metrics(sim: np.ndarray, obs: np.ndarray) -> np.ndarray:
    """(time, n_cat) -> (n_cat, len(METRICS)); NaN where a catchment's simulation is missing."""
    out = np.full((sim.shape[1], len(METRICS)), np.nan)
    ok = ~np.isnan(sim).any(axis=0)
    s, o = sim[:, ok], obs[:, ok]
    ms, mo, ss, so = s.mean(0), o.mean(0), s.std(0), o.std(0)
    with np.errstate(divide="ignore", invalid="ignore"):
        r = ((s - ms) * (o - mo)).mean(0) / (ss * so)
        alpha, beta = ss / so, ms / mo
        kge = 1 - np.sqrt((r - 1) ** 2 + (alpha - 1) ** 2 + (beta - 1) ** 2)
    kge = np.where(np.isfinite(kge), kge, -np.inf)  # constant simulation -> worst score
    out[ok] = np.column_stack([kge / (2 - kge), kge, r, alpha, beta, ms])
    out[ok, 0] = np.where(np.isneginf(kge), -1.0, out[ok, 0])
    return out


def make_design(n_cat, k, r, levels, rng):
    """Morris trajectories in the unit cube (Morris 1991).
    Returns points (n_cat, r, k+1, k), order (n_cat, r, k) = parameter moved at each step,
    sign (n_cat, r, k) = +1/-1 direction of that move."""
    delta = levels / (2 * (levels - 1))
    grid = np.arange(levels) / (levels - 1)
    pts = np.empty((n_cat, r, k + 1, k))
    order = np.empty((n_cat, r, k), int)
    sign = np.empty((n_cat, r, k))
    for c in range(n_cat):
        for t in range(r):
            x = grid[rng.integers(0, levels, k)]
            pts[c, t, 0] = x
            perm = rng.permutation(k)
            order[c, t] = perm
            for j, i in enumerate(perm):
                # move up if there is room, else down; random direction when both are possible
                up_ok, down_ok = x[i] + delta <= 1 + 1e-9, x[i] - delta >= -1e-9
                d = (1 if rng.random() < 0.5 else -1) if (up_ok and down_ok) else (1 if up_ok else -1)
                x = x.copy()
                x[i] = np.clip(x[i] + d * delta, 0.0, 1.0)
                pts[c, t, j + 1] = x
                sign[c, t, j] = d
    return pts, order, sign, delta


def analyze(run_dir: Path, space: ParamSpace, cats):
    d = np.load(run_dir / "design.npz")
    m = np.load(run_dir / "metrics.npz")["m"]  # (steps_done, n_cat, n_metrics)
    order, sign, delta = d["order"], d["sign"], float(d["delta"])
    k = order.shape[2]
    n_traj_done = m.shape[0] // (k + 1)
    if n_traj_done == 0:
        sys.exit("no complete trajectory yet")
    names = space.columns()
    rows = []
    for c, cat in enumerate(cats):
        ee = {(names[i], met): [] for i in range(k) for met in METRICS}
        for t in range(n_traj_done):
            f = m[t * (k + 1):(t + 1) * (k + 1), c, :]  # (k+1, n_metrics)
            for j in range(k):
                i = order[c, t, j]
                e = (f[j + 1] - f[j]) / (sign[c, t, j] * delta)
                for mi, met in enumerate(METRICS):
                    ee[(names[i], met)].append(e[mi])
        for (p, met), v in ee.items():
            v = np.asarray(v, float)
            v = v[np.isfinite(v)]
            rows.append(dict(cat_id=cat, param=p, metric=met, n=len(v),
                             mu_star=np.abs(v).mean() if len(v) else np.nan,
                             mu=v.mean() if len(v) else np.nan,
                             sigma=v.std(ddof=1) if len(v) > 1 else np.nan))
    per = pd.DataFrame(rows)
    per.to_csv(run_dir / "sensitivity_per_catchment.csv", index=False)

    summ = (per.groupby(["metric", "param"])
               .agg(median_mu_star=("mu_star", "median"), mean_mu_star=("mu_star", "mean"),
                    median_mu=("mu", "median"), median_sigma=("sigma", "median"))
               .reset_index())
    # rank within each metric; fraction of catchments where the parameter is in that catchment's top 10
    per["rank"] = per.groupby(["cat_id", "metric"])["mu_star"].rank(ascending=False)
    top = per.assign(top10=per["rank"] <= 10).groupby(["metric", "param"])["top10"].mean().rename("frac_cats_top10")
    summ = summ.merge(top.reset_index(), on=["metric", "param"])
    summ["rank"] = summ.groupby("metric")["median_mu_star"].rank(ascending=False).astype(int)
    summ = summ.sort_values(["metric", "rank"])
    summ.to_csv(run_dir / "sensitivity_summary.csv", index=False)
    return summ, n_traj_done


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("config")
    ap.add_argument("--name")
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--analyze-only", action="store_true")
    args = ap.parse_args()

    cfg_path = Path(args.config).resolve()
    cfg = tomllib.loads(cfg_path.read_text())
    rc, mc = cfg["run"], cfg["morris"]
    name = args.name or f"{cfg_path.stem}_{time.strftime('%Y%m%d-%H%M')}"
    run_dir = ROOT / "runs" / name
    work = run_dir / "ngiab"
    basin = ROOT / rc["basin"]
    space = ParamSpace(cfg["params"])
    template, area = load_template(basin)
    cats = list(area.index)
    k, r = len(space.names), int(mc["trajectories"])

    if args.analyze_only:
        summ, n = analyze(run_dir, space, cats)
        print(f"{n} trajectories per catchment analyzed")
        print(summ[summ.metric == "kge_b"].to_string(index=False))
        return

    if args.resume:
        m = list(np.load(run_dir / "metrics.npz")["m"])
        d = np.load(run_dir / "design.npz")
        pts = d["pts"]
    else:
        if run_dir.exists():
            sys.exit(f"{run_dir} exists; use --resume or a different --name")
        run_dir.mkdir(parents=True)
        shutil.copytree(basin, work, ignore=shutil.ignore_patterns("raw_gridded_data.nc"))
        for sub in ("ngen", "troute", "bmi-driver"):
            dd = work / "outputs" / sub
            dd.mkdir(parents=True, exist_ok=True)
            for f in dd.iterdir():
                f.unlink()
        shutil.copy(cfg_path, run_dir / "config.toml")
        rng = np.random.default_rng(mc["seed"])
        pts, order, sign, delta = make_design(len(cats), k, r, int(mc["levels"]), rng)
        np.savez(run_dir / "design.npz", pts=pts, order=order, sign=sign, delta=delta,
                 params=np.array(space.columns()), cats=np.array(cats))
        m = []

    idx = pd.date_range(rc["score_start"], rc["score_end"], freq="h")
    obs = load_target(ROOT / rc["nwm_dir"], cats, idx)
    n_steps = r * (k + 1)
    log = open(run_dir / "steps.log", "a")
    print(f"== {name}: {len(cats)} catchments, {k} params, {r} trajectories -> {n_steps} ngen runs", flush=True)

    for s in range(len(m), n_steps):
        t, j = divmod(s, k + 1)
        vals = space.from_unit(pts[:, t, j, :])
        write_realization(template, cats, vals, space, work / "config" / "realization.json")
        t_run, failed = run_model(work, rc, cats, run_dir / "ngen_last.log", allow_fail=True)
        sim = read_sim(work, cats, area, idx, missing_ok=True, engine=rc.get("engine", "ngen"))
        m.append(metrics(sim, obs))
        np.savez(run_dir / "metrics.npz", m=np.array(m))
        nan = int(np.isnan(m[-1][:, 0]).sum())
        line = (f"step {s + 1:4d}/{n_steps} (traj {t + 1}, pt {j})  ngen {t_run:5.1f}s  "
                f"median kge_b {np.nanmedian(m[-1][:, 0]):.3f}  failed {len(failed)}  nan {nan}")
        print(line, flush=True)
        log.write(line + ("  " + ",".join(failed) if failed else "") + "\n")
        log.flush()

    summ, n = analyze(run_dir, space, cats)
    print(f"done: {n} trajectories per catchment")
    print(summ[summ.metric == "kge_b"].to_string(index=False))


if __name__ == "__main__":
    main()
