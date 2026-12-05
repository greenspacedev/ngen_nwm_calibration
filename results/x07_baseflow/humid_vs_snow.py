"""Humid (rain + mixed snow/rain) vs snow: recession-period error. Basin = unit: per basin the median over
QA-passing catchments, then the difference of class medians with a basin bootstrap (resampling basins
within each class) 90% CI."""
import sys, json, numpy as np, pandas as pd
from pathlib import Path
B = Path(sys.argv[1])
pc = B / "per_catchment_baseflow.csv"
df = pd.read_csv(pc if pc.exists() else B / "per_catchment_baseflow.csv.gz", dtype={"gage": str}, low_memory=False)
bl = pd.read_csv(B / "basin_longest.csv", dtype={"gage": str})
df = df[(df.cat_id != "_basin") & df.qa_ok.astype(bool) & (df.window == "valid")]
grp = df.groupby("gage").group.first()
hum = {"rain", "mixed snow/rain"}
rng = np.random.default_rng(0)
out = {}
def cmp(per, label):
    h = per[per.index.map(lambda g: grp.get(g) in hum)].dropna().to_numpy()
    s = per[per.index.map(lambda g: grp.get(g) == "snow")].dropna().to_numpy()
    d = np.median(h) - np.median(s)
    bs = [np.median(rng.choice(h, len(h))) - np.median(rng.choice(s, len(s))) for _ in range(4000)]
    lo, hi = np.quantile(bs, [0.05, 0.95])
    out[label] = dict(humid=float(np.median(h)), snow=float(np.median(s)), diff=float(d), ci90=[float(lo), float(hi)], n_humid=len(h), n_snow=len(s))
    print(f"{label:55s} humid {np.median(h):.3f} (n={len(h)})  snow {np.median(s):.3f} (n={len(s)})  diff {d:+.3f} [{lo:+.3f}, {hi:+.3f}]")
for arm in ["t2m2", "t2m4"]:
    a = df[df.arm == arm]
    cmp(a.groupby("gage").nmae_long_sub.median(), f"{arm} longest-period nMAE (catchment median per basin)")
    b = bl[(bl.arm == arm) & (bl.window == "valid")].set_index("gage").nmae_long_sub
    cmp(b, f"{arm} longest-period nMAE, basin-sum target")
    cmp(a.groupby("gage").nmae_bf_sub.median(), f"{arm} nMAE.sub on all base-flow hours")
    cmp(a.groupby("gage").nmae_bf_win.median(), f"{arm} nMAE.win on all base-flow hours")
    cmp(a.groupby("gage").bias_long_sub.median(), f"{arm} volume bias, longest period")
L = bl[(bl.arm == "t2m4") & (bl.window == "valid")].set_index("gage").long_hours
print("longest held-out period hours by class (median):", L.groupby(grp).median().to_dict())
print("longest period start months (snow):", bl[(bl.arm=="t2m4")&(bl.window=="valid")&bl.gage.map(lambda g: grp.get(g)=="snow")].gage.tolist())
b = bl[bl.window == "valid"].pivot(index="gage", columns="arm", values="nmae_long_sub")
print("basins where t2m4 < t2m2 on basin-sum longest nMAE:", int((b.t2m4 < b.t2m2).sum()), "/", len(b))
json.dump(out, open(B / "humid_vs_snow.json", "w"), indent=1)
