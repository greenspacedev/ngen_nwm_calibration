"""Run a vpu_run.py work folder one block at a time to the end, so bundles don't pile up on disk.

vpu_run.py `all` builds every block's bundle before calibrating (~2 MB per catchment, ~29 GB for VPU
06). This finishes each block before the next: targets -> Noah pass -> bundle -> cfe-calib with K seeds
(best seed per catchment by the calibration objective, as ngencal does) -> kernel evaluation of the
calibration and held-out windows (calibrated and template CFE) -> clean up. Seed histories are
gzipped and checkpoints removed. Optional disk guards, measured as the size of the home folder (off by
default): --keep-bundles-below deletes a finished block's bundle once usage passes it, and --stop-above
stops before the next block. The VPU 06 run used 138 and 147 GB on a 175 GB budget. Resumable:
finished blocks (eval_calibrated_valid.csv) are skipped, an interrupted seed resumes from its checkpoint.

At the end: classify (catchments.csv), merged best_params.csv, eval_per_catchment.csv and
eval_kernel_<window>.csv in vpu_run.py's formats, and a summary line.

usage (repo root; set CAL_NATIVE_ENGINE to use a native bmi-driver instead of Docker):
  python rust/validation/vpu_blockwise.py <work> --seeds 3 --valid-start 2019-10-01 \
      --valid-end "2021-09-30 23:00" --procs 16 --threads 16
"""

import argparse
import gzip
import shutil
import subprocess
import sys
import time
import tomllib
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import vpu_run as V  # noqa: E402


