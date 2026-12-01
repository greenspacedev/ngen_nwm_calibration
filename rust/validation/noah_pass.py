"""Noah-only bmi-driver pass: the Noah series (QINSUR, EVAPOTRANS, SNEQV) that cfe-calib bundles need,
without running CFE (docs/cfe_rust_plan.md, phase 4).

The realization is written the way stage 1 writes it (calibrate.py's noah_only and output_format =
"f64", branch snow-speed): write_realization(modules=("NoahOWP",), output_format="f64") keeps only
Noah (SLoTH and CFE consume Noah's outputs and don't feed back), with QINSUR as the main output and
bmi-driver's lossless f64 output. Noah parameters: the template's, overlaid with the config's
fixed_params (the stage-1 best_params.csv; NoahOWP.* columns only, blanks keep the template value),
exactly as calibrate.py passes them in stage 2. The series are bit-identical to the ones the
coupled Noah+CFE run feeds CFE (checked with --check-against on the golden data, six basins).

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
from calibrate import F64_DIR, NATIVE_ENGINE, ParamSpace, load_fixed, load_template, write_realization  # noqa: E402
from make_golden import IMAGE, read_f64  # noqa: E402

NOAH_VARS = ["QINSUR", "EVAPOTRANS", "SNEQV"]


def read_cats(path: Path) -> list:
    """Catchment ids: a CSV with a cat_id column, or one id per line."""
    lines = path.read_text().split()
    if lines and "," in lines[0] or lines[:1] == ["cat_id"]:
        return list(pd.read_csv(path, dtype=str)["cat_id"])
    return lines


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
                      output_variables=NOAH_VARS, fixed=fixed, modules=("NoahOWP",), output_format="f64")
    mods = [m["params"]["model_type_name"] for m in json.loads(rpath.read_text())["global"]["formulations"][0]["params"]["modules"]]
    if mods != ["NoahOWP"]:
        sys.exit(f"expected a Noah-only realization, got modules {mods}")

    # bmi-driver sees the basin's config/ and forcings/ (read-only) at /ngen/ngen/data; the
    # realization and the outputs live in <out>, mounted at the realization's output_root.
    script = ("set -e; cd /ngen/ngen/data; "
              f"bmi-driver /ngen/ngen/data --config {F64_DIR}/realization.json -j {args.procs} --progress none")
    b = basin.resolve()
    cmd = ["docker", "run", "--rm", "--user", f"{os.getuid()}:{os.getgid()}",
           "-v", f"{b / 'config'}:/ngen/ngen/data/config:ro", "-v", f"{b / 'forcings'}:/ngen/ngen/data/forcings:ro",
           "-v", f"{out}:/ngen/ngen/data/{F64_DIR}",
           "--entrypoint", "bash", args.image, "-c", script]
    t0 = time.time()
    if NATIVE_ENGINE:
        # Native engine (the Mac): the same layout as the Docker mounts, built from symlinks in a
        # scratch folder next to <out>; bmi-driver runs with that folder as its data dir. The basin's
        # Noah namelists must point at the native static tables (calibrate.localize_work on the basin).
        w = out.parent / f".{out.name}_native"
        if w.exists():
            shutil.rmtree(w)
        w.mkdir()
        (w / "config").symlink_to(b / "config")
        (w / "forcings").symlink_to(b / "forcings")
        (w / F64_DIR).parent.mkdir(parents=True, exist_ok=True)
        (w / F64_DIR).symlink_to(out)
        cmd = [str(NATIVE_ENGINE / "bin" / "bmi-driver"), ".", "--config", f"{F64_DIR}/realization.json",
               "-j", str(args.procs), "--progress", "none"]
        with open(out / "bmi-driver.log", "w") as lf:
            rcode = subprocess.run(cmd, cwd=w, stdout=lf, stderr=subprocess.STDOUT).returncode
        shutil.rmtree(w)
        args.image = f"native:{NATIVE_ENGINE}"
    else:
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
