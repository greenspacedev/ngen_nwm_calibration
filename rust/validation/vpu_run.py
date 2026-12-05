"""Stage 2 (CFE) over a VPU with the Rust kernel, one catchment block at a time
(docs/cfe_rust_plan.md, phase 4).

Per block: NWM targets cut from the VPU pull -> Noah-only bmi-driver pass -> input bundle ->
cfe-calib calibrate. Then the blocks' best_params.csv are merged into one run folder that
evaluate.py and the summary scripts read. Every step skips blocks it has already finished, so
`all` can be rerun after an interruption; cfe-calib itself resumes mid-block (--resume).

Results don't depend on the block size: DDS runs per catchment with a stream seeded from the run
seed and the catchment id (rust/DECISIONS.md #9), and a block's bundle holds the same bits as a
whole-basin bundle. Checked on Provo: merged best_params.csv is byte-identical to a one-bundle run.

Inputs:
    config     a calibrate.py stage-2 TOML; [run].basin is the NGIAB folder for the whole VPU (or
               a shard or basin): config/realization.json, config/*_subset.gpkg, config/cat_config,
               forcings/. init --cats runs only part of it (scripts/select_cats.py: a HUC, a
               sub-basin, a sample), so a partial VPU can run end to end before the whole thing.
               fixed_params (stage-1 best_params.csv) is what the Noah pass runs with.
    region     a fetch_nwm_vpu.py region folder covering those catchments, pulled (pull-flow,
               pull-land). Or --nwm-dir: one existing target folder for all blocks (per-basin runs).

Work folder (<work>/): vpu_run.json (settings), blocks/block_NNN.csv, nwm/block_NNN/ (targets),
noah/block_NNN/ (Noah series), bundles/block_NNN/. Disk for a 5-year window: ~1 MB per catchment
of Noah series and ~2 MB of bundle, so ~110 GB for VPU 16 (34,401 catchments), plus the targets;
--clean-noah deletes each block's Noah series once its bundle is written (~70 GB).
Run folder (runs/<name>/): blocks/block_NNN/ (cfe-calib run folders), and after merge
best_params.csv, config.toml, blocks.csv. Per-catchment outputs kept for the figures:
    catchments.csv          `classify`: block, class label (ngencal's rules), NWM P/runoff/ET/peak SWE,
                            target QA flags
    best_params.csv         `merge`
    eval_per_catchment.csv  `evaluate`: held-out evaluation in ngencal's columns (see cmd_evaluate)
evaluate.py (ngen + t-route to one outlet) also works on the merged run folder for a basin.

Usage (repo root; the targets step needs fetch_nwm_vpu.py's packages):
    PKGS="xarray,zarr>=3,s3fs,dask,netcdf4,pandas,geopandas,pyogrio,pyproj,scipy"
    uv run --no-project --with "$PKGS" python rust/validation/vpu_run.py init <config> <work> \
        (--region <region_dir> | --nwm-dir <target folder>) [--block 2000] [--name <run name>]
    ... vpu_run.py all <work> [--procs 24] [--threads 24] [--clean-noah]
    ... vpu_run.py targets|noah|bundle|calibrate|merge|status <work>
    ... vpu_run.py classify <work>
    ... vpu_run.py evaluate <work> --valid-start 2019-10-01 --valid-end "2021-09-30 23:00"
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
import tomllib
from pathlib import Path

import pandas as pd

REPO = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(REPO / "scripts"))
sys.path.insert(0, str(REPO))  # ngencal (class rules)
from calibrate import load_template  # noqa: E402

CFE_CALIB = Path(os.environ.get("NGENCAL_CFE_CALIB") or REPO / "rust" / "target" / "release" / "cfe-calib")
STEPS = ["targets", "noah", "bundle", "calibrate"]


def log(msg):
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def run(cmd, logfile: Path):
    logfile.parent.mkdir(parents=True, exist_ok=True)
    with open(logfile, "a") as lf:
        lf.write(f"$ {' '.join(map(str, cmd))}\n")
        lf.flush()
        rc = subprocess.run([str(c) for c in cmd], cwd=REPO, stdout=lf, stderr=subprocess.STDOUT).returncode
    if rc != 0:
        sys.exit(f"failed (exit {rc}): {' '.join(map(str, cmd))}\n  see {logfile}")


def rel(p: Path) -> str:
    p = Path(os.path.abspath(p))  # not resolve(): runs/ may be a symlink
    try:
        return str(p.relative_to(REPO))
    except ValueError:
        return str(p)


def run_dir(s: dict) -> Path:
    """The run folder: init --run-dir (ngencal vpu keeps it in its workspace), else runs/<name>."""
    return REPO / s["run_dir"] if s.get("run_dir") else REPO / "runs" / s["name"]


def load(work: Path) -> dict:
    s = json.loads((work / "vpu_run.json").read_text())
    s["blocks"] = sorted(p.stem for p in (work / "blocks").glob("block_*.csv"))
    return s


def cmd_init(a):
    work = Path(a.work).resolve()
    if (work / "vpu_run.json").exists():
        sys.exit(f"{work} is already set up")
    rc = tomllib.loads((REPO / a.config).read_text())["run"]
    if "select_metrics" in rc:
        sys.exit("stage-1 (select_query) configs run on bmi-driver, not the kernel")
    _, area = load_template(REPO / rc["basin"])
    cats = list(area.index)  # sorted
    if a.cats:
        want = set(pd.read_csv(REPO / a.cats, dtype=str)["cat_id"])
        if want - set(cats):
            sys.exit(f"{len(want - set(cats))} of --cats aren't in {rc['basin']}")
        cats = [c for c in cats if c in want]
    (work / "blocks").mkdir(parents=True)
    if a.region:
        # No NWM target, so nothing to calibrate to: divides with no NWM reach in the crosswalk
        # (e.g. VPU 09's non-contributing "internal" prairie divides, has_flowline False) and
        # divides whose reaches are all missing from the retrospective. Listed, not calibrated.
        reg = REPO / a.region
        xw = pd.read_csv(reg / "crosswalk.csv", dtype={"cat_id": str})
        mr = reg / "missing_reaches.csv"
        if mr.exists():
            xw = xw[~xw["nwm_feature_id"].isin(pd.read_csv(mr)["nwm_feature_id"])]
        has = set(xw["cat_id"])
        drop = [c for c in cats if c not in has]
        if drop:
            pd.DataFrame({"cat_id": drop}).to_csv(work / "no_target.csv", index=False)
            log(f"{len(drop)} catchments have no NWM target and are left out (listed in {work / 'no_target.csv'})")
            cats = [c for c in cats if c in has]
    if a.surface == "m":
        # D1.6 form m fits a cluster's members together: blocks keep upstream clusters whole
        # (scripts/make_variant_bundles.py clusters over the whole selection, in cluster order)
        from make_variant_bundles import clusters
        grp = clusters(REPO / rc["basin"], cats, area.to_dict(), 5)
        order = {}
        for c in cats:
            order.setdefault(grp[c], []).append(c)
        chunks, cur = [], []
        for members in order.values():
            if cur and len(cur) + len(members) > a.block:
                chunks.append(cur)
                cur = []
            cur += members
        if cur:
            chunks.append(cur)
    else:
        chunks = [cats[k * a.block:(k + 1) * a.block] for k in range((len(cats) + a.block - 1) // a.block)]
    nb = len(chunks)
    for k, ch in enumerate(chunks):
        pd.DataFrame({"cat_id": ch}).to_csv(work / "blocks" / f"block_{k:03d}.csv", index=False)
    name = a.name or f"{Path(a.config).parent.name if Path(a.config).name == 'config.toml' else Path(a.config).stem}_rust_vpu"
    s = {"config": rel(REPO / a.config), "basin": rc["basin"], "fixed_params": rc.get("fixed_params"),
         "region": rel(REPO / a.region) if a.region else None, "nwm_dir": rel(REPO / a.nwm_dir) if a.nwm_dir else None,
         "cats": rel(REPO / a.cats) if a.cats else None, "block": a.block, "n_cats": len(cats), "n_blocks": nb, "name": name,
         "run_dir": rel(REPO / a.run_dir) if a.run_dir else None, "created": time.strftime("%Y-%m-%d %H:%M"),
         "orphans": bool(a.orphans), "lakes": bool(a.lakes), "surface": a.surface}
    (work / "vpu_run.json").write_text(json.dumps(s, indent=1))
    log(f"{work}: {len(cats)} catchments in {nb} blocks of <= {a.block}; run folder {rel(run_dir(s))}")


def nwm_dir(s, work, b) -> Path:
    """A block's target folder: the extract, or its _orph / _orph_lake copies (T2: --orphans --lakes)."""
    if s["nwm_dir"]:
        return REPO / s["nwm_dir"]
    d = work / "nwm" / b
    if s.get("orphans"):
        d = d.with_name(d.name + "_orph")
    if s.get("lakes"):
        d = d.with_name(d.name + "_lake")
    return d