def home_gb() -> float:
    out = subprocess.run(["du", "-sk", str(Path.home())], capture_output=True, text=True).stdout.split()[0]
    return int(out) / 1024 ** 2


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("work")
    ap.add_argument("--seeds", type=int, default=3)
    ap.add_argument("--valid-start", required=True)
    ap.add_argument("--valid-end", required=True)
    ap.add_argument("--procs", type=int, default=16)
    ap.add_argument("--threads", type=int, default=16)
    ap.add_argument("--keep-bundles-below", type=float, help="GB under ~ above which finished bundles are deleted")
    ap.add_argument("--stop-above", type=float, help="GB under ~ above which the run stops before the next block")
    a = ap.parse_args()
    a.clean_noah, a.fix_gw_init = True, False
    work = Path(a.work).resolve()
    s = V.load(work)
    rc = tomllib.loads((V.REPO / s["config"]).read_text())["run"]
    windows = {"calib": (rc["score_start"], rc["score_end"]), "valid": (a.valid_start, a.valid_end)}
    run_dir = V.run_dir(s)
    t_all = time.time()
    for i, b in enumerate(s["blocks"]):
        bd = run_dir / "blocks" / b
        if (bd / "eval_calibrated_valid.csv").exists():
            continue
        if a.stop_above is not None and (gb := home_gb()) > a.stop_above:
            V.log(f"STOP before {b}: ~ is {gb:.1f} GB (> {a.stop_above})")
            sys.exit(2)
        t0 = time.time()
        lg = work / "logs" / f"{b}.log"
        for st, fn in (("targets", V.step_targets), ("noah", V.step_noah), ("bundle", V.step_bundle)):
            if not V.done(s, work, b, st):
                t = time.time()
                fn(s, work, b, a)
                V.log(f"{b} {st}: {time.time() - t:.0f} s")
        bundle = work / "bundles" / b
        m_form = s.get("surface") == "m"
        sin = bd / "surface"
        if m_form and not (sin / "member_m.csv").exists():
            # D1.6 form m inputs for this block: components, clusters, flag (vs the block's median)
            bd.mkdir(parents=True, exist_ok=True)
            V.run([sys.executable, V.REPO / "scripts" / "surface_groups.py", bundle, sin, "--nwm",
                   V.nwm_dir(s, work, b), "--basin", V.REPO / s["basin"], "--member-lambdas"], lg)
        per, obj = [], {}
        for sd in range(1, a.seeds + 1):
            name = f"seed{sd}"
            if not (bd / name / "best_params.csv").exists():
                t = time.time()
                bd.mkdir(parents=True, exist_ok=True)
                if m_form:
                    cmd = [V.CFE_CALIB, "cluster", V.REPO / s["config"], "--bundle", bundle, "--inputs", sin,
                           "--lambdas", sin / "lambda_none.csv", "--member-lambdas", sin / "member_m.csv",
                           "--out", bd / name, "--seed", sd, "--threads", a.threads, "--repo", V.REPO]
                else:
                    cmd = [V.CFE_CALIB, "calibrate", V.REPO / s["config"], "--bundle", bundle, "--name", name,
                           "--out-root", bd, "--seed", sd, "--threads", a.threads]
                    if (bd / name / "checkpoint").exists():
                        cmd.append("--resume")
                V.run(cmd, lg)
                V.log(f"{b} {name}: {time.time() - t:.0f} s")
            per.append(pd.read_csv(bd / name / "best_params.csv", dtype={"cat_id": str}).assign(seed=sd))
            if m_form:
                obj[sd] = pd.read_csv(bd / name / "cluster_objective.csv", dtype={"group": str}).set_index("group")
        stack = pd.concat(per)
        best = stack.sort_values("kge", ascending=False).groupby("cat_id", sort=False).head(1).set_index("cat_id")
        if m_form:
            # a cluster with flagged members keeps one seed for all of them (best cluster objective)
            g = pd.read_csv(sin / "groups.csv", dtype={"cat_id": str, "group": str}).set_index("cat_id")
            o = pd.DataFrame({sd: d.objective for sd, d in obj.items()})
            lam = obj[1].lambda_mean
            st = stack.set_index("cat_id")
            for grp, sd in o.loc[lam[lam > 0].index].idxmax(axis=1).items():
                mem = g.index[g.group == grp].intersection(best.index)
                rows = st[st.seed == sd].loc[mem]
                best.loc[mem, rows.columns] = rows
        best = best.reset_index().sort_values("cat_id")
        best[["cat_id", "seed"]].to_csv(bd / "best_seed.csv", index=False)
        best.drop(columns="seed").to_csv(bd / "best_params.csv", index=False)
        base = bd / "baseline_params.csv"
        base.write_text("cat_id\n" + "\n".join(pd.read_csv(work / "blocks" / f"{b}.csv", dtype=str)["cat_id"]) + "\n")
        for w, (w0, w1) in windows.items():
            for variant, params in (("baseline_cfe", base), ("calibrated", bd / "best_params.csv")):
                V.run([V.CFE_CALIB, "score", "--bundle", bundle, "--config", V.REPO / s["config"], "--params", params,
                       "--start", w0, "--end", w1, "--out", bd / f"eval_{variant}_{w}.csv"], lg)
        for sd in range(1, a.seeds + 1):  # disk: histories gzipped, checkpoints gone
            h = bd / f"seed{sd}" / "history.csv"
            if h.exists():
                with open(h, "rb") as fi, gzip.open(str(h) + ".gz", "wb") as fo:
                    shutil.copyfileobj(fi, fo)
                h.unlink()
            shutil.rmtree(bd / f"seed{sd}" / "checkpoint", ignore_errors=True)
        if a.keep_bundles_below is not None and (gb := home_gb()) > a.keep_bundles_below:
            shutil.rmtree(bundle)
            V.log(f"{b}: bundle deleted (~ at {gb:.1f} GB)")
        v = pd.read_csv(bd / "eval_calibrated_valid.csv")
        V.log(f"{b} done ({i + 1}/{len(s['blocks'])}) in {time.time() - t0:.0f} s; held-out median KGE (all cats) "
              f"{v['kge'].median():.3f}")

    # merged outputs in vpu_run.py's formats
    V.cmd_classify(argparse.Namespace(work=str(work)))
    bds = [run_dir / "blocks" / b for b in s["blocks"]]
    pd.concat([pd.read_csv(d / "best_params.csv", dtype={"cat_id": str}) for d in bds]).sort_values("cat_id") \
        .to_csv(run_dir / "best_params.csv", index=False)
    pd.concat([pd.read_csv(d / "best_seed.csv", dtype={"cat_id": str}) for d in bds]).to_csv(run_dir / "best_seed.csv", index=False)
    shutil.copy(V.REPO / s["config"], run_dir / "config.toml")
    rows, kern = [], {}
    for w in windows:
        for variant in ("baseline_cfe", "calibrated"):
            t = pd.concat([pd.read_csv(d / f"eval_{variant}_{w}.csv", dtype={"cat_id": str}) for d in bds])
            rows.append(pd.DataFrame({"variant": variant, "window": w, "cat_id": t["cat_id"], "kge": t["kge"]}))
            if variant == "calibrated":
                kern[w] = t.sort_values("cat_id")
                kern[w].to_csv(run_dir / f"eval_kernel_{w}.csv", index=False)
    per = pd.concat(rows)
    per.to_csv(run_dir / "eval_per_catchment.csv", index=False)
    cc = pd.read_csv(run_dir / "catchments.csv", dtype={"cat_id": str}).set_index("cat_id")
    ok = set(cc.index[~cc["flag"].astype(bool)])

    def med(v, w):
        x = per[(per.variant == v) & (per.window == w) & per.cat_id.isin(ok)]
        return x.kge.median()
    V.log(f"VPU DONE in {(time.time() - t_all) / 60:.0f} min: {len(per) // 4} catchments, {len(ok)} unflagged; median flow "
          f"KGE vs NWM calib {med('baseline_cfe', 'calib'):.3f} -> {med('calibrated', 'calib'):.3f}, valid "
          f"{med('baseline_cfe', 'valid'):.3f} -> {med('calibrated', 'valid'):.3f}; classes {cc['class'].value_counts().to_dict()}")


if __name__ == "__main__":
    main()
