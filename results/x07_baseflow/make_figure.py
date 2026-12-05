#!/usr/bin/env python3
"""X0.7 figure: basin-sum hydrograph, held-out WY2021, NWM target vs t2m2 (M2) vs t2m4 (M4), base-flow-dominant
hours (basin mask) shaded. usage: make_figure.py SCORE_DIR MASK_DIR OUT.png gage[,gage...]"""
import json
import sys
from datetime import datetime, timedelta
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

score, masks, out, gages = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[4].split(",")
INK, INK2, GRID, SHADE = "#191919", "#666666", "#e6e6e6", "#dcdcdc"
M2C, M4C = "#257de0", "#f47230"  # categorical slots 1-2 (dataviz default palette)


def basin(arm, g):
    d = score / arm / g / "series_valid"
    h = json.loads((d / "series.json").read_text())
    v = np.fromfile(d / "series.f32", "<f4").reshape(len(h["catchments"]), 2, h["n_steps"]).astype(float)
    return h, v[:, 0].sum(0), v[:, 1].sum(0)


fig, axes = plt.subplots(len(gages), 1, figsize=(11, 3.1 * len(gages)), sharex=False)
for ax, g in zip(np.atleast_1d(axes), gages):
    h, obs, s2 = basin("t2m2", g)
    _, _, s4 = basin("t2m4", g)
    mh = json.loads((masks / g / "baseflow_mask.json").read_text())
    bm = np.fromfile(masks / g / "basin_mask.u8", np.uint8)[h["k0"]:h["k1"] + 1]
    t0 = datetime.fromisoformat(h["bundle_start_time"]) + timedelta(hours=h["k0"])
    t = np.array([t0 + timedelta(hours=i) for i in range(h["n_steps"])])
    sel = t >= datetime(2020, 10, 1)  # WY2021
    t, obs, s2, s4, bm = t[sel], obs[sel], s2[sel], s4[sel], bm[sel]
    lo = max(np.nanmin(obs[obs > 0]) * 0.5, 1e-4)
    hi = np.nanmax([obs.max(), s2.max(), s4.max()]) * 1.5
    ax.fill_between(t, lo, hi, where=bm == 1, color=SHADE, lw=0, step="mid", label="base-flow dominant (mask)")
    ax.plot(t, obs, color=INK, lw=1.6, label="NWM target")
    ax.plot(t, s2, color=M2C, lw=1.2, label="M2 (t2m2)")
    ax.plot(t, s4, color=M4C, lw=1.2, ls=(0, (4, 1.5)), label="M4 (t2m4)")
    lg = mh["basin"]["longest"]["valid"]
    ax.set_yscale("log")
    ax.set_ylim(lo, hi)
    cls = json.loads((score / "t2m4" / g / "info.json").read_text())["class"]
    ax.set_title(f"{g} ({cls}): basin sum of {len(h['catchments'])} catchments; longest held-out base-flow "
                 f"period {lg['hours']} h from {lg['start_time'][:10]}", loc="left", fontsize=10, color=INK)
    ax.set_ylabel("flow [m³/s], log", color=INK2)
    ax.grid(True, color=GRID, lw=0.6)
    ax.set_axisbelow(True)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    for sp in ("left", "bottom"):
        ax.spines[sp].set_color(INK2)
    ax.tick_params(colors=INK2, labelsize=8)
np.atleast_1d(axes)[0].legend(loc="upper right", ncol=4, fontsize=8, frameon=False)
fig.suptitle("Held-out WY2021, hourly, NWM target vs calibrated CFE (kernel on the t2m4 bundle)", x=0.01, ha="left",
             fontsize=11, color=INK)
fig.tight_layout()
fig.savefig(out, dpi=130)
print(out)