def done(s, work, b, step) -> bool:
    if step == "targets":
        return s["nwm_dir"] is not None or (work / "nwm" / b / "targets.done").exists()
    if step == "noah":
        return (work / "noah" / b / "noah_pass.json").exists() or done(s, work, b, "bundle")
    if step == "bundle":
        return (work / "bundles" / b / "meta.json").exists()
    if step == "calibrate":
        return (run_dir(s) / "blocks" / b / "best_params.csv").exists()


def step_targets(s, work, b, a):
    out = work / "nwm" / b
    for d in (out, out.with_name(b + "_orph"), out.with_name(b + "_lake"), out.with_name(b + "_orph_lake")):
        if d.exists():
            shutil.rmtree(d)  # an interrupted extract; it is cheap to redo
    forc = REPO / s["basin"] / "forcings" / "forcings.nc"
    run([sys.executable, REPO / "scripts" / "fetch_nwm_vpu.py", "extract", REPO / s["region"], out,
         "--cats", work / "blocks" / f"{b}.csv", "--forcings", forc], work / "logs" / f"{b}.log")
    # T2 pieces, as in ngencal basin: orphan reaches (D1.4), then lake inflow (D1.7)
    reg = json.loads((REPO / s["region"] / "region.json").read_text())
    cur = out
    if s.get("orphans"):
        run([sys.executable, REPO / "scripts" / "orphan_targets.py", cur, REPO / s["basin"], reg["start"], reg["end"]],
            work / "logs" / f"{b}.log")
        cur = cur.with_name(cur.name + "_orph")
    if s.get("lakes"):
        run([sys.executable, REPO / "scripts" / "lake_targets.py", cur, REPO / s["basin"], reg["start"], reg["end"]],
            work / "logs" / f"{b}.log")
        cur = cur.with_name(cur.name + "_lake")
    # budget QA (nwm_et_mm_yr, flag_budget), as the per-basin targets have; its "basin" residual is
    # the block's area-weighted residual here
    run([sys.executable, REPO / "scripts" / "check_budget.py", REPO / s["basin"], cur], work / "logs" / f"{b}.log")
    (out / "targets.done").write_text(time.strftime("%Y-%m-%d %H:%M") + "\n")


