#!/usr/bin/env python3
"""X2.9 / Q2.8: Xinanjiang vs Schaake surface partitioning under M4, kernel only.

Runs `cfe-calib cluster` (M4's code path, surface form m as in X3.17) on the t2m4 bundles, two arms:

  arm  .ini scheme  free params                                          iterations  seeds
  S    Schaake      M4's 13 (stage2.toml [params.CFE])                   500         1-3 (+ 4-6 for the seed noise)
  X    Xinanjiang   the 12 without refkdt (Schaake only) + a, b, x        500         1-3

S is M4 rerun on this machine through the same inputs as X ("M4r" in X3.17). X runs on a copy of the bundle
whose `.ini` text is switched to Xinanjiang (`to_xinanjiang`); the kernel reads the scheme from the .ini
exactly as C CFE does (rust/DECISIONS.md rows 25-27).

Xinanjiang ranges and template values (cited in results/x29_xinanjiang/summary.md):
  ranges   a [-0.49, 0.49], b [0.01, 1.0], x [0.01, 1.0]: the X2.4 run 7 / X2.6 E2 pilot configs
           (config/run7/xaj_s1_*.toml)
  template a -0.2, b 0.2, x 0.2, urban_decimal_fraction 0.0: the pilot .ini files (basins/gage-*_xaj);
           C CFE has no defaults and the hydrofabric .ini has no urban fraction

    xaj.py prep  --src '<main>/runs/x04_t2/t2m4-{gage}' --gages G1,G2 [--comp-from '<main>/runs/x17/in_{gage}'] --work <dir>
    xaj.py run   --work <dir> --kernel <cfe-calib> --arms S,X --seeds 1,2,3 [--gages ...] [--threads 4] [--jobs 3]
    xaj.py pick  --work <dir> --arms S,X --seeds 1,2,3 [--name ...]

`prep` per gage, into <work>/<gage>/: bundle/ and inputs/ as X3.17's pingpong.py prep (form m where the
components are available, otherwise off, identically in both arms), bundle_x/ (the Xinanjiang .ini copy),
config_{S,X}_p1.toml, and <work>/xrun/<gage>/ (bundle -> bundle_x, stage2.toml with arm X's ranges,
classify.json, method.toml) for `scorecard.py score --bundle-from`.
`pick`: X3.17's (best seed per catchment by calibration KGE column, flagged clusters by cluster objective).
"""
import argparse
import json
import re
import shutil
import sys
import tomllib
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "X3.17"))
import pingpong as pp  # noqa: E402  (write_config, local_path, run_one, pick)

XAJ_RANGES = {
    "a_Xinanjiang_inflection_point_parameter": [-0.49, 0.49],
    "b_Xinanjiang_shape_parameter": [0.01, 1.0],
    "x_Xinanjiang_shape_parameter": [0.01, 1.0],
}
XAJ_TEMPLATE = {"a": -0.2, "b": 0.2, "x": 0.2, "urban": 0.0}
SCHEME_LINE = re.compile(r"^(surface_water_partitioning_scheme|surface_partitioning_scheme)=.*$", re.M)
ARMS = ("S", "X")


def to_xinanjiang(ini: str, t: dict = XAJ_TEMPLATE) -> str:
    """Switch a CFE .ini to Xinanjiang: the scheme line becomes the scheme plus the four keys, in that order
    (C reads the keys only after the scheme line)."""
    block = (f"surface_water_partitioning_scheme=Xinanjiang\n"
             f"a_Xinanjiang_inflection_point_parameter={t['a']!r}\n"
             f"b_Xinanjiang_shape_parameter={t['b']!r}\n"
             f"x_Xinanjiang_shape_parameter={t['x']!r}\n"
             f"urban_decimal_fraction={t['urban']!r}")
    if any(k in ini for k in ("Xinanjiang_", "urban_decimal_fraction")):
        raise ValueError("ini already has Xinanjiang keys")
    out, n = SCHEME_LINE.subn(block, ini)
    if n != 1:
        raise ValueError(f"expected one scheme line, found {n}")
    return out


