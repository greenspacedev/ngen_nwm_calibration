"""Search effort, separated into iterations and seeds, from variant_sweep.py runs.

For each basin of a multi-seed long run (e.g. b5_it2000s3: 2000 DDS iterations x 3 seeds), this scores:
  long:sK@N   seed K's best parameters after N iterations of the long run (N in --checkpoints and the
              full run), rebuilt from history.csv (DDS's best-so-far is an anytime result)
  long:best3  the best seed per catchment by calibration objective (= the variant's own result)
and, from single-seed short runs (--short: one variant folder per seed, e.g. b1_control b6_seed2
b6_seed3), the same for the short budget:
  short:sK    each replicate
  short:best3 best of the replicates per catchment by calibration objective

Every set is scored with the kernel on the calibration window and on WY2020-21. Output: one row per
(gage, set, window, cat_id) in <out>/search_matrix.csv (QA flag included), so medians and paired
differences can be computed per band afterwards.

usage: search_matrix.py --variants ~/cal/variants --long b5_it2000s3 --short b1_control b6_seed2 b6_seed3
           --runs ~/cal/ngencal/workspace/runs --cfe-calib <binary> --out ~/cal/research/search
"""

import argparse
import subprocess
import tomllib
from pathlib import Path

import pandas as pd

VALID = ("2019-10-01", "2021-09-30 23:00")


def score(binary, bundle, cfg, params, t0, t1, out):
    subprocess.run([binary, "score", "--bundle", bundle, "--config", cfg, "--params", params,
                    "--start", t0, "--end", t1, "--out", out], check=True, capture_output=True)
    return pd.read_csv(out)


def best_at(history: Path, n: int) -> pd.DataFrame:
    """Best-so-far parameters per catchment after iteration n (iterations 0..n)."""
    h = pd.read_csv(history)
    h = h[h.iteration <= n]
    cols = [c for c in h.columns if c.startswith("CFE.")]
    idx = h.groupby("cat_id", sort=False)["kge"].idxmax()  # first max = DDS's best (strict > update)
    return h.loc[idx, ["cat_id", "kge"] + cols].reset_index(drop=True)


def best_of(frames: list[pd.DataFrame]) -> pd.DataFrame:
    return (pd.concat(frames).sort_values("kge", ascending=False, kind="stable")
            .groupby("cat_id", sort=False).head(1).sort_values("cat_id"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--variants", required=True)
    ap.add_argument("--long", required=True)
    ap.add_argument("--short", nargs="+", required=True)
    ap.add_argument("--checkpoints", nargs="*", type=int, default=[250, 500, 1000])
    ap.add_argument("--runs", required=True)
    ap.add_argument("--cfe-calib", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    V = Path(a.variants).expanduser()
    out = Path(a.out).expanduser()
    out.mkdir(parents=True, exist_ok=True)
    res_f = out / "search_matrix.csv"
    done = set(pd.read_csv(res_f, dtype={"gage": str}).gage) if res_f.exists() else set()
    for gd in sorted((V / a.long).iterdir()):
        g = gd.name
        if not (gd / "score_valid.csv").exists() or g in done:
            continue
        if not all((V / s / g / "best_params.csv").exists() for s in a.short):
            print(f"{g}: short runs incomplete, skipped", flush=True)
            continue
        bundle = Path(a.runs).expanduser() / f"sweep-{g}" / "bundle"
        cfg_f = gd / "config.toml"
        cfg = tomllib.loads(cfg_f.read_text())
        n_long = int(cfg["run"]["iterations"])
        windows = {"calib": (cfg["run"]["score_start"], cfg["run"]["score_end"]), "valid": VALID}
        tc = pd.read_csv(Path(cfg["run"]["nwm_dir"]) / "target_check.csv").set_index("divide_id")["flag"]
        work = out / g
        work.mkdir(exist_ok=True)
        sets = {}
        seeds = sorted(p for p in gd.glob("seed*") if (p / "history.csv").exists())
        finals = []
        for sd in seeds:
            for n in a.checkpoints + [n_long]:
                sets[f"long:{sd.name}@{n}"] = best_at(sd / "history.csv", n)
            finals.append(sets[f"long:{sd.name}@{n_long}"])
        sets["long:best3"] = best_of(finals)
        shorts = []
        for s in a.short:
            p = pd.read_csv(V / s / g / "best_params.csv")
            sets[f"short:{s}"] = p
            shorts.append(p)
        sets["short:best3"] = best_of(shorts)
        rows = []
        for name, p in sets.items():
            pf = work / (name.replace(":", "_").replace("@", "_") + ".csv")
            p.to_csv(pf, index=False)
            for w, (t0, t1) in windows.items():
                sc = score(a.cfe_calib, bundle, cfg_f, pf, t0, t1, work / f"score_{w}.tmp.csv")
                sc["gage"], sc["set"], sc["window"] = g, name, w
                sc["qa_flag"] = sc.cat_id.map(lambda c: bool(tc.get(c, True)))
                rows.append(sc)
        r = pd.concat(rows)
        r.to_csv(res_f, mode="a", header=not res_f.exists(), index=False)
        ok = r[(~r.qa_flag) & (r.window == "valid")]
        print(g, ok.groupby("set").kge.median().round(3).to_dict(), flush=True)


if __name__ == "__main__":
    main()
