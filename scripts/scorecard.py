#!/usr/bin/env python3
"""Scorecard (methodology §5; thread Q0.1): one table for every run, scored the same way.

Two steps, so the slow one runs where the bundles are (the Mac or the VM) and the report runs anywhere:

  score   For each run folder (an ngencal run: bundle/, stage2.toml, best_params.csv), score the
          calibrated parameters with the Rust kernel (`cfe-calib score`) in the calibration and held-out
          windows. Writes <out>/<arm>/<gage>/score_{calib,valid}.csv plus info.json (QA flags, class,
          parameter ranges, the run's manifest if it has one). Arms:
            --arm M1=/path/runs/sweep-{gage}                      the run's own best_params.csv
            --arm M2=/path/rerun_all13/all13_500x3/{gage}         params from there; the bundle, QA and
                     --bundle-from /path/runs/sweep-{gage}        config from the run it was calibrated on
            --arm uncalibrated=/path/runs/sweep-{gage} --uncalibrated   template parameters
          {gage} is filled from --gages (a benchmark set name from ngencal/benchmarks/sets.toml, or a
          comma list).

  report  Read the scored arms and write summary.md, scorecard.json and per_catchment.csv: per arm the
          denominators, held-out nMAE (mean |sim - NWM| / mean NWM; headline, D0.7) and KGE vs the NWM target
          (median of QA-passing catchments, giant divides reported apart, and by class), nRMSE, nMAE and nRMSE over
          median NWM (diagnostic, Q0.9), KGE r / alpha / beta, NSE, top-10% NSE, log NSE, volume error high / low, ET ratio, share of
          parameters within 1% of a range bound; per arm vs --ref, the paired basin-median difference
          in nMAE and in KGE with a basin-block bootstrap 90% CI.

Not yet in v0 (methodology §5): SWE KGE, the three skill-loss gaps (need the ceiling run X2.8), routed
outlet KGE, core-hours, USGS. The kernel scores CFE on the bundle's saved Noah outputs, so held-out KGE
matches the full model's to ~1e-6 (evaluate checks it per run).

usage:
  scorecard.py score --arm NAME=DIR [--bundle-from DIR] [--uncalibrated] --gages B-dev,B-confirm \
                     --kernel rust/target/release/cfe-calib --out results/scorecard/<name> [--threads 2]
  scorecard.py report results/scorecard/<name> --ref M1 [--out DIR]
  scorecard.py baseflow results/scorecard/<name> --masks DIR --ref t2m2 --arm t2m4 --out DIR \
                        [--sensitivity NAME=MASKDIR ...]

  baseflow  (X0.7) needs arms scored with `score --series` and masks from scripts/baseflow_flags.py: per
          catchment nMAE / KGE / bias on base-flow-dominant hours and on event hours, the additive split of
          the window nMAE into the two (contrib), and nMAE over the basin's longest base-flow period; the
          D0.9 shape metrics on event hours (flash: hour-to-hour variability of sim / NWM; big: sim / NWM
          volume of the top-quartile storms); medians by arm and class, the paired basin-median difference
          arm - ref with a basin-block 90% CI, and the D0.9 guard (FAIL when an arm's basin-median flash change
          vs ref is below -0.10), overall and per class.
"""

import argparse
import json
import os
import subprocess
import sys
import tomllib
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
SETS = ROOT / "ngencal" / "benchmarks" / "sets.toml"
MEAN_FLOW_KGE = 1 - np.sqrt(2)  # KGE of a constant equal to the target's mean (benchmark, D0.2)
METRICS = ["kge", "nmae", "nrmse", "nmae_med", "nrmse_med", "kge_r", "kge_alpha", "kge_beta", "nse", "nse_high", "log_nse", "bias_high", "bias_low",
           "et_ratio_cfe", "kge_daily"]


def gage_list(spec: str) -> list[tuple[str, str]]:
    """[(gage, set name)] from set names and/or gage IDs."""
    sets = tomllib.loads(SETS.read_text()) if SETS.exists() else {}
    out = []
    for tok in spec.split(","):
        tok = tok.strip()
        if tok in sets:
            out += [(g, tok) for g in sets[tok].get("gages", [])]
        elif tok:
            out.append((tok, ""))
    return out


def windows(run_dir: Path) -> dict:
    m = tomllib.loads((run_dir / "method.toml").read_text()) if (run_dir / "method.toml").exists() else {}
    p = m.get("period", {})
    return {"calib": (p.get("calib_start", "2017-10-01"), p.get("calib_end", "2019-09-30 23:00")),
            "valid": (p.get("valid_start", "2019-10-01"), p.get("valid_end", "2021-09-30 23:00"))}


