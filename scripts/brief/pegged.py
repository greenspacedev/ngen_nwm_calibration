"""Calibrated parameters pegged at a bound: grouped together or random? (advisor, 2026-12-01, on Figure 4)

"Pegged" = within --tol of a bound, in the figure's unit scale (0 = lower bound, 1 = upper; log for satdk
and Cgw). QA-passing catchments only, as in Figure 4. Four questions, each against a null that keeps the
overall pegging rate:

  1. Across basins: is pegging concentrated in a few basins, beyond what the class explains?
     Statistic: chi-square of basin x pegged, with expected counts from the basin's class rate (so a
     class that pegs more doesn't count as "together"). Null: pegged labels shuffled among the
     catchments of the same class (--perm times).
  2. Within a basin: are pegged catchments next to each other on the river network?
     Statistic: pegged-pegged links among network neighbours (catchment -> downstream catchment).
     Null: labels shuffled within each basin.
  3. Across parameters: do the same catchments peg several parameters?
     Statistic: catchments with >= 3 pegged parameters. Null: each parameter's labels shuffled within
     basin independently.
  4. What goes with pegging: held-out KGE, catchment area, NWM runoff ratio, the start value (DDS
     starts every seed at the hydrofabric value), and seed spread (test 1: do the 3 seeds agree?).

usage: pegged.py <results_variant> --sweep-csv sweep_basins.csv --start start_points.csv
                 --spread test1_seed_spread_per_catchment.csv --hf conus_nextgen.gpkg --out <folder>
"""

import argparse
import sqlite3
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

sys.path.insert(0, str(Path(__file__).parent))
from collect import CLASS_SHORT, basins, run_dirs  # noqa: E402
from fig_params_by_class import ORDER, ranges, unit  # noqa: E402


def load(root: Path, sweep_csv, R):
    b = basins(root, sweep_csv).set_index("gage")
    b = b[~b.excluded]
    rows = []
    for d, st in run_dirs(root):
        g = st["gage"]
        if g not in b.index:
            continue
        p = pd.read_csv(d / "best_params.csv")
        tc = pd.read_csv(root / "_targets" / g / "target_check.csv").set_index("divide_id")
        p = p[~p.cat_id.map(tc["flag"]).fillna(True).astype(bool)].copy()
        e = pd.read_csv(d / "eval_per_catchment.csv")
        e = e[(e.window == "valid") & (e.variant != "baseline")].set_index("cat_id")["kge"]
        out = pd.DataFrame({"gage": g, "group": b.at[g, "group"], "cat_id": p.cat_id})
        for n in ORDER:
            out[n] = unit(p["CFE." + n], *R[n])
        out["kge_valid"] = out.cat_id.map(e)
        out["area_km2"] = out.cat_id.map(tc["area_km2"])
        out["runoff_over_precip"] = out.cat_id.map(tc["runoff_over_precip"])
        rows.append(out)
    return b, pd.concat(rows, ignore_index=True)


def neighbours(cats: pd.DataFrame, hf: Path) -> pd.DataFrame:
    """Pairs (cat, downstream cat) with both in our set, from the hydrofabric network table."""
    con = sqlite3.connect(hf)
    ids = ["wb-" + c.split("-", 1)[1] for c in cats.cat_id.unique()]
    net = []
    for i in range(0, len(ids), 900):
        chunk = ids[i:i + 900]
        net += con.execute(f"select id, toid from network where id in ({','.join('?' * len(chunk))})",
                           chunk).fetchall()
    nex = sorted({t for _, t in net if t and t.startswith("nex-")})
    nex_to = []
    for i in range(0, len(nex), 900):
        chunk = nex[i:i + 900]
        nex_to += con.execute(f"select id, toid from network where id in ({','.join('?' * len(chunk))})",
                              chunk).fetchall()
    con.close()
    down = dict(nex_to)
    pairs = []
    for wb, t in net:
        d = down.get(t)
        if d and d.startswith("wb-"):
            pairs.append(("cat-" + wb[3:], "cat-" + d[3:]))
    pr = pd.DataFrame(pairs, columns=["a", "b"]).drop_duplicates()
    g = cats.drop_duplicates("cat_id").set_index("cat_id")["gage"]
    pr = pr[pr.a.isin(g.index) & pr.b.isin(g.index)]
    return pr[pr.a.map(g).to_numpy() == pr.b.map(g).to_numpy()].reset_index(drop=True)