def step_noah(s, work, b, a):
    out = work / "noah" / b
    if out.exists():
        shutil.rmtree(out)  # a Noah pass that didn't finish
    run([sys.executable, HERE / "noah_pass.py", s["config"], out, "--cats", work / "blocks" / f"{b}.csv",
         "--procs", a.procs], work / "logs" / f"{b}.log")


def step_bundle(s, work, b, a):
    out = work / "bundles" / b
    if out.exists():
        shutil.rmtree(out)
    run([sys.executable, HERE / "make_bundle.py", s["config"], work / "noah" / b, out,
         "--cats", work / "blocks" / f"{b}.csv", "--nwm-dir", nwm_dir(s, work, b)], work / "logs" / f"{b}.log")
    if a.clean_noah:
        shutil.rmtree(work / "noah" / b)


def calib_cmd(config, bundle, root, name, a, cats=None):
    cmd = [CFE_CALIB, "calibrate", config, "--bundle", bundle, "--name", name, "--out-root", root, "--threads", a.threads]
    if cats is not None:
        cmd += ["--cats", cats]
    if a.fix_gw_init:
        cmd.append("--fix-gw-init")
    if (root / name / "checkpoint").exists():
        cmd.append("--resume")
    return cmd


def step_calibrate(s, work, b, a):
    """One cfe-calib run per block; after `screen`, one per (block, class) on the class's kept
    parameters (blank columns in best_params.csv: not calibrated, the template value applies)."""
    root = run_dir(s) / "blocks"
    classes = screened_classes(s)
    if classes is None:
        run(calib_cmd(s["config"], work / "bundles" / b, root, b, a), work / "logs" / f"{b}.log")
        return
    cc = pd.read_csv(run_dir(s) / "catchments.csv", dtype={"cat_id": str})
    cc = cc[cc.block == b]
    croot = root / b / "classes"
    files = []
    for cls, g in cc.groupby("class"):
        info = classes[cls] if cls in classes else classes["_default"]
        name = slug(cls)
        cats = croot / f"{name}.cats.csv"
        croot.mkdir(parents=True, exist_ok=True)
        g[["cat_id"]].to_csv(cats, index=False)
        if not (croot / name / "best_params.csv").exists():
            run(calib_cmd(info["config"], work / "bundles" / b, croot, name, a, cats), work / "logs" / f"{b}.log")
        files.append(croot / name / "best_params.csv")
    union_csv(files, root / b / "best_params.csv", first=["cat_id", "kge"])


