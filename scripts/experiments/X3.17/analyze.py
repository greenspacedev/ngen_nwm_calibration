"""X3.17 analysis after pingpong.py (run, pick) and score.sh / scorecard.py report + baseflow.

    analyze.py --work <work> --scored <scored> --masks <masks> --baseflow <baseflow out dir (ref M4r)> \
               --t2 <main>/runs/x04_t2 --out results/x317_pingpong

Writes into --out:
  gw_params.csv / .md   groundwater parameters per arm (M4, M4r, PP phase 1, PP final, PPc phase 1, PPc final) and
                        the recession index k0 = Cgw * expon / max_gw_storage [1/h] (CFE's GW outflow
                        Cgw (exp(expon S / Smax) - 1) linearized at S -> 0; smaller = slower GW recession)
  recession.csv / .md   held-out recession rate CFE / NWM on base-flow hours: hours t with t and t + 24 h both
                        base-flow dominant and the NWM target falling; rate = -ln(Q(t+24) / Q(t)) / 24 for target
                        and simulation at the same hours, median of each per catchment (>= 100 pairs), ratio
                        sim / NWM (< 1: CFE recedes slower than NWM). Own definition; F3.21's script is not in the repo.
  calib_objective.md    median calibration objective (best_params kge column, final phase) per arm
  decision.json         the decision rule's inputs and outcome
  hydrographs_recession.png   two basins, held-out longest base-flow period: NWM target, M4, PP (basin sums)
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts"))
from scorecard import basin_paired  # noqa: E402

GW = ["Cgw", "expon", "max_gw_storage", "Klf"]
GAGES = "01052500,01510000,08378500,02014000,02092500,02312200,03180500,03340800,04197100,05592050,07145700".split(",")
CLASS = {"01052500": "mixed snow/rain", "01510000": "mixed snow/rain", "08378500": "mixed snow/rain"}


def qa_ok(scored: Path, gage: str) -> dict:
    i = json.loads((scored / "M4r" / gage / "info.json").read_text())
    giant = set(i.get("giant", []))
    return {c: (not f) and c not in giant for c, f in i["qa_flag"].items()}


def gw_table(a) -> pd.DataFrame:
    work, t2 = Path(a.work), Path(a.t2)
    rows = []
    for g in GAGES:
        src = {"M4": t2 / f"t2m4-{g}" / "best_params.csv"}
        for arm in ("M4r", "PP", "PPc"):
            src[arm if arm == "M4r" else f"{arm} final"] = work / "arms" / arm / g / "best_params.csv"
        for arm in ("PP", "PPc"):
            # phase 1 of the seed that the final pick kept for each catchment
            seed = pd.read_csv(work / "arms" / arm / g / "best_seed.csv").set_index("cat_id")["seed"]
            p1 = pd.concat([pd.read_csv(work / g / "runs" / f"{arm}_seed{s}" / "p1" / "best_params.csv").assign(seed=s)
                            for s in sorted(seed.unique())])
            p1 = p1.set_index(["cat_id", "seed"]).loc[list(zip(seed.index, seed.values))].reset_index("seed")
            rows.append(p1.assign(arm=f"{arm} phase 1", gage=g).reset_index())
        for arm, f in src.items():
            rows.append(pd.read_csv(f).assign(arm=arm, gage=g))
    df = pd.concat(rows, ignore_index=True)
    df = df[["arm", "gage", "cat_id"] + [f"CFE.{p}" for p in GW]].rename(columns={f"CFE.{p}": p for p in GW})
    df["k0"] = df.Cgw * df.expon / df.max_gw_storage
    return df


def recession(a, ok: dict) -> pd.DataFrame:
    sys.path.insert(0, str(ROOT / "scripts"))
    from baseflow_flags import read_mask
    scored, masks = Path(a.scored), Path(a.masks)
    rows = []
    for g in GAGES:
        mh, M, _ = read_mask(masks / g)
        for arm in ("M4", "M4r", "M4rb", "PP", "PPc"):
            d = scored / arm / g / "series_valid"
            h = json.loads((d / "series.json").read_text())
            v = np.fromfile(d / "series.f32", "<f4").astype(float).reshape(len(h["catchments"]), 2, h["n_steps"])
            k0, k1 = h["k0"], h["k1"]
            for j, c in enumerate(h["catchments"]):
                if not ok[g].get(c, False):
                    continue
                o, s, m = v[j, 0], v[j, 1], M[j, k0:k1 + 1]
                t = np.arange(len(o) - 24)
                sel = (m[t] == 1) & (m[t + 24] == 1) & (o[t + 24] < o[t]) & (o[t + 24] > 0) & (s[t] > 0) & (s[t + 24] > 0)
                if sel.sum() < 100:
                    continue
                ro = np.median(-np.log(o[t + 24][sel] / o[t][sel]) / 24)
                rs = np.median(-np.log(s[t + 24][sel] / s[t][sel]) / 24)
                rows.append({"arm": arm, "gage": g, "cat_id": c, "pairs": int(sel.sum()), "rate_nwm": ro, "rate_sim": rs,
                             "ratio": rs / ro if ro > 0 else np.nan})
    return pd.DataFrame(rows)


def paired(df: pd.DataFrame, col: str, arm: str, ref: str, log=False):
    x = df[df.arm == arm].set_index(["gage", "cat_id"])[col]
    r = df[df.arm == ref].set_index(["gage", "cat_id"])[col]
    idx = x.index.intersection(r.index)
    d = (np.log10(x.loc[idx]) - np.log10(r.loc[idx])) if log else (x.loc[idx] - r.loc[idx])
    d = d.replace([np.inf, -np.inf], np.nan).dropna()
    m, lo, hi, up, nb = basin_paired(d, pd.Series(d.index.get_level_values("gage")))
    return m, lo, hi, float((d < 0).mean())


def figure(a, out: Path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.dates
    import matplotlib.pyplot as plt
    import matplotlib.ticker
    scored, masks = Path(a.scored), Path(a.masks)
    gages = a.fig_gages.split(",")
    fig, axes = plt.subplots(1, len(gages), figsize=(6.2 * len(gages), 3.9), constrained_layout=True)
    colors = {"NWM target": "#3a3a3a", "M4": "#257de0", "PP": "#f47230"}
    for ax, g in zip(np.atleast_1d(axes), gages):
        mh = json.loads((masks / g / "baseflow_mask.json").read_text())
        lg = mh["basin"]["longest"]["valid"]
        ser = {}
        for arm in ("M4", "PP"):
            d = scored / arm / g / "series_valid"
            h = json.loads((d / "series.json").read_text())
            v = np.fromfile(d / "series.f32", "<f4").astype(float).reshape(len(h["catchments"]), 2, h["n_steps"])
            ser["NWM target"] = v[:, 0].sum(0)
            ser[arm] = v[:, 1].sum(0)
            k0 = h["k0"]
        i0, i1 = lg["start"] - k0, lg["end"] - k0
        pad = 24 * 7
        a0, a1 = max(0, i0 - pad), min(len(ser["M4"]) - 1, i1 + 48)
        tt = pd.date_range(mh["bundle_start_time"], periods=mh["n_steps"], freq="h")[k0 + a0:k0 + a1 + 1]
        ax.axvspan(tt[i0 - a0], tt[i1 - a0], color="#e8e8e8", lw=0, zorder=0)
        for name in ("NWM target", "M4", "PP"):
            y = ser[name][a0:a1 + 1]
            ax.plot(tt, y, color=colors[name], lw=2 if name != "NWM target" else 2.2, label=name,
                    ls="-" if name != "NWM target" else (0, (1, 0)), zorder=3 if name == "NWM target" else 2)
            ax.annotate(name, (tt[-1], y[-1]), xytext=(4, 0), textcoords="offset points", va="center", fontsize=8.5, color="#3a3a3a")
        o, m4, pp = (ser[k][i0:i1 + 1] for k in ("NWM target", "M4", "PP"))
        nm = lambda s: np.abs(s - o).mean() / o.mean()  # noqa: E731
        ax.set_yscale("log")
        ax.set_title(f"{g}: held-out longest base-flow period ({lg['hours']} h, shaded)\n"
                     f"basin-sum nMAE over the period: M4 {nm(m4):.2f}, PP {nm(pp):.2f}", fontsize=9.5, loc="left")
        ax.set_ylabel("basin-sum flow [m³/s] (log)", fontsize=9)
        ax.grid(axis="y", color="#dddddd", lw=0.6)
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
        ax.tick_params(labelsize=8)
        ax.xaxis.set_major_locator(matplotlib.dates.AutoDateLocator(minticks=4, maxticks=6))
        ax.xaxis.set_major_formatter(matplotlib.dates.DateFormatter("%b %d\n%Y"))
        ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:g}"))
        ax.yaxis.set_minor_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:g}" if str(f"{v:g}")[0] in "25" else ""))
        ax.set_xlim(tt[0], tt[-1] + (tt[-1] - tt[0]) * 0.12)
    h, l = np.atleast_1d(axes)[0].get_legend_handles_labels()
    fig.legend(h, l, loc="outside lower center", ncol=3, fontsize=9, frameon=False)
    fig.savefig(out / "hydrographs_recession.png", dpi=150)


def main():
    ap = argparse.ArgumentParser()
    for k in ("work", "scored", "masks", "baseflow", "t2", "out"):
        ap.add_argument(f"--{k}", required=True)
    ap.add_argument("--fig-gages", default="03180500,02092500")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    ok = {g: qa_ok(Path(a.scored), g) for g in GAGES}

    # GW parameters
    gw = gw_table(a)
    gw = gw[[ok[g].get(c, False) for g, c in zip(gw.gage, gw.cat_id)]]
    gw.to_csv(out / "gw_params.csv", index=False, float_format="%.6g")
    arms = ["M4", "M4r", "PP phase 1", "PP final", "PPc phase 1", "PPc final"]
    lines = ["| arm | catchments | Cgw [m/h] | expon | max_gw_storage [m] | Klf | k0 [1/h] | k0 vs M4r: log10 ratio, basin median [90% CI] | slower than M4r (k0 lower) |",
             "|---|---|---|---|---|---|---|---|---|"]
    gwj = {}
    for arm in arms:
        s = gw[gw.arm == arm]
        if arm != "M4r":
            m, lo, hi, slower = paired(gw, "k0", arm, "M4r", log=True)
            pc = f"{m:+.2f} [{lo:+.2f}, {hi:+.2f}] | {slower:.0%}"
        else:
            m = lo = hi = slower = None
            pc = "– | –"
        gwj[arm] = {"n": len(s), **{p: float(s[p].median()) for p in GW + ["k0"]}, "k0_log10_vs_M4r": [m, lo, hi], "share_slower": slower}
        lines.append(f"| {arm} | {len(s)} | {s.Cgw.median():.2e} | {s.expon.median():.2f} | {s.max_gw_storage.median():.3f} | "
                     f"{s.Klf.median():.2f} | {s.k0.median():.2e} | {pc} |")
    (out / "gw_params.md").write_text("\n".join(lines) + "\n")

    # recession rate
    rc = recession(a, ok)
    rc.to_csv(out / "recession.csv", index=False, float_format="%.6g")
    lines = ["| arm | catchments | median rate NWM [1/h] | median rate CFE [1/h] | CFE / NWM (median) | log10 ratio vs M4r, basin median [90% CI] |",
             "|---|---|---|---|---|---|"]
    rcj = {}
    for arm in ("M4", "M4r", "M4rb", "PP", "PPc"):
        s = rc[rc.arm == arm]
        if arm != "M4r":
            m, lo, hi, _ = paired(rc, "ratio", arm, "M4r", log=True)
            pc = f"{m:+.3f} [{lo:+.3f}, {hi:+.3f}]"
        else:
            m = lo = hi = None
            pc = "–"
        rcj[arm] = {"n": len(s), "rate_nwm": float(s.rate_nwm.median()), "rate_sim": float(s.rate_sim.median()),
                    "ratio": float(s.ratio.median()), "log10_vs_M4r": [m, lo, hi]}
        lines.append(f"| {arm} | {len(s)} | {s.rate_nwm.median():.2e} | {s.rate_sim.median():.2e} | {s.ratio.median():.2f} | {pc} |")
    (out / "recession.md").write_text("\n".join(lines) + "\n")

    # calibration objective (final phase best, the value seed picking used)
    lines = ["| arm | catchments | median calibration objective |", "|---|---|---|"]
    cj = {}
    for arm, pat in (("M4", Path(a.t2) / "t2m4-{g}" / "best_params.csv"), ("M4r", Path(a.work) / "arms/M4r/{g}/best_params.csv"),
                     ("M4rb", Path(a.work) / "arms/M4rb/{g}/best_params.csv"), ("PP", Path(a.work) / "arms/PP/{g}/best_params.csv"),
                     ("PPc", Path(a.work) / "arms/PPc/{g}/best_params.csv")):
        v = pd.concat([pd.read_csv(str(pat).format(g=g)).assign(gage=g) for g in GAGES])
        v = v[[ok[g].get(c, False) for g, c in zip(v.gage, v.cat_id)]]
        cj[arm] = float(v.kge.median())
        lines.append(f"| {arm} | {len(v)} | {v.kge.median():.4f} |")
    (out / "calib_objective.md").write_text("\n".join(lines) + "\n")

    # decision rule (X3.17): held-out nMAE better than M4r beyond the seed noise AND base-flow-hour nMAE not worse
    bf = json.loads((Path(a.baseflow) / "baseflow.json").read_text())["windows"]["valid"]["paired"]
    noise = bf["M4rb"]["nmae_all"]
    dec = {}
    for arm in ("PP", "PPc"):
        p = bf[arm]
        gain = p["nmae_all"]
        beyond = gain["ci90"][1] < 0 and gain["basin_diff"] < noise["ci90"][0]
        bf_ok = p["nmae_bf_win"]["ci90"][0] <= 0 or p["nmae_bf_win"]["basin_diff"] <= 0
        dec[arm] = {"nmae_all": gain, "nmae_bf_win": p["nmae_bf_win"], "nmae_ev_win": p["nmae_ev_win"], "kge_ev": p["kge_ev"],
                    "nmae_long_sub": p["nmae_long_sub"], "improves_beyond_seed_noise": bool(beyond),
                    "baseflow_not_worse": bool(bf_ok), "adopt": bool(beyond and bf_ok)}
    rule = ("adopt if (a) the held-out nMAE paired difference arm - M4r has its 90% CI below 0 and its basin median below the "
            "lower CI bound of the seed-noise difference M4rb - M4r, and (b) base-flow-hour nMAE·win does not get worse "
            "(basin median <= 0)")
    (out / "decision.json").write_text(json.dumps({"rule": rule, "seed_noise_M4rb_minus_M4r": noise, "arms": dec,
                                                   "gw": gwj, "recession": rcj, "calib_objective": cj}, indent=1, default=float))
    figure(a, out)
    print(json.dumps({k: {"adopt": v["adopt"], "nmae": v["nmae_all"]["basin_diff"], "ci": v["nmae_all"]["ci90"]} for k, v in dec.items()}))


if __name__ == "__main__":
    main()