def chi_class(peg, basin, cls):
    """Sum over basins of (obs - exp)^2 / exp, exp from the class's pegging rate (both cells)."""
    df = pd.DataFrame({"p": peg, "b": basin, "c": cls})
    rate = df.groupby("c").p.transform("mean")
    g = df.assign(e=rate).groupby("b").agg(o=("p", "sum"), e=("e", "sum"), n=("p", "size"))
    s = 0.0
    for col_o, col_e in ((g.o, g.e), (g.n - g.o, g.n - g.e)):
        ok = col_e > 0
        s += float((((col_o - col_e) ** 2)[ok] / col_e[ok]).sum())
    return s


def shuffle_within(x: np.ndarray, groups: np.ndarray, rng) -> np.ndarray:
    y = x.copy()
    for gi in np.unique(groups):
        i = np.flatnonzero(groups == gi)
        y[i] = x[rng.permutation(i)]
    return y


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("root")
    ap.add_argument("--sweep-csv", required=True)
    ap.add_argument("--start", required=True)
    ap.add_argument("--spread", required=True)
    ap.add_argument("--hf", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--tol", type=float, default=0.01)
    ap.add_argument("--perm", type=int, default=2000)
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(0)
    R = ranges()
    b, v = load(Path(a.root), a.sweep_csv, R)

    st = pd.read_csv(a.start, dtype={"gage": str})
    st = st[st.iteration == 0].drop_duplicates("cat_id").set_index("cat_id")
    sp = pd.read_csv(a.spread, dtype={"gage": str}).set_index("cat_id")
    pr = neighbours(v, Path(a.hf))
    idx = pd.Series(np.arange(len(v)), index=v.cat_id)
    ia, ib = idx[pr.a].to_numpy(), idx[pr.b].to_numpy()
    basin = v.gage.to_numpy()
    cls = v.group.to_numpy()

    res, flags = [], {}
    for n in ORDER:
        for side, peg in (("low", v[n] <= a.tol), ("high", v[n] >= 1 - a.tol)):
            p = peg.to_numpy()
            k = int(p.sum())
            flags[(n, side)] = p
            row = {"param": n, "side": side, "pegged": k, "pct": 100 * k / len(p)}
            if k < 10:
                res.append(row)
                continue
            # 1. across basins, class-adjusted
            obs = chi_class(p, basin, cls)
            null = np.array([chi_class(shuffle_within(p, cls, rng), basin, cls) for _ in range(a.perm)])
            row["basin_chi_ratio"] = obs / np.median(null)
            row["basin_p"] = (1 + (null >= obs).sum()) / (1 + a.perm)
            fr = pd.Series(p).groupby(basin).sum().sort_values(ascending=False)
            row["basins_with_any"] = int((fr > 0).sum())
            row["basins_for_half"] = int((fr.cumsum() < k / 2).sum() + 1)
            row["top_basins"] = ", ".join(f"{g}:{int(c)}" for g, c in fr.head(3).items())
            # 2. network neighbours within basin
            obs2 = int((p[ia] & p[ib]).sum())
            null2 = np.array([(lambda q: (q[ia] & q[ib]).sum())(shuffle_within(p, basin, rng))
                              for _ in range(a.perm)])
            row["nbr_pairs"] = obs2
            row["nbr_pairs_null"] = float(null2.mean())
            row["nbr_p"] = (1 + (null2 >= obs2).sum()) / (1 + a.perm)
            # 4. what goes with it
            s0 = unit(st["CFE." + n].reindex(v.cat_id), *R[n])
            row["start_at_same_bound"] = float(np.nanmean(
                (s0[p] <= a.tol) if side == "low" else (s0[p] >= 1 - a.tol)))
            moved = sp["moved_" + n].reindex(v.cat_id).to_numpy()
            spread = sp[n].reindex(v.cat_id).to_numpy()
            row["seed_spread_pegged"] = float(np.nanmedian(spread[p]))
            row["seed_spread_other"] = float(np.nanmedian(spread[~p]))
            row["never_moved_pct"] = float(100 * np.nanmean(moved[p] == False))  # noqa: E712
            for col in ("kge_valid", "area_km2", "runoff_over_precip"):
                x = v[col].to_numpy()
                row[col + "_pegged"] = float(np.nanmedian(x[p]))
                row[col + "_other"] = float(np.nanmedian(x[~p]))
            res.append(row)
    res = pd.DataFrame(res)
    res.to_csv(out / "pegged_summary.csv", index=False)

    # 3. co-pegging across parameters
    F = np.column_stack(list(flags.values()))
    cnt = F.sum(1)
    obs3 = int((cnt >= 3).sum())
    null3 = []
    for _ in range(a.perm // 4):
        G = np.column_stack([shuffle_within(F[:, j], basin, rng) for j in range(F.shape[1])])
        null3.append(int((G.sum(1) >= 3).sum()))
    null3 = np.array(null3)
    v["n_pegged"] = cnt
    co = pd.DataFrame(F, columns=[f"{n}_{s}" for n, s in flags]).corr()
    pairs = co.where(np.triu(np.ones(co.shape, bool), 1)).stack().sort_values(ascending=False)
    with open(out / "copeg.txt", "w") as f:
        f.write(f"catchments: {len(v)}; with >=1 pegged: {(cnt >= 1).sum()}; >=3: {obs3} "
                f"(shuffled within basin: {null3.mean():.0f}, p={(1 + (null3 >= obs3).sum()) / (1 + len(null3)):.4f})\n")
        f.write(f"KGE held-out median by number pegged:\n{v.groupby(np.minimum(cnt, 4)).kge_valid.agg(['size', 'median']).round(3).to_string()}\n")
        f.write(f"strongest co-pegged pairs (phi):\n{pairs.head(12).round(2).to_string()}\n")
    v.to_csv(out / "pegged_catchments.csv", index=False)

    # basin x parameter-bound heatmap: share of each basin's catchments pegged
    cols = [(n, s) for n, s in flags if flags[(n, s)].sum() >= 10]
    order = b.index.tolist()  # collect.basins sorts by class, then name
    M = np.array([[flags[c][basin == g].mean() for c in cols] for g in order])
    fig, ax = plt.subplots(figsize=(0.32 * len(cols) + 3, 0.2 * len(order) + 1.5), dpi=200)
    im = ax.imshow(M, cmap="Blues", vmin=0, vmax=max(0.5, float(np.nanmax(M))), aspect="auto")
    ax.set_xticks(range(len(cols)), [f"{n} {'hi' if s == 'high' else 'lo'}" for n, s in cols], rotation=60,
                  ha="right", fontsize=6)
    lab = [f"{b.at[g, 'basin']} ({CLASS_SHORT.get(b.at[g, 'group'], b.at[g, 'group'])})" for g in order]
    ax.set_yticks(range(len(order)), lab, fontsize=5.5)
    grp = b.loc[order, "group"].to_numpy()
    for i in range(1, len(order)):
        if grp[i] != grp[i - 1]:
            ax.axhline(i - 0.5, color="#222222", lw=0.6)
    fig.colorbar(im, ax=ax, shrink=0.5, label="share of the basin's catchments pegged")
    ax.set_title(f"Pegged within {a.tol:.0%} of a bound, by basin (rows grouped by class)", fontsize=8)
    fig.tight_layout()
    fig.savefig(out / "pegged_by_basin.png", bbox_inches="tight")
    print(res.round(3).to_string())
    print((out / "copeg.txt").read_text())


if __name__ == "__main__":
    main()