def slug(c: str) -> str:
    return "".join(ch if ch.isalnum() else "_" for ch in c).strip("_").replace("__", "_")


def union_csv(files, out: Path, first=()):
    """Rows of several CSVs with overlapping columns, as text (exact digits), blanks where a file
    lacks a column; sorted by the first column."""
    heads, rows = [], []
    for f in files:
        lines = Path(f).read_text().splitlines()
        h = lines[0].split(",")
        heads.append(h)
        rows += [dict(zip(h, ln.split(","))) for ln in lines[1:]]
    cols = list(first)
    for h in heads:
        cols += [c for c in h if c not in cols]
    rows.sort(key=lambda r: r[cols[0]])
    out.write_text("\n".join([",".join(cols)] + [",".join(r.get(c, "") for c in cols) for r in rows]) + "\n")


def screened_classes(s):
    p = run_dir(s) / "screen" / "classes.json"
    return json.loads(p.read_text()) if p.exists() else None


def cmd_steps(a, steps):
    work = Path(a.work).resolve()
    s = load(work)
    if "calibrate" in steps and not CFE_CALIB.exists():
        sys.exit(f"{CFE_CALIB} not built: cargo build --release -p cfe-calib (rust/README.md)")
    fns = {"targets": step_targets, "noah": step_noah, "bundle": step_bundle, "calibrate": step_calibrate}
    t_all = time.time()
    for b in s["blocks"]:
        for st in steps:
            if done(s, work, b, st):
                continue
            t0 = time.time()
            fns[st](s, work, b, a)
            log(f"{b} {st}: {time.time() - t0:.0f} s")
    log(f"{', '.join(steps)}: {len(s['blocks'])} blocks, {time.time() - t_all:.0f} s")
    if steps == STEPS:
        cmd_merge(a)


def cmd_all(a):
    cmd_steps(a, ["targets", "noah", "bundle"])
    cmd_classify(a)
    if not a.no_screen:
        cmd_screen(a)
    cmd_steps(a, ["calibrate"])
    cmd_merge(a)


# ---------------------------------------------------------------- per-class screening
def sub_bundle(work: Path, s: dict, cats: list, out: Path):
    """A bundle holding only `cats`, cut byte for byte from the block bundles."""
    want, meta0, entries = set(cats), None, {}
    for b in s["blocks"]:
        bd = work / "bundles" / b
        m = json.loads((bd / "meta.json").read_text())
        meta0 = meta0 or m
        n = m["n_steps"] * len(m["noah_vars"]) * 8
        ns = m["n_steps"] * 3 * 8
        hit = [i for i, c in enumerate(m["catchments"]) if c["id"] in want]
        if not hit:
            continue
        with open(bd / "noah.f64", "rb") as fn, open(bd / "series.f64", "rb") as fs:
            for i in hit:
                fn.seek(i * n)
                fs.seek(i * ns)
                entries[m["catchments"][i]["id"]] = (m["catchments"][i], fn.read(n), fs.read(ns))
    if set(entries) != want:
        sys.exit(f"sub-bundle: {len(want - set(entries))} catchments not in any block bundle")
    out.mkdir(parents=True)
    order = [c for c in sorted(want)]
    (out / "noah.f64").write_bytes(b"".join(entries[c][1] for c in order))
    (out / "series.f64").write_bytes(b"".join(entries[c][2] for c in order))
    meta = {**meta0, "catchments": [entries[c][0] for c in order], "cats_file": None, "subset_of": rel(work / "bundles")}
    (out / "meta.json").write_text(json.dumps(meta, indent=1))


def sample_basins(s: dict, work: Path, a) -> pd.DataFrame:
    """Gaged sub-basins lying wholly inside the run, with their area-weighted class."""
    import sqlite3
    from ngencal.method import load as load_method
    from ngencal.steps.classify import _class
    from select_cats import graph, upstream
    c = load_method(None)[0]["classify"]
    cc = pd.read_csv(run_dir(s) / "catchments.csv", dtype={"cat_id": str}).set_index("cat_id")
    run_cats = set(cc.index)
    gpkg = next((REPO / s["basin"] / "config").glob("*_subset.gpkg"))
    con = sqlite3.connect(gpkg)
    into = graph(con, None)
    g = pd.read_sql("SELECT id, gage FROM 'flowpath-attributes' WHERE gage IS NOT NULL AND gage != ''", con)
    con.close()
    rows = []
    for wb, gage in g.drop_duplicates("gage").itertuples(index=False):
        cat = "cat-" + wb.split("-", 1)[1]
        if cat not in run_cats:
            continue
        up = upstream(into, cat)
        if not (a.basin_min <= len(up) <= a.basin_max) or not set(up) <= run_cats:
            continue
        d = cc.loc[up]
        w = d.area_km2
        wm = lambda x: float((x * w).sum() / w[x.notna()].sum())  # noqa: E731
        P, Q, ET, pk = wm(d.precip_mm_yr), wm(d.runoff_mm_yr), wm(d.nwm_et_mm_yr), wm(d.peak_swe_mm)
        rows.append({"gage": str(gage).strip(), "outlet": cat, "n_cats": len(up), "area_km2": float(w.sum()),
                     "class": _class(pk, Q / P, ET / P, c), "cats": " ".join(up)})
    return pd.DataFrame(rows)