# ---------------------------------------------------------------- score
def score(a):
    name, pattern = a.arm.split("=", 1)
    out_root = Path(a.out) / name
    for gage, bset in gage_list(a.gages):
        src = Path(pattern.format(gage=gage))
        run = Path(a.bundle_from.format(gage=gage)) if a.bundle_from else src
        d = out_root / gage
        if not (run / "bundle" / "meta.json").exists():
            print(f"{name} {gage}: no bundle in {run}; skipped", file=sys.stderr)
            continue
        if (d / "info.json").exists() and not a.force:  # written last: without it the folder is unfinished
            continue
        d.mkdir(parents=True, exist_ok=True)
        cfg_text = (run / "stage2.toml").read_text()
        cfg = tomllib.loads(cfg_text)
        if a.uncalibrated:
            cats = [c["id"] for c in json.loads((run / "bundle" / "meta.json").read_text())["catchments"]]
            pd.DataFrame({"cat_id": cats}).to_csv(d / "params.csv", index=False)
        else:
            f = src / "best_params.csv"
            if not f.exists():
                print(f"{name} {gage}: no {f}; skipped", file=sys.stderr)
                d.rmdir()
                continue
            pd.read_csv(f).to_csv(d / "params.csv", index=False)
        env = dict(os.environ, RAYON_NUM_THREADS=str(a.threads))
        for win, (s, e) in windows(run).items():
            cmd = [a.kernel, "score", "--bundle", run / "bundle", "--config", run / "stage2.toml",
                   "--params", d / "params.csv", "--start", s, "--end", e, "--out", d / f"score_{win}.csv"]
            if a.series:  # per-catchment hourly target and sim (X0.7), read by `baseflow`
                cmd += ["--catchment-series", d / f"series_{win}"]
            r = subprocess.run(list(map(str, cmd)), capture_output=True, text=True, env=env)
            if r.returncode:
                raise SystemExit(f"{name} {gage} {win}: {r.stderr.strip()[-400:]}")
        tc = Path(cfg["run"]["nwm_dir"]) / "target_check.csv"
        tcd = pd.read_csv(tc).set_index("divide_id") if tc.exists() else pd.DataFrame()
        flags = qa_flags(tcd)
        giant = tcd.index[tcd["area_km2"] > GIANT_KM2].tolist() if "area_km2" in tcd else []
        if not tc.exists() and a.qa_from:
            # target check not on this machine (e.g. a Mac run scored on the laptop): take the QA flags and
            # giant divides from an earlier score of the same run
            qi = json.loads((Path(a.qa_from.format(gage=gage)) / "info.json").read_text())
            flags, giant = qi["qa_flag"], qi.get("giant", [])
        elif not tc.exists():
            print(f"{name} {gage}: no {tc}; every catchment will count as QA-excluded (use --qa-from)", file=sys.stderr)
        cls = json.loads((run / "classify.json").read_text()) if (run / "classify.json").exists() else {}
        man = src / "manifest.json"
        info = {"arm": name, "gage": gage, "set": bset, "source": str(src), "bundle": str(run / "bundle"),
                "uncalibrated": a.uncalibrated, "class": cls.get("class"), "qa_flag": flags, "giant": giant,
                "ranges": cfg.get("params", {}).get("CFE", {}),
                "manifest": json.loads(man.read_text()) if man.exists() else None}
        (d / "info.json").write_text(json.dumps(info, indent=1))
        print(f"{name} {gage}: scored", file=sys.stderr)


# ---------------------------------------------------------------- report
GROUP_OVERRIDE = {"10329500": "arid-like"}
GIANT_KM2 = 1000.0  # D1.5, same cut as scripts/fetch_nwm.py  # scripts/brief/collect.py
LOW_YIELD_MM = 1.0  # D1.10, same floor as scripts/fetch_nwm.py


def qa_flags(tcd: pd.DataFrame) -> dict:
    """QA flag per catchment from a target_check table; the low-yield floor (D1.10) is applied here too,
    so target checks cached before the low_yield column existed get it."""
    fl = tcd["flag"].astype(bool) if "flag" in tcd else pd.Series(False, index=tcd.index)
    if "runoff_mm_yr" in tcd:
        fl = fl | (tcd["runoff_mm_yr"].fillna(0) < LOW_YIELD_MM)
    return fl.to_dict()


def qa_now(i: dict) -> dict:
    """QA flags from the run's current target check (falls back to those stored at score time)."""
    try:
        cfg = tomllib.loads((Path(i["source"]) / "stage2.toml").read_text())
        tc = Path(cfg["run"]["nwm_dir"]) / "target_check.csv"
        return qa_flags(pd.read_csv(tc).set_index("divide_id"))
    except (OSError, KeyError, ValueError):
        return i["qa_flag"]


def pegged(params: pd.DataFrame, ranges: dict) -> float:
    """Share of calibrated parameter values within 1% of a range bound (in the search's own scale)."""
    hits, n = 0, 0
    for k, r in ranges.items():
        col = f"CFE.{k}"
        if col not in params:
            continue
        v = params[col].dropna().to_numpy(float)
        lo, hi = float(r[0]), float(r[1])
        if len(r) > 2 and r[2] == "log":
            v, lo, hi = np.log10(np.clip(v, 1e-30, None)), np.log10(lo), np.log10(hi)
        u = (v - lo) / (hi - lo)
        hits += int(((u < 0.01) | (u > 0.99)).sum())
        n += len(u)
    return hits / n if n else float("nan")


def load(root: Path) -> tuple[pd.DataFrame, dict]:
    rows, info = [], {}
    for d in sorted(p for p in root.glob("*/*") if (p / "info.json").exists()):
        i = json.loads((d / "info.json").read_text())
        arm, gage = i["arm"], i["gage"]
        info[(arm, gage)] = i
        sc = {w: pd.read_csv(d / f"score_{w}.csv").set_index("cat_id") for w in ("calib", "valid")}
        v = sc["valid"].copy()
        v.columns = [f"{c}" for c in v.columns]
        v["kge_calib"] = sc["calib"]["kge"]
        if "nmae" in sc["calib"]:
            v["nmae_calib"] = sc["calib"]["nmae"]
        v["arm"], v["gage"], v["set"] = arm, gage, i["set"]
        v["group"] = GROUP_OVERRIDE.get(gage, i["class"])
        v["giant"] = v.index.isin(i.get("giant", []))
        i["qa_flag"] = qa_now(i)
        v["qa_ok"] = np.array([not i["qa_flag"].get(c, True) for c in v.index]) & ~v["giant"].to_numpy()
        rows.append(v.reset_index())
        if not i["uncalibrated"]:
            p = pd.read_csv(d / "params.csv")
            info[(arm, gage)]["pegged"] = pegged(p, i["ranges"])
    return pd.concat(rows, ignore_index=True), info


