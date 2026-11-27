"""Noah-OWP-Modular series (QINSUR, EVAPOTRANS, SNEQV, lossless f64) for one basin, for a Rust
cfe-calib bundle (rust/validation/make_bundle.py on branch cfe-rust). Same run as make_golden.py's
"baseline" set (template realization, optional fixed Noah parameters), but for any basin folder and
without touching golden_cfe_v1 or rust/validation/golden_manifest.csv.

    uv run --no-project --with "pandas,numpy,xarray,netcdf4" python scripts/make_noah_series.py \
        basins/gage-10154200_10yr runs/noah_series/gage-10154200_10yr [--fixed runs/stage1_10154200/best_params.csv]

Needs the f64 bmi-driver image (make_golden.IMAGE) and the cfe-rust worktree for make_golden.py.
Writes <out>/run/<cat>.f64 + <cat>.json (the bundle's noah_dir) and <out>/bmi-driver.log.
"""
import argparse
import json
import shutil
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
RUST_VALID = REPO.parent / "cfe-rust" / "rust" / "validation"  # sibling worktree (.claude/worktrees/cfe-rust)
sys.path.insert(0, str(RUST_VALID))
sys.path.insert(1, str(HERE))
import make_golden as MG  # noqa: E402
from calibrate import ParamSpace, load_fixed, load_template, write_realization  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("basin", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--fixed", type=Path, help="best_params.csv whose NoahOWP.* columns are held fixed (stage 1)")
    ap.add_argument("--procs", type=int, default=12)
    a = ap.parse_args()
    basin, out = a.basin.resolve(), a.out.resolve()
    if (out / "run").exists():
        sys.exit(f"{out}/run exists")
    work = out / "_work"
    if not work.exists():
        shutil.copytree(basin, work, ignore=shutil.ignore_patterns("raw_gridded_data.nc", "outputs"))
    (work / "outputs" / "golden").mkdir(parents=True, exist_ok=True)
    gold = out / "gold"
    d = gold / "run"
    d.mkdir(parents=True)
    template, area = load_template(basin)
    cats = list(area.index)
    fixed = load_fixed(a.fixed.resolve(), cats, []) if a.fixed else {}  # skips catchments not in the file
    rpath = d / "realization.json"
    write_realization(template, cats, np.empty((len(cats), 0)), ParamSpace({}), rpath,
                      output_variables=MG.NOAH_VARS, fixed=fixed)
    real = json.loads(rpath.read_text())
    real["output_root"] = "outputs/golden/run"
    real["output_format"] = "f64"
    MG.stringify_params(real)
    rpath.write_text(json.dumps(real, indent=1))
    (d / "params.json").write_text(json.dumps(MG.effective_params(real), indent=1))
    t = MG.run_driver(work, gold, ["outputs/golden/run/realization.json"], a.procs, out / "bmi-driver.log")
    (out / "run").symlink_to(d)
    n = 0
    for c in cats:
        meta, arr = MG.read_f64(d, c)
        if meta["columns"] != MG.NOAH_VARS:
            sys.exit(f"{c}: columns {meta['columns']}")
        n = meta["n_steps"]
    shutil.rmtree(work)
    print(f"{out}: {len(cats)} catchments, {n} steps, {t:.1f} s")


if __name__ == "__main__":
    main()