def morris(sub: Path, d: Path, config: str, space, sc: dict, window):
    """ngencal's screening (ngencal/steps/kernel.py) on one bundle: mu* per catchment and parameter."""
    import numpy as np
    import screen_morris as SM
    cats = [c["id"] for c in json.loads((sub / "meta.json").read_text())["catchments"]]
    k, r = len(space.names), int(sc["trajectories"])
    pts, order, sign, delta = SM.make_design(len(cats), k, r, int(sc["levels"]), np.random.default_rng(int(sc["seed"])))
    np.savez(d / "design.npz", points=pts, order=order, sign=sign, delta=delta, names=np.array(space.columns()))
    SM.METRICS = ["kge_b", "kge"]
    m = np.full((r * (k + 1), len(cats), 2), np.nan)
    for st in range(r * (k + 1)):
        t, j = divmod(st, k + 1)
        pc = d / "point.csv"
        pd.DataFrame(space.from_unit(pts[:, t, j, :]), columns=space.columns(),
                     index=pd.Index(cats, name="cat_id")).to_csv(pc)
        cmd = [CFE_CALIB, "score", "--bundle", sub, "--config", config, "--params", pc,
               "--start", window[0], "--end", window[1], "--out", d / "point_score.csv"]
        res = subprocess.run([str(x) for x in cmd], capture_output=True, text=True)
        if res.returncode != 0:
            sys.exit(f"cfe-calib score failed: {res.stderr[-400:]}")
        kge = pd.read_csv(d / "point_score.csv", dtype={"cat_id": str}).set_index("cat_id")["kge"].reindex(cats).to_numpy(float)
        m[st, :, 0] = np.where(np.isfinite(kge), kge / (2 - kge), -1.0)
        m[st, :, 1] = kge
    np.savez(d / "metrics.npz", m=m)
    for f in ("point.csv", "point_score.csv"):
        (d / f).unlink()
    SM.analyze(d, space, cats)  # writes sensitivity_per_catchment.csv, sensitivity_summary.csv
    return pd.read_csv(d / "sensitivity_per_catchment.csv", dtype={"cat_id": str})


def keep_rule(per: pd.DataFrame, sc: dict) -> tuple[list, pd.DataFrame]:
    """ngencal's rule on median mu* (bounded KGE): >= keep_frac x the top one's, at least keep_min."""
    rank = (per[per.metric == "kge_b"].groupby("param").mu_star.median().rename("median_mu_star")
            .sort_values(ascending=False).reset_index())
    top = float(rank.median_mu_star.iloc[0])
    keep = rank[rank.median_mu_star >= float(sc["keep_frac"]) * top].param.tolist()
    for prm in rank.param:
        if len(keep) >= int(sc["keep_min"]):
            break
        if prm not in keep:
            keep.append(prm)
    rank["rank"] = range(1, len(rank) + 1)
    return [c.split(".", 1)[1] for c in keep], rank


