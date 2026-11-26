"""Phase 3 parity: stage 2 with the Rust DDS vs the Python harness, six basins.

Parameter sets per basin (all CFE stage 2, same config, Noah at the same stage-1 values):
    py_s1      runs/stage2_<g>              (calibrate.py, seed 1; the existing runs)
    py_s2      runs/py_stage2_s2_<g>        (calibrate.py, seed 2)
    rust_s1..5 runs/rust_stage2_<g>_s<k>    (cfe-calib calibrate, seeds 1-5)

Every set is scored with the kernel (`cfe-calib score`, bit-identical to C CFE) per catchment, over
the held-out years (WY2020-21) and the calibration window: flow KGE vs the NWM target and CFE ET /
NWM ET. Medians leave out flagged targets (results/basins/<g>.json). The parity rule (decision 12
in rust/DECISIONS.md, fixed before the runs): per basin and metric,
    |mean(rust) - mean(python)| <= max(0.02, |py_s1 - py_s2|, 2 * sd(rust seeds)).
If runs/<run>/eval/per_catchment.csv exists (evaluate.py), its validation median KGE is reported
too.

Usage (repo root): uv run --no-project --with pandas,numpy python rust/validation/parity.py
Writes results/cfe_rust/parity.csv and prints the tables.
"""

import io
import json
import subprocess
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[2]
CLI = REPO / "rust" / "target" / "release" / "cfe-calib"
BASINS = {"10154200": "Provo UT", "04296000": "Black R VT", "12020000": "Chehalis WA",
          "03180500": "Greenbrier WV", "05592050": "Robinson Ck IL", "02450250": "Sipsey AL"}
WINDOWS = {"valid": ("2019-10-01", "2021-09-30 23:00"), "calib": ("2017-10-01", "2019-09-30 23:00")}
RUST_SEEDS = [1, 2, 3, 4, 5]


def sets(g):
    out = {"py_s1": f"stage2_{g}", "py_s2": f"py_stage2_s2_{g}"}
    out.update({f"rust_s{k}": f"rust_stage2_{g}_s{k}" for k in RUST_SEEDS})
    return out


def score(g, run, window):
    start, end = WINDOWS[window]
    r = subprocess.run([str(CLI), "score", "--bundle", f"runs/bundles/stage2_{g}", "--config",
                        f"runs/stage2_{g}/config.toml", "--params", f"runs/{run}/best_params.csv",
                        "--start", start, "--end", end], cwd=REPO, capture_output=True, text=True, check=True)
    return pd.read_csv(io.StringIO(r.stdout))


def eval_median(run, flagged):
    p = REPO / "runs" / run / "eval" / "per_catchment.csv"
    if not p.exists():
        return np.nan
    pc = pd.read_csv(p)
    pc = pc[(pc.params == "calibrated") & (pc.period == "validation") & ~pc.cat_id.isin(flagged)]
    return pc.KGE.median()


def main():
    rows = []
    for g, name in BASINS.items():
        flagged = json.loads((REPO / "results" / "basins" / f"{g}.json").read_text()).get("flagged_targets", [])
        for tag, run in sets(g).items():
            if not (REPO / "runs" / run / "best_params.csv").exists():
                continue
            r = {"basin": name, "gage": g, "set": tag, "run": run}
            for w in WINDOWS:
                s = score(g, run, w)
                s = s[~s.cat_id.isin(flagged)]
                r[f"kge_{w}"] = s.kge.median()
                r[f"et_ratio_{w}"] = s.et_ratio_cfe.median()
            r["eval_kge_valid"] = eval_median(run, flagged)
            rows.append(r)
    d = pd.DataFrame(rows)
    out = REPO / "results" / "cfe_rust"
    out.mkdir(parents=True, exist_ok=True)
    d.to_csv(out / "parity.csv", index=False)

    verdict = []
    for g, name in BASINS.items():
        b = d[d.gage == g]
        py, ru = b[b.set.str.startswith("py")], b[b.set.str.startswith("rust")]
        if len(py) < 2 or len(ru) < 2:
            continue
        v = {"basin": name}
        ok_all = True
        for m in ("kge_valid", "et_ratio_valid"):
            diff = ru[m].mean() - py[m].mean()
            noise = max(0.02, abs(py[m].iloc[0] - py[m].iloc[1]), 2 * ru[m].std(ddof=1))
            ok = abs(diff) <= noise
            ok_all &= ok
            v[f"{m} py s1/s2"] = f"{py[m].iloc[0]:.3f} / {py[m].iloc[1]:.3f}"
            v[f"{m} rust mean±sd"] = f"{ru[m].mean():.3f} ± {ru[m].std(ddof=1):.3f}"
            v[f"{m} diff (allowed)"] = f"{diff:+.3f} ({noise:.3f})"
        v["parity"] = "yes" if ok_all else "NO"
        verdict.append(v)
    pd.set_option("display.width", 250)
    pd.set_option("display.max_columns", 30)
    print(d.drop(columns=["run", "gage"]).round(3).to_string(index=False))
    print()
    print(pd.DataFrame(verdict).to_string(index=False))
    pd.DataFrame(verdict).to_csv(out / "parity_verdict.csv", index=False)


if __name__ == "__main__":
    main()