def basin_paired(diff: pd.Series, gages: pd.Series, n_boot=2000, seed=0):
    """Per-catchment paired difference -> median per basin -> median across basins, with a basin-block
    bootstrap 90% CI (methodology §5; same as scripts/optimizer_compare.py)."""
    per = diff.groupby(gages.values).median()
    vals = per.to_numpy()
    rng = np.random.default_rng(seed)
    boots = np.median(rng.choice(vals, size=(n_boot, len(vals)), replace=True), axis=1)
    return float(np.median(vals)), float(np.quantile(boots, 0.05)), float(np.quantile(boots, 0.95)), \
        float((per > 0).mean()), len(vals)


def report(a):
    root = Path(a.folder)
    out = Path(a.out or root)
    out.mkdir(parents=True, exist_ok=True)
    df, info = load(root)
    arms = list(dict.fromkeys(df.arm))
    ok = df[df.qa_ok]
    # only basins every arm has, so arms are compared on the same catchments
    common = set.intersection(*(set(df[df.arm == x].gage) for x in arms))
    ok = ok[ok.gage.isin(common)]
    df.to_csv(out / "per_catchment.csv", index=False)  # read back with dtype={"gage": str}

    card = {}
    for x in arms:
        s = ok[ok.arm == x]
        allx = df[(df.arm == x) & df.gage.isin(common)]
        bm = s.groupby("gage").kge.median()
        peg = [info[(x, g)].get("pegged") for g in common if (x, g) in info]
        peg = [p for p in peg if p is not None and np.isfinite(p)]
        mans = {info[(x, g)]["manifest"]["tag"] for g in common if info.get((x, g), {}).get("manifest")}
        gi = allx[allx.giant]
        card[x] = {"basins": len(common), "catchments": len(s), "excluded_qa": int(len(allx) - len(s) - len(gi)),
                   "giant": int(len(gi)), "kge_valid_giant": gi.kge.median() if len(gi) else None,
                   "kge_calib": s.kge_calib.median(), "kge_valid": s.kge.median(),
                   "kge_valid_basin_median": bm.median(),
                   "nmae_calib": s.nmae_calib.median() if "nmae_calib" in s else None,
                   "nmae_valid_basin_median": s.groupby("gage").nmae.median().median() if "nmae" in s else None,
                   **{m: s[m].median() for m in METRICS if m in s and m != "kge"},
                   # catchments whose median target is under 1% of its mean: nmae_med / nrmse_med are NaN there
                   # (kernel MEDIAN_FLOOR_FRAC) and left out of their medians
                   "med_undefined": int(s.nmae_med.isna().sum()) if "nmae_med" in s else None,
                   "pegged": float(np.median(peg)) if peg else None,
                   "by_group": s.groupby("group").kge.median().round(3).to_dict(),
                   "by_group_nmae": s.groupby("group").nmae.median().round(3).to_dict() if "nmae" in s else {},
                   "basins_by_group": s.groupby("group").gage.nunique().to_dict(),
                   "by_set": s.groupby("set").kge.median().round(3).to_dict(),
                   "by_set_nmae": s.groupby("set").nmae.median().round(3).to_dict() if "nmae" in s else {},
                   "tags": sorted(mans)}
    ref = a.ref if a.ref in arms else None
    if ref:
        r = ok[ok.arm == ref].set_index(["gage", "cat_id"])
        for x in arms:
            if x == ref:
                continue
            s = ok[ok.arm == x].set_index(["gage", "cat_id"])
            idx = s.index.intersection(r.index)
            d = s.loc[idx, "kge"] - r.loc[idx, "kge"]
            m, lo, hi, share, nb = basin_paired(d, pd.Series(idx.get_level_values("gage")))
            card[x]["vs_ref"] = {"ref": ref, "basin_diff": m, "ci90": [lo, hi], "basins_better": share,
                                 "catchment_diff_median": float(d.median()),
                                 "catchments_better_0.05": float((d > 0.05).mean()),
                                 "catchments_worse_0.05": float((d < -0.05).mean())}
            if "nmae" in s and "nmae" in r:
                # improvement = ref nMAE - arm nMAE, so positive is better (as for KGE)
                dn = r.loc[idx, "nmae"] - s.loc[idx, "nmae"]
                m, lo, hi, share, nb = basin_paired(dn, pd.Series(idx.get_level_values("gage")))
                card[x]["vs_ref_nmae"] = {"ref": ref, "basin_diff": m, "ci90": [lo, hi], "basins_better": share,
                                          "catchment_diff_median": float(dn.median()),
                                          "catchments_better_0.05": float((dn > 0.05).mean()),
                                          "catchments_worse_0.05": float((dn < -0.05).mean())}
    (out / "scorecard.json").write_text(json.dumps(card, indent=1, default=float))
    (out / "summary.md").write_text(markdown(card, arms, ref, ok, root))
    print((out / "summary.md").read_text())


def f(v, p=2, sign=False):
    if v is None or (isinstance(v, float) and not np.isfinite(v)):
        return "–"
    return f"{v:+.{p}f}" if sign else f"{v:.{p}f}"