def cmd_screen(a):
    """Per class: Morris screening on a few gaged sample basins of that class (non-overlapping,
    picked at random with --seed), then the class keeps ngencal's selection over the pooled
    per-catchment mu*. Classes without a sample basin keep every parameter of the config.
    Writes screen/basins.csv (eligible basins, class, picked), screen/<gage>/ (Morris files,
    sensitivity_per_catchment.csv), screen/screen_mu_star.csv (class, gage, param, median mu*, rank;
    gage "all" = the class's pooled ranking), screen/stage2_<class>.toml and classes.json."""
    import numpy as np
    from calibrate import ParamSpace
    from ngencal.method import load as load_method, to_toml
    work = Path(a.work).resolve()
    s = load(work)
    rd = run_dir(s)
    d = rd / "screen"
    if (d / "classes.json").exists():
        log(f"already screened: {rel(d / 'classes.json')} (delete screen/ to redo)")
        return
    if not (rd / "catchments.csv").exists():
        sys.exit("run `classify` first")
    sc = load_method(None)[0]["screen"]
    cfg = tomllib.loads((REPO / s["config"]).read_text())
    allp = cfg["params"]["CFE"]
    space = ParamSpace({"CFE": allp})
    window = (cfg["run"]["score_start"], cfg["run"]["score_end"])
    if d.exists():
        shutil.rmtree(d)  # an unfinished screening
    d.mkdir(parents=True)
    bas = sample_basins(s, work, a)
    rng = np.random.default_rng(a.seed)
    picked = set()
    for cls, g in (bas.groupby("class") if len(bas) else []):
        used = set()
        for i in rng.permutation(g.index.to_numpy()):
            up = set(bas.at[i, "cats"].split())
            if len([j for j in picked if bas.at[j, "class"] == cls]) >= a.basins_per_class:
                break
            if not up & used:
                picked.add(i)
                used |= up
    if len(bas):
        bas.assign(picked=bas.index.isin(picked)).drop(columns="cats").to_csv(d / "basins.csv", index=False)
    mu_rows, classes = [], {}
    cc = pd.read_csv(rd / "catchments.csv", dtype={"cat_id": str})
    for cls in sorted(cc["class"].unique()):
        pool = []
        for i in sorted(j for j in picked if bas.at[j, "class"] == cls):
            gage, up = bas.at[i, "gage"], bas.at[i, "cats"].split()
            gd = d / f"gage-{gage}"
            gd.mkdir()
            sub_bundle(work, s, up, gd / "bundle")
            t0 = time.time()
            per = morris(gd / "bundle", gd, s["config"], space, sc, window)
            shutil.rmtree(gd / "bundle")
            pool.append(per)
            _, rank = keep_rule(per, sc)
            mu_rows.append(rank.assign(**{"class": cls, "gage": gage, "n_cats": len(up)}))
            log(f"screen {cls}: gage {gage}, {len(up)} catchments, {time.time() - t0:.0f} s")
        if pool:
            names, rank = keep_rule(pd.concat(pool), sc)
            mu_rows.append(rank.assign(**{"class": cls, "gage": "all", "n_cats": sum(p.cat_id.nunique() for p in pool)}))
        else:
            names = list(allp)
        path = d / f"stage2_{slug(cls)}.toml"
        cfg_c = {"run": cfg["run"], "params": {"CFE": {n: allp[n] for n in allp if n in names}}}
        path.write_text(f"# generated by vpu_run.py screen: class {cls}, from {s['config']}\n" + to_toml(cfg_c))
        classes[cls] = {"config": rel(path), "selected": names,
                        "sample_gages": [bas.at[i, "gage"] for i in sorted(picked) if bas.at[i, "class"] == cls]}
        log(f"class {cls}: {len(classes[cls]['sample_gages'])} sample basins; keeps {', '.join(names)}")
    classes["_default"] = {"config": s["config"], "selected": list(allp), "sample_gages": []}
    if mu_rows:
        cols = ["class", "gage", "n_cats", "param", "median_mu_star", "rank"]
        pd.concat(mu_rows)[cols].to_csv(d / "screen_mu_star.csv", index=False)
    (d / "classes.json").write_text(json.dumps(classes, indent=1))


def cmd_merge(a):
    work = Path(a.work).resolve()
    s = load(work)
    rd = run_dir(s)
    missing = [b for b in s["blocks"] if not done(s, work, b, "calibrate")]
    if missing:
        sys.exit(f"{len(missing)} blocks not calibrated yet, e.g. {missing[0]}")
    bp = [pd.read_csv(rd / "blocks" / b / "best_params.csv", dtype={"cat_id": str}) for b in s["blocks"]]
    # the files' own text, so values keep their exact digits; blanks where a class didn't calibrate a column
    union_csv([rd / "blocks" / b / "best_params.csv" for b in s["blocks"]], rd / "best_params.csv",
              first=list(bp[0].columns))
    shutil.copy(REPO / s["config"], rd / "config.toml")
    pd.DataFrame([(b, len(t)) for b, t in zip(s["blocks"], bp)], columns=["block", "n_cats"]).to_csv(rd / "blocks.csv", index=False)
    n = sum(len(t) for t in bp)
    if n != s["n_cats"]:
        sys.exit(f"merged {n} catchments, expected {s['n_cats']}")
    log(f"merged {len(s['blocks'])} blocks, {n} catchments -> {rel(rd / 'best_params.csv')}")


