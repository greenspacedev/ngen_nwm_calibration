"""Make a results folder for the brief from a calibration variant (e.g. all 13 CFE parameters, 500 x 3).

The brief's scripts (collect.py and the figures/tables built on it) read sweep run folders. This writes
<out>/sweep-<gage>/ for every basin with the variant's results in the sweep's formats, so the same
scripts build the brief from the variant without changes:

  eval_per_catchment.csv  baseline rows from the sweep; calibrated rows = the variant's model run
                          (rerun_eval.py per_catchment.csv, kge_*_variant)
  eval.json               the sweep's, with catchment_kge_median.*_calibrated recomputed over the
                          QA-passing catchments, usgs_daily_kge_valid.calibrated from the variant, and
                          usgs_hourly_kge_valid {nwm, calibrated} added (rerun_eval.py)
  best_params.csv         the variant's (best seed per catchment)
  state.json              the sweep's, with screen.selected = the variant's calibrated parameters
everything else is a symlink to the sweep's file; _targets is a symlink.

usage: overlay_variant.py <sweep results> --variant <synced variant dir> --eval <rerun_eval dir> --out <dir>
"""

import argparse
import json
import shutil
import tomllib
from pathlib import Path

import pandas as pd

REPLACED = {"eval_per_catchment.csv", "eval.json", "best_params.csv", "state.json"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("root")
    ap.add_argument("--variant", required=True)
    ap.add_argument("--eval", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    root, var, ev, out = (Path(p).resolve() for p in (a.root, a.variant, a.eval, a.out))
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    (out / "_targets").symlink_to(root / "_targets")
    n = 0
    for d in sorted(root.glob("sweep-*")):
        g = d.name.removeprefix("sweep-")
        o = out / d.name
        o.mkdir()
        for f in d.iterdir():
            if f.name not in REPLACED:
                (o / f.name).symlink_to(f)
        if not (ev / g / "eval.json").exists():  # no variant run (e.g. never evaluated): keep the sweep's
            for f in REPLACED:
                if (d / f).exists():
                    (o / f).symlink_to(d / f)
            continue
        tc = pd.read_csv(root / "_targets" / g / "target_check.csv").set_index("divide_id")["flag"]
        pc = pd.read_csv(d / "eval_per_catchment.csv")
        vc = pd.read_csv(ev / g / "per_catchment.csv").set_index("cat_id")
        cal = pc.variant == "calibrated"
        pc.loc[cal, "kge"] = [vc.at[c, f"kge_{w}_variant"] for c, w in zip(pc.cat_id[cal], pc.window[cal])]
        pc.to_csv(o / "eval_per_catchment.csv", index=False)

        e = json.loads((d / "eval.json").read_text())
        ve = json.loads((ev / g / "eval.json").read_text())
        ok = ~vc.index.map(tc).fillna(True).astype(bool)
        for w in ("calib", "valid"):
            e["catchment_kge_median"][f"{w}_calibrated"] = round(float(vc.loc[ok, f"kge_{w}_variant"].median()), 3)
        if "usgs_daily_kge_valid" in e and ve.get("usgs_daily"):
            e["usgs_daily_kge_valid"]["calibrated"] = round(ve["usgs_daily"]["variant"], 3)
        if ve.get("usgs_hourly"):
            e["usgs_hourly_kge_valid"] = {"nwm": round(ve["usgs_hourly"]["nwm"], 3),
                                          "calibrated": round(ve["usgs_hourly"]["variant"], 3)}
        e.pop("et_ratio_valid_median", None)  # not recomputed for the variant
        (o / "eval.json").write_text(json.dumps(e, indent=1))

        shutil.copy(var / g / "best_params.csv", o / "best_params.csv")
        st = json.loads((d / "state.json").read_text())
        params = list(tomllib.loads((var / g / "config.toml").read_text())["params"]["CFE"])
        st["steps"]["screen"]["selected"] = params
        (o / "state.json").write_text(json.dumps(st, indent=1))
        n += 1
    print(f"{out}: {n} basins from the variant")


if __name__ == "__main__":
    main()