def markdown(card, arms, ref, ok, root) -> str:
    c0 = card[arms[0]]
    L = [f"# Scorecard: {root.name}", "",
         f"{c0['basins']} basins; per arm the median over QA-passing catchments "
         f"(QA-excluded: {', '.join(f'{x} {card[x]['excluded_qa']}' for x in arms)}; giant divides "
         f"> {GIANT_KM2:.0f} km2 reported apart, D1.5: "
         f"{', '.join(f'{x} {card[x]['giant']} (KGE {f(card[x]['kge_valid_giant'])})' for x in arms)}). "
         "Hourly, vs the NWM target, "
         "held-out WY2020–21 unless marked calib. Kernel scores (CFE on the bundle's Noah outputs). "
         f"nMAE = mean |sim − NWM| / mean NWM, lower is better (headline, D0.7). Mean-flow benchmark KGE {MEAN_FLOW_KGE:.2f}.", ""]
    tags = {x: ", ".join(card[x]["tags"]) for x in arms if card[x]["tags"]}
    if tags:
        L += ["Run tags: " + "; ".join(f"{x} {t}" for x, t in tags.items()), ""]
    L += ["## Main", "",
          "| arm | catchments | **nMAE held-out** | nMAE calib | basin-median nMAE | KGE held-out | KGE calib | basin-median KGE | nRMSE | nMAE/med | nRMSE/med | r | α | β | NSE | top-10% NSE | log NSE | vol err high | vol err low | ET ratio | pegged |",
          "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for x in arms:
        c = card[x]
        L.append(f"| {x} | {c['catchments']} | **{f(c.get('nmae'))}** | {f(c.get('nmae_calib'))} | "
                 f"{f(c.get('nmae_valid_basin_median'))} | {f(c['kge_valid'])} | {f(c['kge_calib'])} | "
                 f"{f(c['kge_valid_basin_median'])} | {f(c.get('nrmse'))} | {f(c.get('nmae_med'))} | {f(c.get('nrmse_med'))} | {f(c.get('kge_r'))} | {f(c.get('kge_alpha'))} | {f(c.get('kge_beta'))} | {f(c.get('nse'))} | "
                 f"{f(c.get('nse_high'))} | {f(c.get('log_nse'))} | {f(c.get('bias_high'), 2, True)} | "
                 f"{f(c.get('bias_low'), 2, True)} | {f(c.get('et_ratio_cfe'))} | "
                 f"{'–' if c['pegged'] is None else f'{c['pegged']:.0%}'} |")
    if ref and len(arms) > 1:
        L += ["", f"## Paired vs {ref}", "",
              "Per-catchment difference in held-out score → median per basin → median across basins; basin-block "
              "bootstrap 90% CI. Positive = better than the reference for both metrics (nMAE as ref − arm). "
              "KGE seed noise floor ≈ ±0.02 at basin median (F0.5).", "",
              "| arm | metric | basin diff [90% CI] | basins better | catchment diff (median) | catchments better / worse by 0.05 |",
              "|---|---|---|---|---|---|"]
        for x, key, lab in [(x, k, l) for x in arms for k, l in (("vs_ref_nmae", "nMAE"), ("vs_ref", "KGE"))]:
            v = card[x].get(key)
            if v:
                L.append(f"| {x} | {lab} | {f(v['basin_diff'], 3, True)} [{f(v['ci90'][0], 3, True)}, {f(v['ci90'][1], 3, True)}] | "
                         f"{v['basins_better']:.0%} | {f(v['catchment_diff_median'], 3, True)} | "
                         f"{v['catchments_better_0.05']:.0%} / {v['catchments_worse_0.05']:.0%} |")
    groups = sorted({g for x in arms for g in card[x]["by_group"]})
    L += ["", "## Held-out nMAE / KGE by class", "", "| class | basins | " + " | ".join(arms) + " |",
          "|---|---|" + "---|" * len(arms)]
    for g in groups:
        L.append(f"| {g} | {card[arms[0]]['basins_by_group'].get(g, '')} | "
                 + " | ".join(f"{f(card[x]['by_group_nmae'].get(g))} / {f(card[x]['by_group'].get(g))}" for x in arms) + " |")
    sets = sorted({s for x in arms for s in card[x]["by_set"] if s})
    if sets:
        L += ["", "## Held-out nMAE / KGE by benchmark set", "", "| set | " + " | ".join(arms) + " |",
              "|---|" + "---|" * len(arms)]
        for s in sets:
            L.append(f"| {s} | " + " | ".join(f"{f(card[x]['by_set_nmae'].get(s))} / {f(card[x]['by_set'].get(s))}" for x in arms) + " |")
    L += ["", "Not yet in v0: SWE KGE, skill-loss gaps (X2.8), routed outlet KGE, core-hours, USGS.",
          "Columns: r, α (sd ratio), β (mean ratio) are the KGE parts; top-10% NSE uses the time steps where the "
          "target is in its top 10%, against that subset's mean; log NSE uses ln(Q + 1% of mean target); vol err "
          "high / low is the volume error in the target's top 10% / bottom 30%; pegged is the median share of "
          "calibrated values within 1% of a range bound. nRMSE (RMSE / mean NWM) is kept as a flashiness / "
          "peak-error flag: it tracks how flashy a basin is more than how close the fit is (F0.9). nMAE/med and "
          "nRMSE/med divide by the median NWM flow instead of the mean (diagnostic, Q0.9); they are undefined (NaN, "
          "left out of the median) where the median target is under 1% of its mean: "
          f"{', '.join(f'{x} {card[x].get('med_undefined')}' for x in arms)} catchments.", ""]
    return "\n".join(L)


# ---------------------------------------------------------------- baseflow (X0.7)
MIN_HOURS = 48  # fewer flagged (or unflagged) hours than this in a window: subset metrics NaN


def _kge(s: np.ndarray, o: np.ndarray) -> float:
    """KGE (2009, population sd), as the kernel's flowmetric::Metric::Kge."""
    if len(o) < MIN_HOURS:
        return float("nan")
    ms, mo, ss, so = s.mean(), o.mean(), s.std(), o.std()
    if not (so > 0 and ss > 0 and mo != 0):
        return float("nan")
    r = ((s - ms) * (o - mo)).mean() / (ss * so)
    return float(1 - np.sqrt((r - 1) ** 2 + (ss / so - 1) ** 2 + (ms / mo - 1) ** 2))


def split_metrics(obs: np.ndarray, sim: np.ndarray, m: np.ndarray, period=None) -> dict:
    """Base-flow / event split of one catchment's window. m: uint8 mask over the same steps (1 base flow,
    0 event, 255 no data). nMAE_x_win = mean_x |e| / mean NWM over the whole window (comparable across
    subsets); nMAE_x_sub = mean_x |e| / mean NWM over subset x. contrib_x = sum_x |e| / sum_all NWM, so
    contrib_bf + contrib_ev = nMAE over the window. bias_x = sum_x (sim - NWM) / sum_all NWM.
    period: (i0, i1) inclusive indices into the window (the basin's longest base-flow period)."""
    ok = (m != 255) & np.isfinite(obs) & np.isfinite(sim)
    o, s, mm = obs[ok], sim[ok], m[ok]
    e = np.abs(s - o)
    mo = o.mean()
    out = {"hours": int(ok.sum()), "share_bf": float((mm == 1).mean()) if len(mm) else float("nan"),
           "nmae_all": float(e.mean() / mo) if mo > 0 else float("nan")}
    for k, sel in (("bf", mm == 1), ("ev", mm == 0)):
        n = int(sel.sum())
        enough = n >= MIN_HOURS and mo > 0
        out[f"nmae_{k}_win"] = float(e[sel].mean() / mo) if enough else float("nan")
        msub = o[sel].mean() if n else float("nan")
        out[f"nmae_{k}_sub"] = float(e[sel].mean() / msub) if enough and msub > 0 else float("nan")
        out[f"contrib_{k}"] = float(e[sel].sum() / o.sum()) if mo > 0 else float("nan")
        out[f"bias_{k}"] = float((s[sel] - o[sel]).sum() / o.sum()) if mo > 0 else float("nan")
        out[f"kge_{k}"] = _kge(s[sel], o[sel])
    if period is not None:
        i0, i1 = period
        po, ps = obs[i0:i1 + 1], sim[i0:i1 + 1]
        f_ = np.isfinite(po) & np.isfinite(ps)
        pe = np.abs(ps[f_] - po[f_]).mean()
        out["nmae_long_sub"] = float(pe / po[f_].mean()) if f_.any() and po[f_].mean() > 0 else float("nan")
        out["nmae_long_win"] = float(pe / mo) if f_.any() and mo > 0 else float("nan")
        out["bias_long_sub"] = float((ps[f_] - po[f_]).sum() / po[f_].sum()) if f_.any() and po[f_].sum() > 0 else float("nan")
    return out


# D0.9 shape guard: event-hour flashiness and big-storm volume (reference implementation:
# scripts/experiments/X2.10/analyze.py, which can import shape_metrics from here)
FLASH_MIN_PAIRS = 10   # flash is NaN with this many or fewer consecutive event-hour pairs
STORM_MIN_HOURS = 12   # a storm is a run of at least this many consecutive event hours
STORM_MIN_COUNT = 8    # big is NaN with fewer storms than this
FLASH_GUARD = -0.10    # D0.9: an arm fails if its basin-median flash change vs the reference is below this


def shape_metrics(obs: np.ndarray, sim: np.ndarray, m: np.ndarray) -> dict:
    """Hydrograph shape on event hours of one catchment's window (D0.9). m: uint8 X0.7 mask over the same
    steps (0 event, 1 base flow, 255 no data); hours with flag 255 or a NaN target are never used.
    flash = std of hourly differences of sim over consecutive event-hour pairs / the same for NWM (1 = as
    flashy as NWM, < 1 smoother); NaN with <= FLASH_MIN_PAIRS pairs. big = sum sim / sum NWM over the storms
    (runs of >= STORM_MIN_HOURS consecutive event hours) in the top quartile by NWM volume; NaN with fewer
    than STORM_MIN_COUNT storms. Same arithmetic as X2.10/analyze.py (a NaN sim hour gives NaN)."""
    q, s = obs, sim
    ok = np.isfinite(q) & (m != 255)
    ev = ok & (m == 0)
    d_ev = ev[1:] & ev[:-1]
    npairs = int(d_ev.sum())
    out = {"flash": float(np.std(np.diff(s)[d_ev]) / max(np.std(np.diff(q)[d_ev]), 1e-12))
           if npairs > FLASH_MIN_PAIRS else float("nan"),
           "big": float("nan"), "flash_pairs": npairs}
    e = np.flatnonzero(np.diff(np.r_[0, ev.astype(np.int8), 0]))
    segs = [(a, b) for a, b in zip(e[::2], e[1::2]) if b - a >= STORM_MIN_HOURS]
    out["storms"] = len(segs)
    if len(segs) >= STORM_MIN_COUNT:
        vq = np.array([q[a:b].sum() for a, b in segs])
        vs = np.array([s[a:b].sum() for a, b in segs])
        t = vq >= np.quantile(vq, 0.75)
        out["big"] = float(vs[t].sum() / vq[t].sum())
    return out


def shape_guard(basin_diff: float, limit: float = FLASH_GUARD) -> str:
    """D0.9 verdict on the basin-median change in flash (arm - ref): FAIL below the limit."""
    if basin_diff is None or not np.isfinite(basin_diff):
        return "n/a"
    return "FAIL" if basin_diff < limit else "PASS"


def read_series(d: Path):
    h = json.loads((d / "series.json").read_text())
    n, c = h["n_steps"], len(h["catchments"])
    v = np.fromfile(d / "series.f32", "<f4").reshape(c, 2, n).astype(float)
    return h, v[:, 0], v[:, 1]


def baseflow_rows(root: Path, masks: Path, wins=("valid", "calib")) -> pd.DataFrame:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from baseflow_flags import read_mask
    rows = []
    cache = {}
    for d in sorted(p for p in root.glob("*/*") if (p / "info.json").exists()):
        i = json.loads((d / "info.json").read_text())
        arm, gage = i["arm"], i["gage"]
        if not (masks / gage / "baseflow_mask.json").exists():
            print(f"{arm} {gage}: no mask in {masks}; skipped", file=sys.stderr)
            continue
        if gage not in cache:
            cache = {gage: read_mask(masks / gage)}
        mh, M, BM = cache[gage]
        for w in wins:
            sd = d / f"series_{w}"
            if not (sd / "series.json").exists():
                continue
            h, obs, sim = read_series(sd)
            if h["catchments"] != mh["catchments"]:
                raise SystemExit(f"{arm} {gage}: series and mask catchments differ")
            if h["bundle_start_time"] != mh["bundle_start_time"] or [h["k0"], h["k1"]] != mh["windows"][w]:
                raise SystemExit(f"{arm} {gage} {w}: series window {h['k0']}..{h['k1']} from {h['bundle_start_time']} "
                                 f"vs mask {mh['windows'][w]} from {mh['bundle_start_time']}")
            k0, k1 = h["k0"], h["k1"]
            lg = (mh.get("basin") or {}).get("longest", {}).get(w)
            period = (lg["start"] - k0, lg["end"] - k0) if lg else None
            for j, cat in enumerate(h["catchments"]):
                r = split_metrics(obs[j], sim[j], M[j, k0:k1 + 1], period)
                r |= shape_metrics(obs[j], sim[j], M[j, k0:k1 + 1])
                rows.append({"arm": arm, "gage": gage, "window": w, "cat_id": cat, **r,
                             "long_hours": lg["hours"] if lg else 0})
            if period:  # the basin-sum target and simulation over the longest period
                bo, bs = obs.sum(0)[period[0]:period[1] + 1], sim.sum(0)[period[0]:period[1] + 1]
                rows.append({"arm": arm, "gage": gage, "window": w, "cat_id": "_basin",
                             "nmae_long_sub": float(np.abs(bs - bo).mean() / bo.mean()),
                             "bias_long_sub": float((bs - bo).sum() / bo.sum()), "long_hours": lg["hours"]})
    return pd.DataFrame(rows)


BF_COLS = ["share_bf", "nmae_all", "nmae_bf_win", "nmae_ev_win", "nmae_bf_sub", "nmae_ev_sub", "contrib_bf",
           "contrib_ev", "bias_bf", "bias_ev", "kge_bf", "kge_ev", "nmae_long_sub", "nmae_long_win", "bias_long_sub",
           "flash", "big"]
BF_PAIRED = ["nmae_all", "contrib_bf", "contrib_ev", "nmae_bf_win", "nmae_ev_win", "nmae_bf_sub", "nmae_ev_sub",
             "kge_bf", "kge_ev", "nmae_long_sub", "flash", "big"]
BF_PAIRED_CLASS = ["nmae_all", "contrib_bf", "contrib_ev", "nmae_bf_win", "nmae_ev_win", "kge_bf", "kge_ev",
                   "nmae_long_sub", "flash", "big"]


def baseflow_tables(root: Path, masks: Path, ref: str, arm: str):
    """Per-catchment split metrics joined to the scorecard's QA / class columns; the card dict."""
    df, _ = load(root)
    keys = df[["arm", "gage", "cat_id", "qa_ok", "group", "set"]]
    bf = baseflow_rows(root, masks)
    basin = bf[bf.cat_id == "_basin"]
    bf = bf[bf.cat_id != "_basin"].merge(keys, on=["arm", "gage", "cat_id"], how="left")
    ok = bf[bf.qa_ok.fillna(False).astype(bool)]
    arms = list(dict.fromkeys(ok.arm))
    common = set.intersection(*(set(ok[ok.arm == x].gage) for x in arms))
    ok = ok[ok.gage.isin(common)]
    card = {"masks": str(masks), "basins": len(common), "arms": arms, "windows": {}}
    for w in ("valid", "calib"):
        s = ok[ok.window == w]
        if s.empty:
            continue
        cw = {"by_arm": {}, "by_class": {}, "paired": {}, "paired_by_class": {}, "basin_long": {}, "guard": {}}
        for x in arms:
            sx = s[s.arm == x]
            cw["by_arm"][x] = {"catchments": len(sx), **{c: float(sx[c].median()) for c in BF_COLS if c in sx},
                               "mean_contrib_bf": float(sx.contrib_bf.mean()), "mean_contrib_ev": float(sx.contrib_ev.mean())}
            cw["by_class"][x] = {g: {"basins": int(sg.gage.nunique()), "catchments": len(sg),
                                     **{c: float(sg[c].median()) for c in BF_COLS if c in sg}}
                                 for g, sg in sx.groupby("group")}
            bx = basin[(basin.arm == x) & (basin.window == w) & basin.gage.isin(common)]
            cw["basin_long"][x] = {"median_nmae_long_basin_sum": float(bx.nmae_long_sub.median()),
                                   "median_hours": float(bx.long_hours.median())}
        if ref in arms:
            r = s[s.arm == ref].set_index(["gage", "cat_id"])
            for x in arms:
                if x == ref:
                    continue
                sx = s[s.arm == x].set_index(["gage", "cat_id"])
                idx = sx.index.intersection(r.index)
                g = pd.Series(idx.get_level_values("gage"))
                pw = {}
                for c in BF_PAIRED:
                    dd = (sx.loc[idx, c] - r.loc[idx, c]).dropna()  # arm - ref
                    m, lo, hi, share, nb = basin_paired(dd, pd.Series(dd.index.get_level_values("gage")))
                    pw[c] = {"basin_diff": m, "ci90": [lo, hi], "basins_up": share, "basins": nb,
                             "catchment_mean": float(dd.mean())}
                cw["paired"][x] = pw
                grp = sx.loc[idx, "group"]
                cw["paired_by_class"][x] = {}
                for gname in sorted(grp.unique()):
                    sel = (grp == gname).to_numpy()
                    pc = {}
                    for c in BF_PAIRED_CLASS:
                        dd = (sx.loc[idx[sel], c] - r.loc[idx[sel], c]).dropna()
                        if len(dd):
                            m, lo, hi, share, nb = basin_paired(dd, pd.Series(dd.index.get_level_values("gage")))
                            pc[c] = {"basin_diff": m, "ci90": [lo, hi], "basins": nb}
                    cw["paired_by_class"][x][gname] = pc
                # D0.9 guard on the basin-median flash change, overall and per class
                gd = {"all": pw.get("flash")} | {g: pc.get("flash") for g, pc in cw["paired_by_class"][x].items()}
                cw["guard"][x] = {k: ({"basin_diff": v["basin_diff"], "ci90": v["ci90"], "basins": v["basins"],
                                       "verdict": shape_guard(v["basin_diff"])} if v else
                                      {"basin_diff": None, "ci90": [None, None], "basins": 0, "verdict": "n/a"})
                                  for k, v in gd.items()}
        card["windows"][w] = cw
    return bf, basin, card


def baseflow(a):
    root, masks = Path(a.folder), Path(a.masks)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    bf, basin, card = baseflow_tables(root, masks, a.ref, a.arm)
    mh = json.loads(next(masks.glob("*/baseflow_mask.json")).read_text())
    card["mask_method"] = mh.get("method")
    sens = {}
    for spec in a.sensitivity or []:
        name, d = spec.split("=", 1)
        _, _, c2 = baseflow_tables(root, Path(d), a.ref, a.arm)
        c2["mask_method"] = json.loads(next(Path(d).glob("*/baseflow_mask.json")).read_text()).get("method")
        sens[name] = c2
    card["sensitivity"] = {k: {"mask_method": v["mask_method"], "valid": v["windows"].get("valid")} for k, v in sens.items()}
    bf.to_csv(out / "per_catchment_baseflow.csv", index=False)
    basin.to_csv(out / "basin_longest.csv", index=False)
    (out / "baseflow.json").write_text(json.dumps(card, indent=1, default=float))
    md = baseflow_markdown(card, a.ref, a.arm, root)
    (out / "baseflow_tables.md").write_text(md)
    print(md)


def _ci(v, p=3):
    return f"{f(v['basin_diff'], p, True)} [{f(v['ci90'][0], p, True)}, {f(v['ci90'][1], p, True)}]"


def guard_line(arm: str, ref: str, subset: str, v: dict) -> str:
    """One D0.9 guard line: change in basin-median flash vs ref with its 90% CI and the verdict."""
    nb = v["basins"]
    lab = "" if subset == "all" else f" ({subset}, {nb} basin{'' if nb == 1 else 's'})"
    return (f"- {arm}{lab}: D0.9 guard: flashiness ratio change vs {ref} = {f(v['basin_diff'], 2, True)} "
            f"[{f(v['ci90'][0], 2, True)}, {f(v['ci90'][1], 2, True)}] → {v['verdict']} (limit {FLASH_GUARD:+.2f})"
            + ("" if subset == "all" else ", information only"))


def baseflow_markdown(card, ref, arm, root) -> str:
    arms = card["arms"]
    mm = card.get("mask_method") or {}
    L = [f"# Base-flow / event split: {root.name}", "",
         f"{card['basins']} basins with a bundle; medians over QA-passing catchments. Mask: {mm.get('filter')} "
         f"BFImax {mm.get('bfimax')}, threshold {mm.get('threshold')} (base flow / total), recession constant = "
         f"{mm.get('a_quantile')} quantile of 24 h recession rates per catchment. "
         "nMAE·win = mean |sim − NWM| over the subset's hours / mean NWM over the whole window (comparable across "
         "subsets, headline); nMAE·sub = the same over the subset's own mean NWM. contrib = Σ_subset |e| / Σ_window NWM "
         "(contrib bf + contrib ev = window nMAE per catchment). Longest = the basin's longest contiguous "
         "base-flow-dominant period in the window (basin-sum target), nMAE over the subset mean. "
         "Shape (D0.9): flash = std of hour-to-hour changes of sim / NWM over consecutive event hours (1 = as "
         f"flashy as NWM, < 1 smoother); big = Σ sim / Σ NWM over the top-quartile storms by NWM volume (storm = "
         f">= {STORM_MIN_HOURS} consecutive event hours; NaN with < {STORM_MIN_COUNT} storms). D0.9 guard: an arm "
         f"fails if its basin-median flash change vs {ref} is below {FLASH_GUARD:+.2f}. Only the all-basin, held-out "
         "guard is binding (Will, 2026-12-05): per-class flash ratios are heavy-tailed where NWM's event-hour flow "
         "is nearly flat, so per-class lines are information only.", ""]
    for w, title in (("valid", "Held-out WY2020–21"), ("calib", "Calibration window WY2018–19")):
        cw = card["windows"].get(w)
        if not cw:
            continue
        L += [f"## {title}", "",
              "| arm | catchments | hours flagged | nMAE | flash | big | contrib bf | contrib ev | nMAE·win bf | nMAE·win ev | nMAE·sub bf | nMAE·sub ev | KGE bf | KGE ev | bias bf | bias ev | nMAE longest | longest, basin sum |",
              "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
        for x in arms:
            c = cw["by_arm"][x]
            L.append(f"| {x} | {c['catchments']} | {c['share_bf']:.0%} | {f(c['nmae_all'])} | {f(c.get('flash'), 3)} | {f(c.get('big'), 3)} | {f(c['contrib_bf'])} | "
                     f"{f(c['contrib_ev'])} | {f(c['nmae_bf_win'])} | {f(c['nmae_ev_win'])} | {f(c['nmae_bf_sub'])} | "
                     f"{f(c['nmae_ev_sub'])} | {f(c['kge_bf'])} | {f(c['kge_ev'])} | {f(c['bias_bf'], 2, True)} | "
                     f"{f(c['bias_ev'], 2, True)} | {f(c.get('nmae_long_sub'))} | {f(cw['basin_long'][x]['median_nmae_long_basin_sum'])} |")
        L += ["", f"Longest base-flow period: median {cw['basin_long'][arms[0]]['median_hours']:.0f} h per basin.", ""]
        if cw["paired"]:
            L += [f"Paired, arm − {ref} (per catchment → basin median → median over basins, basin-block bootstrap "
                  "90% CI; nMAE / contrib: negative = arm better; KGE: positive = arm better):", "",
                  "| arm | " + " | ".join(BF_PAIRED) + " |", "|---|" + "---|" * len(BF_PAIRED)]
            for x, pw in cw["paired"].items():
                L.append(f"| {x} | " + " | ".join(_ci(pw[c]) if c in pw else "–" for c in BF_PAIRED) + " |")
            if arm in cw["paired"]:
                pw = cw["paired"][arm]
                tot = pw["nmae_all"]["catchment_mean"]
                L += ["", f"{arm} − {ref}, catchment means (additive): ΔnMAE {tot:+.3f} = Δcontrib bf "
                      f"{pw['contrib_bf']['catchment_mean']:+.3f} + Δcontrib ev {pw['contrib_ev']['catchment_mean']:+.3f}"
                      + (f" (base-flow hours carry {pw['contrib_bf']['catchment_mean'] / tot:.0%} of the change)." if tot else "."), ""]
        classes = sorted({g for x in arms for g in cw["by_class"][x]})
        L += ["By class (medians; per arm: hours flagged · nMAE·win bf / ev · KGE bf / ev · nMAE longest · flash / big):", "",
              "| class | basins | " + " | ".join(arms) + " |", "|---|---|" + "---|" * len(arms)]
        for g in classes:
            cells = []
            for x in arms:
                c = cw["by_class"][x].get(g)
                cells.append("–" if not c else f"{c['share_bf']:.0%} · {f(c['nmae_bf_win'])} / {f(c['nmae_ev_win'])} · "
                             f"{f(c['kge_bf'])} / {f(c['kge_ev'])} · {f(c.get('nmae_long_sub'))} · "
                             f"{f(c.get('flash'), 3)} / {f(c.get('big'), 3)}")
            nb = next((cw["by_class"][x][g]["basins"] for x in arms if g in cw["by_class"][x]), "")
            L.append(f"| {g} | {nb} | " + " | ".join(cells) + " |")
        if arm in cw.get("paired_by_class", {}):
            cols = BF_PAIRED_CLASS
            L += ["", f"Paired {arm} − {ref} by class (basin median of per-catchment differences, 90% CI):", "",
                  "| class | basins | " + " | ".join(cols) + " |", "|---|---|" + "---|" * len(cols)]
            for g, pc in cw["paired_by_class"][arm].items():
                nb = pc.get("nmae_all", {}).get("basins", "")
                L.append(f"| {g} | {nb} | " + " | ".join(_ci(pc[c]) if c in pc else "–" for c in cols) + " |")
        if cw.get("guard"):
            L += [""] + [guard_line(x, ref, k, v) for x, gx in cw["guard"].items() for k, v in gx.items()]
        L.append("")
    if card.get("sensitivity"):
        L += ["## Mask sensitivity (held-out)", "",
              f"| mask | hours flagged ({arm}) | Δ nMAE·win bf | Δ nMAE·win ev | Δ contrib bf | Δ contrib ev | Δ KGE bf | Δ KGE ev | share of Δ nMAE on bf hours |",
              "|---|---|---|---|---|---|---|---|---|"]
        rows = [("main", card["windows"].get("valid"), card.get("mask_method"))] + \
               [(k, v["valid"], v["mask_method"]) for k, v in card["sensitivity"].items()]
        for name, cw, mm in rows:
            if not cw or arm not in cw["paired"]:
                continue
            pw = cw["paired"][arm]
            tot = pw["nmae_all"]["catchment_mean"]
            lab = f"{name} (BFImax {mm.get('bfimax')}, thr {mm.get('threshold')}, a q{mm.get('a_quantile')})"
            L.append(f"| {lab} | {cw['by_arm'][arm]['share_bf']:.0%} | {_ci(pw['nmae_bf_win'])} | {_ci(pw['nmae_ev_win'])} | "
                     f"{_ci(pw['contrib_bf'])} | {_ci(pw['contrib_ev'])} | {_ci(pw['kge_bf'])} | {_ci(pw['kge_ev'])} | "
                     f"{pw['contrib_bf']['catchment_mean'] / tot:.0%} |")
        L.append("")
    return "\n".join(L)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("score")
    s.add_argument("--arm", required=True, help="NAME=DIR pattern with {gage}")
    s.add_argument("--bundle-from", help="run folder pattern holding bundle/, stage2.toml, classify.json")
    s.add_argument("--uncalibrated", action="store_true")
    s.add_argument("--gages", required=True)
    s.add_argument("--kernel", required=True)
    s.add_argument("--out", required=True)
    s.add_argument("--threads", type=int, default=2)
    s.add_argument("--force", action="store_true")
    s.add_argument("--series", action="store_true",
                   help="also write per-catchment hourly series (series_{calib,valid}/, for `baseflow`)")
    s.add_argument("--qa-from", help="scored-arm folder pattern with {gage} whose info.json supplies the QA flags "
                   "when the run's target_check.csv is not on this machine")
    r = sub.add_parser("report")
    r.add_argument("folder")
    r.add_argument("--ref")
    r.add_argument("--out")
    b = sub.add_parser("baseflow", help="base-flow / event split of scored arms with series (X0.7)")
    b.add_argument("folder", help="scored arms (score --series)")
    b.add_argument("--masks", required=True, help="baseflow_flags.py output folder (<gage>/baseflow_mask.*)")
    b.add_argument("--ref", default="t2m2")
    b.add_argument("--arm", default="t2m4", help="the arm whose gain over --ref is decomposed")
    b.add_argument("--sensitivity", action="append", help="NAME=MASKDIR, other mask variants (held-out table)")
    b.add_argument("--out", required=True)
    a = ap.parse_args()
    {"score": score, "report": report, "baseflow": baseflow}[a.cmd](a)


if __name__ == "__main__":
    main()