def cmd_classify(a):
    """runs/<name>/catchments.csv: per catchment its block, NWM water numbers, target QA flags and
    class label (ngencal's rules and [classify] thresholds, ngencal/steps/classify.py)."""
    from ngencal.method import load as load_method
    from ngencal.steps.classify import _class
    work = Path(a.work).resolve()
    s = load(work)
    c = load_method(None)[0]["classify"]
    parts = []
    for b in s["blocks"]:
        nd = nwm_dir(s, work, b)
        cats = pd.read_csv(work / "blocks" / f"{b}.csv", dtype=str)["cat_id"]
        tc = pd.read_csv(nd / "target_check.csv", dtype={"divide_id": str}).set_index("divide_id")
        land = pd.read_csv(nd / "land_check.csv", dtype={"divide_id": str}).set_index("divide_id")
        peak = land[[k for k in land.columns if k.startswith("peak_swe_WY")]].mean(axis=1)
        d = tc.reindex(cats).join(peak.rename("peak_swe_mm"))
        d.insert(0, "block", b)
        parts.append(d)
    d = pd.concat(parts)
    need = ["precip_mm_yr", "runoff_mm_yr", "nwm_et_mm_yr", "peak_swe_mm"]
    miss = [k for k in need if k not in d]
    if miss:
        sys.exit(f"target_check.csv/land_check.csv lack {miss} (extract with --forcings and a land pull)")
    d["class"] = [_class(r.peak_swe_mm, r.runoff_mm_yr / r.precip_mm_yr, r.nwm_et_mm_yr / r.precip_mm_yr, c)
                  for r in d.itertuples()]
    keep = ["block", "class", "area_km2", "precip_mm_yr", "runoff_mm_yr", "nwm_et_mm_yr", "peak_swe_mm",
            "flag"] + [k for k in ("flag_budget",) if k in d]
    out = run_dir(s) / "catchments.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    d[keep].rename_axis("cat_id").sort_index().to_csv(out)
    log(f"classes: {d['class'].value_counts().to_dict()} -> {rel(out)}")


def cmd_evaluate(a):
    """Held-out evaluation with the kernel (CFE is bit-identical to the C model), per block, merged:
    eval_per_catchment.csv  ngencal's columns (variant, window, cat_id, kge): flow KGE vs the NWM
                            target; variants calibrated and baseline_cfe (template CFE parameters on
                            the same Noah series, i.e. stage-1 Noah, unlike ngencal's baseline,
                            which is the uncalibrated model throughout); windows calib (the config's
                            score window) and valid (--valid-start .. --valid-end)
    eval_kernel_<window>.csv  calibrated: kge, et_ratio_cfe, score, et_nwm_mm, as ngencal keeps them
    """
    work = Path(a.work).resolve()
    s = load(work)
    rd = run_dir(s)
    rc = tomllib.loads((REPO / s["config"]).read_text())["run"]
    windows = {"calib": (rc["score_start"], rc["score_end"]), "valid": (a.valid_start, a.valid_end)}
    rows, kern = [], {w: [] for w in windows}
    for b in s["blocks"]:
        bd = rd / "blocks" / b
        if not (bd / "best_params.csv").exists():
            sys.exit(f"{b} not calibrated yet")
        base = bd / "baseline_params.csv"  # no CFE columns: the bundle's template values
        base.write_text("cat_id\n" + "\n".join(pd.read_csv(work / "blocks" / f"{b}.csv", dtype=str)["cat_id"]) + "\n")
        for w, (t0, t1) in windows.items():
            for variant, params in (("calibrated", bd / "best_params.csv"), ("baseline_cfe", base)):
                out = bd / f"eval_{variant}_{w}.csv"
                cmd = [CFE_CALIB, "score", "--bundle", work / "bundles" / b, "--config", s["config"],
                       "--params", params, "--start", t0, "--end", t1, "--out", out]
                if a.fix_gw_init:
                    cmd.append("--fix-gw-init")
                run(cmd, work / "logs" / f"{b}.log")
                t = pd.read_csv(out, dtype={"cat_id": str})
                rows.append(pd.DataFrame({"variant": variant, "window": w, "cat_id": t["cat_id"], "kge": t["kge"]}))
                if variant == "calibrated":
                    kern[w].append(t)
    per = pd.concat(rows)
    per["order"] = per["variant"].map({"baseline_cfe": 0, "calibrated": 1})
    per = per.sort_values(["order", "window", "cat_id"]).drop(columns="order")
    per.to_csv(rd / "eval_per_catchment.csv", index=False)
    for w, ts in kern.items():
        pd.concat(ts).sort_values("cat_id").to_csv(rd / f"eval_kernel_{w}.csv", index=False)
    ok = None
    cc = rd / "catchments.csv"
    if cc.exists():
        f = pd.read_csv(cc, dtype={"cat_id": str}).set_index("cat_id")["flag"].astype(bool)
        ok = set(f.index[~f])
    def med(v, w):
        x = per[(per.variant == v) & (per.window == w)]
        return x[x.cat_id.isin(ok)].kge.median() if ok is not None else x.kge.median()
    et = pd.concat(kern["valid"]).set_index("cat_id")["et_ratio_cfe"]
    et = et[et.index.isin(ok)] if ok is not None else et
    log(f"median flow KGE vs NWM ({'unflagged' if ok is not None else 'all'}): calib {med('baseline_cfe', 'calib'):.3f} -> "
        f"{med('calibrated', 'calib'):.3f}, valid {med('baseline_cfe', 'valid'):.3f} -> {med('calibrated', 'valid'):.3f}; "
        f"valid CFE ET / NWM ET {et.median():.3f} -> {rel(rd / 'eval_per_catchment.csv')}")


