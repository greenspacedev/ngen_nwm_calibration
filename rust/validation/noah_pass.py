"""Noah-only bmi-driver pass: the Noah series (QINSUR, EVAPOTRANS, SNEQV) that cfe-calib bundles need,
without running CFE (docs/cfe_rust_plan.md, phase 4).

The realization is the basin template with the CFE module (and SLOTH, which only feeds CFE) removed,
Noah's QINSUR as the main output, lossless f64 output, and every model_param as a repr string (see
make_golden.py). Noah parameters: the template's, overlaid with the config's fixed_params (the
stage-1 best_params.csv; NoahOWP.* columns only, blanks keep the template value), exactly as
calibrate.py passes them in stage 2. bmi-driver runs Noah over the whole period, so the series are
the ones the coupled Noah+CFE run feeds CFE (checked with --check-against on the golden data).

Output (<out>/): <cat>.f64 + <cat>.json per catchment (bmi-driver's f64 format), realization.json,
noah_pass.json (config, fixed_params, image, timing), bmi-driver.log. make_bundle.py reads it.

At VPU scale, --cats limits the pass to a list of catchments (one id per line, or a CSV with a
cat_id column) so a VPU can be run in blocks; the template and forcing stay the VPU's.

Usage (repo root):
    uv run --no-project --with "pandas,numpy,xarray,netcdf4" python rust/validation/noah_pass.py \
        runs/stage2_10154200/config.toml runs/noah_pass/stage2_10154200 [--procs 12] [--cats ids.csv]
        [--check-against runs/golden_cfe_v1/gage-10154200/stage2/run]
"""

import argparse
import copy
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

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from calibrate import ParamSpace, load_fixed, load_template, write_realization  # noqa: E402
from make_golden import IMAGE, read_f64, stringify_params  # noqa: E402

NOAH_VARS = ["QINSUR", "EVAPOTRANS", "SNEQV"]
DROP = ("CFE", "SLOTH")


def read_cats(path: Path) -> list:
    """Catchment ids: a CSV with a cat_id column, or one id per line."""
    lines = path.read_text().split()
    if lines and "," in lines[0] or lines[:1] == ["cat_id"]:
        return list(pd.read_csv(path, dtype=str)["cat_id"])
    return lines


def noah_only(real: dict):
    """Remove CFE and SLOTH from every formulation; Noah's QINSUR becomes the main output."""
    forms = [real["global"]["formulations"][0]] + [c["formulations"][0] for c in real["catchments"].values()]
    for f in forms:
        p = f["params"]
        p["modules"] = [m for m in p["modules"] if m["params"]["model_type_name"] not in DROP]
        names = [m["params"]["model_type_name"] for m in p["modules"]]
        if names != ["NoahOWP"]:
            sys.exit(f"expected only NoahOWP after dropping {DROP}, got {names}")
        p["main_output_variable"] = "QINSUR"
        p["modules"][0]["params"]["main_output_variable"] = "QINSUR"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("config", help="calibration config (TOML): basin, fixed_params")
    ap.add_argument("out")
    ap.add_argument("--cats", type=Path, help="only these catchments (VPU blocks)")
    ap.add_argument("--procs", type=int, default=os.cpu_count())
    ap.add_argument("--image", default=IMAGE)
    ap.add_argument("--check-against", type=Path,
                    help="a coupled f64 run folder (e.g. golden stage2/run): QINSUR, EVAPOTRANS, SNEQV must be bit-identical")
    args = ap.parse_args()

    rc = tomllib.loads((REPO / args.config).read_text())["run"]
    basin = REPO / rc["basin"]
    out = (REPO / args.out).resolve()
    if out.exists():
        sys.exit(f"{out} exists")
    template, area = load_template(basin)
    cats = list(area.index)
    if args.cats:
        want = read_cats(REPO / args.cats)
        missing = sorted(set(want) - set(cats))
        if missing:
            sys.exit(f"{len(missing)} --cats not in the basin, e.g. {missing[:3]}")
        cats = sorted(set(want))
    fixed = None
    if rc.get("fixed_params"):
        fixed = load_fixed(REPO / rc["fixed_params"], cats, skip_columns=())
        fixed = {c: {m: v for m, v in d.items() if m == "NoahOWP"} for c, d in fixed.items()}

    out.mkdir(parents=True)
    rpath = out / "realization.json"
    write_realization(copy.deepcopy(template), cats, np.empty((len(cats), 0)), ParamSpace({}), rpath,
                      output_variables=NOAH_VARS, fixed=fixed)
    real = json.loads(rpath.read_text())
    noah_only(real)
    real["output_root"] = "outputs/noah_pass"
    real["output_format"] = "f64"
    stringify_params(real)
    rpath.write_text(json.dumps(real, indent=1))

    # bmi-driver sees the basin's config/ and forcings/ (read-only) at /ngen/ngen/data; the
    # realization and the outputs live in <out>, mounted at outputs/noah_pass.
    script = ("set -e; cd /ngen/ngen/data; "
              f"bmi-driver /ngen/ngen/data --config outputs/noah_pass/realization.json -j {args.procs} --progress none")
    b = basin.resolve()
    cmd = ["docker", "run", "--rm", "--user", f"{os.getuid()}:{os.getgid()}",
           "-v", f"{b / 'config'}:/ngen/ngen/data/config:ro", "-v", f"{b / 'forcings'}:/ngen/ngen/data/forcings:ro",
           "-v", f"{out}:/ngen/ngen/data/outputs/noah_pass",
           "--entrypoint", "bash", args.image, "-c", script]
    t0 = time.time()
    with open(out / "bmi-driver.log", "w") as lf:
        rcode = subprocess.run(cmd, stdout=lf, stderr=subprocess.STDOUT).returncode
    dt = time.time() - t0
    if rcode != 0:
        sys.exit(f"bmi-driver failed (exit {rcode}); see {out / 'bmi-driver.log'}")

    n_steps = None
    for c in cats:
        meta, a = read_f64(out, c)
        if meta["columns"] != NOAH_VARS:
            sys.exit(f"{c}: columns {meta['columns']} != {NOAH_VARS}")
        if not np.isfinite(a).all():
            sys.exit(f"{c}: non-finite Noah output")
        n_steps = meta["n_steps"]
    (out / "noah_pass.json").write_text(json.dumps({
        "config": str(args.config), "basin": rc["basin"], "fixed_params": rc.get("fixed_params"),
        "image": args.image, "n_cats": len(cats), "n_steps": n_steps, "procs": args.procs,
        "seconds": round(dt, 1), "created": time.strftime("%Y-%m-%d %H:%M"),
    }, indent=1))
    print(f"{out}: {len(cats)} catchments, {n_steps} steps, {dt:.1f} s ({dt / len(cats):.2f} s per catchment)")

    if args.check_against:
        ref = REPO / args.check_against
        bad = 0
        for c in cats:
            m0, a0 = read_f64(out, c)
            m1, a1 = read_f64(ref, c)
            n = min(m0["n_steps"], m1["n_steps"])
            for v in NOAH_VARS:
                x = a0[m0["columns"].index(v), :n]
                y = a1[m1["columns"].index(v), :n]
                if x.tobytes() != y.tobytes():
                    bad += 1
                    print(f"  {c} {v}: differs at {int(np.argmax(x != y))} of {n} steps", file=sys.stderr)
        print(f"check against {ref}: {'bit-identical' if bad == 0 else f'{bad} series differ'}")
        if bad:
            sys.exit(1)


if __name__ == "__main__":
    main()