def prep(a):
    work = Path(a.work)
    for gage in a.gages.split(","):
        src = Path(a.src.format(gage=gage))
        d = work / gage
        for sub in ("bundle", "bundle_x", "inputs"):
            (d / sub).mkdir(parents=True, exist_ok=True)
        meta = json.loads((src / "bundle" / "meta.json").read_text())
        fx = meta.get("fixed_params")
        if fx:
            fx = pp.local_path(fx, src)
            if not Path(fx).exists():
                raise SystemExit(f"{gage}: fixed_params {fx} not found")
            meta["fixed_params"] = fx
        (d / "bundle" / "meta.json").write_text(json.dumps(meta, indent=1))
        mx = json.loads(json.dumps(meta))
        for c in mx["catchments"]:
            c["ini"] = to_xinanjiang(c["ini"])
        (d / "bundle_x" / "meta.json").write_text(json.dumps(mx, indent=1))
        for sub in ("bundle", "bundle_x"):
            for f in ("series.f64", "noah.f64"):
                link = d / sub / f
                if not link.exists():
                    link.symlink_to(src / "bundle" / f)
        # form m inputs, as pingpong.py prep
        shutil.copy(src / "surface" / "groups.csv", d / "inputs" / "groups.csv")
        shutil.copy(src / "surface" / "lambda_none.csv", d / "inputs" / "lambda_none.csv")
        mm = pd.read_csv(src / "surface" / "member_m.csv")
        n_flag = int((mm["lambda"] > 0).sum())
        comp = d / "inputs" / "components.f64"
        cf = Path(a.comp_from.format(gage=gage)) if a.comp_from else None
        size = len(meta["catchments"]) * 2 * meta["n_steps"] * 8
        if comp.exists() or comp.is_symlink():
            comp.unlink()
        if cf and (cf / "components.f64").exists() and (cf / "groups.csv").read_bytes() == (src / "surface" / "groups.csv").read_bytes() \
                and (cf / "components.f64").stat().st_size == size:
            comp.symlink_to(cf / "components.f64")
            form = "m (components from %s)" % cf
            mm.to_csv(d / "inputs" / "member_m.csv", index=False)
        else:
            np.zeros(size // 8, "<f8").tofile(comp)
            if n_flag == 0:
                form = "m (no flagged members: components unused)"
                mm.to_csv(d / "inputs" / "member_m.csv", index=False)
            else:
                form = "off (no components on this machine): member lambdas set to 0"
                mm.assign(**{"lambda": 0.0}).to_csv(d / "inputs" / "member_m.csv", index=False)
        cfg = tomllib.loads((src / "stage2.toml").read_text())
        run = dict(cfg["run"])
        if run.get("fixed_params"):
            run["fixed_params"] = meta["fixed_params"]
        params = cfg["params"]["CFE"]
        missing = set(pp.GW + pp.SURF) ^ set(params)
        if missing:
            raise SystemExit(f"{gage}: [params.CFE] differs from the 13 expected: {missing}")
        px = {k: v for k, v in params.items() if k != "refkdt"} | XAJ_RANGES
        pp.write_config(d / "config_S_p1.toml", dict(run, iterations=500), params)
        pp.write_config(d / "config_X_p1.toml", dict(run, iterations=500), px)
        # scoring folder for arm X (scorecard.py score --bundle-from)
        xr = work / "xrun" / gage
        xr.mkdir(parents=True, exist_ok=True)
        if not (xr / "bundle").exists():
            (xr / "bundle").symlink_to((d / "bundle_x").resolve())
        pp.write_config(xr / "stage2.toml", run, px)
        for f in ("classify.json", "method.toml"):
            if (src / f).exists():
                shutil.copy(src / f, xr / f)
        info = {"gage": gage, "src": str(src), "form": form, "flagged_members": n_flag, "n_cat": len(meta["catchments"]),
                "fixed_params": meta.get("fixed_params"), "xaj_template": XAJ_TEMPLATE, "xaj_ranges": XAJ_RANGES,
                "x_dropped": ["refkdt"]}
        (d / "form.json").write_text(json.dumps(info, indent=1))
        print(f"{gage}: {len(meta['catchments'])} catchments, {n_flag} flagged; form {form}")


def _patch_pp():
    pp.ITERS = {"S": [500], "X": [500]}
    # run_one passes --bundle <gage>/bundle; arm X needs bundle_x
    orig = pp.run_one

    def run_one(a, gage, arm, seed):
        if arm == "X":
            b = Path(a.work) / gage
            # pingpong.run_one hard-codes d / "bundle": run in a view where bundle -> bundle_x
            view = Path(a.work) / "xview" / gage
            view.mkdir(parents=True, exist_ok=True)
            for f in ("inputs", "init", "form.json", "config_X_p1.toml"):
                link = view / f
                if not link.exists() and (b / f).exists():
                    link.symlink_to((b / f).resolve())
            if not (view / "bundle").exists():
                (view / "bundle").symlink_to((b / "bundle_x").resolve())
            (b / "runs").mkdir(exist_ok=True)
            if not (view / "runs").exists():
                (view / "runs").symlink_to((b / "runs").resolve())
            a2 = argparse.Namespace(**{**vars(a), "work": str(Path(a.work) / "xview")})
            return orig(a2, gage, arm, seed)
        return orig(a, gage, arm, seed)

    pp.run_one = run_one


def run(a):
    _patch_pp()
    pp.run(a)


def pick(a):
    _patch_pp()
    pp.pick(a)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("prep")
    p.add_argument("--src", required=True)
    p.add_argument("--gages", required=True)
    p.add_argument("--comp-from")
    p.add_argument("--work", required=True)
    r = sub.add_parser("run")
    r.add_argument("--work", required=True)
    r.add_argument("--kernel", required=True)
    r.add_argument("--arms", default="S,X")
    r.add_argument("--seeds", default="1,2,3")
    r.add_argument("--gages")
    r.add_argument("--threads", type=int, default=4)
    r.add_argument("--jobs", type=int, default=3)
    k = sub.add_parser("pick")
    k.add_argument("--work", required=True)
    k.add_argument("--arms", default="S,X")
    k.add_argument("--seeds", default="1,2,3")
    k.add_argument("--name")
    a = ap.parse_args()
    {"prep": prep, "run": run, "pick": pick}[a.cmd](a)


if __name__ == "__main__":
    main()