def cmd_status(a):
    work = Path(a.work).resolve()
    s = load(work)
    print(f"{rel(work)}: {s['n_cats']} catchments, {len(s['blocks'])} blocks, run folder runs/{s['name']}")
    for st in STEPS:
        n = sum(done(s, work, b, st) for b in s["blocks"])
        print(f"  {st:10s} {n}/{len(s['blocks'])}")
    print(f"  merged     {(REPO / 'runs' / s['name'] / 'best_params.csv').exists()}")


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    i = sub.add_parser("init")
    i.add_argument("config")
    i.add_argument("work")
    g = i.add_mutually_exclusive_group(required=True)
    g.add_argument("--region", help="fetch_nwm_vpu.py region folder (pulled)")
    g.add_argument("--nwm-dir", help="one target folder for all blocks")
    i.add_argument("--block", type=int, default=2000, help="catchments per block")
    i.add_argument("--cats", help="run only these catchments of the basin (CSV with cat_id; scripts/select_cats.py)")
    i.add_argument("--name", help="run folder under runs/ (default: <config folder or stem>_rust_vpu)")
    i.add_argument("--run-dir", help="run folder elsewhere than runs/<name> (ngencal vpu: its workspace)")
    i.add_argument("--orphans", action="store_true", help="add orphan reaches to each block's targets (D1.4)")
    i.add_argument("--lakes", action="store_true", help="add lake inflow to each block's targets (D1.7)")
    i.add_argument("--surface", choices=("catchment", "m"), default="catchment",
                   help="m: D1.6 form m (blocks keep upstream clusters whole; cfe-calib cluster)")
    sub.add_parser("classify").add_argument("work")
    ev = sub.add_parser("evaluate")
    ev.add_argument("work")
    ev.add_argument("--valid-start", required=True)
    ev.add_argument("--valid-end", required=True)
    ev.add_argument("--fix-gw-init", action="store_true")
    for name in STEPS + ["all", "merge", "status", "screen"]:
        p = sub.add_parser(name)
        p.add_argument("--no-screen", action="store_true", help="all: calibrate every parameter of the config")
        p.add_argument("--basins-per-class", type=int, default=3, help="screen: gaged sample basins per class")
        p.add_argument("--basin-min", type=int, default=5, help="screen: smallest sample basin (catchments)")
        p.add_argument("--basin-max", type=int, default=500, help="screen: largest sample basin (catchments)")
        p.add_argument("--seed", type=int, default=1, help="screen: sample basin choice")
        p.add_argument("work")
        p.add_argument("--procs", type=int, default=os.cpu_count(), help="Noah pass processes")
        p.add_argument("--threads", type=int, default=0, help="cfe-calib threads (0: all)")
        p.add_argument("--fix-gw-init", action="store_true")
        p.add_argument("--clean-noah", action="store_true", help="delete each block's Noah series once bundled")
    a = ap.parse_args()
    if a.cmd == "init":
        cmd_init(a)
    elif a.cmd == "merge":
        cmd_merge(a)
    elif a.cmd == "status":
        cmd_status(a)
    elif a.cmd == "classify":
        cmd_classify(a)
    elif a.cmd == "evaluate":
        cmd_evaluate(a)
    elif a.cmd == "all":
        cmd_all(a)
    elif a.cmd == "screen":
        cmd_screen(a)
    else:
        cmd_steps(a, [a.cmd])


if __name__ == "__main__":
    main()
