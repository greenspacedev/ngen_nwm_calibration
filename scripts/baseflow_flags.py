#!/usr/bin/env python3
"""Hourly base-flow-dominant mask per catchment (X0.7; consumed by X3.17), from the NWM target in a run's bundle.

An hour is "base-flow dominant" when the Eckhardt (2005) filtered base flow is at least --threshold of the
total flow. The mask is a file aligned to the bundle's time steps (step k = the hour starting
bundle start_time + k h), so the kernel can read it by step index. Gus's group's 0/1 flags can replace the
filter's output later in the same format (`import`).

Filter (Eckhardt 2005, two-parameter recursive digital filter), per step t:
    b_t = ((1 - BFImax) a b_{t-1} + (1 - a) BFImax Q_t) / (1 - a BFImax),   b_t <= Q_t
a is the recession constant per time step (hourly here), BFImax the long-term maximum base-flow index.
Two properties matter for reading the mask: during a recession at exactly rate a, b = Q (ratio 1); under
constant flow, b/Q tends to BFImax. So with BFImax < threshold, an hour counts as base flow when the flow is
receding at about rate a or faster after the quick flow has drained, not merely when it is low and steady.

Recession constant: estimated per catchment from the target itself. Recession segments are runs of
non-increasing flow (ties allowed: the NWM target is stored in 1e-5 m3/s steps); the first --skip hours of
each segment are dropped (quick flow), and segments shorter than --min-len hours or falling less than 1% are
ignored. Inside the kept segments every 24-hour step that falls gives an hourly rate (Q_{t+24} / Q_t)^(1/24)
(the 24 h lag averages over the storage steps). a is the --a-quantile quantile of these rates (default 0.9,
the slow end: the base-flow recession is the slowest one, as in lower-envelope recession analysis). Catchments with fewer than 3 segments fall back to a = 0.98^(1/24) (the common daily value 0.98
as an hourly constant).

File format (per basin folder <out>/<gage>/):
  baseflow_mask.u8    uint8, [catchment][step], catchments in bundle order, n_steps = the bundle's.
                      1 = base-flow dominant, 0 = event / not base flow, 255 = no target value.
  basin_mask.u8       uint8, [step]: the same for the basin-sum target (sum over the bundle's catchments).
  baseflow_mask.json  header: format "baseflow-mask-1", source, catchments, n_steps, bundle_start_time,
                      windows (step ranges), per-catchment a / BFI / share flagged, and the basin's longest
                      contiguous base-flow-dominant period per window.
Read it with np.fromfile(d / "baseflow_mask.u8", np.uint8).reshape(len(h["catchments"]), h["n_steps"]).

usage:
  baseflow_flags.py make --runs '/path/runs/x04_t2/t2m4-{gage}' --gages B-dev,B-confirm --out DIR
                         [--bfimax 0.8] [--threshold 0.9] [--a-quantile 0.9]
  baseflow_flags.py import --csv flags.csv --run DIR --out DIR   (long CSV: time,cat_id,flag)
  baseflow_flags.py selftest
"""

import argparse
import json
import sys
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from scorecard import gage_list, windows  # noqa: E402

FORMAT = "baseflow-mask-1"
NODATA = 255
A_FALLBACK = 0.98 ** (1 / 24)


# ---------------------------------------------------------------- filter
def recession_constant(q: np.ndarray, skip: int = 24, min_len: int = 72, quantile: float = 0.9, lag: int = 24):
    """(a, number of segments) for one hourly series; see the module docstring."""
    q = np.asarray(q, float)
    ok = np.isfinite(q)
    dec = np.zeros(len(q), bool)
    dec[1:] = (q[1:] <= q[:-1]) & ok[1:] & ok[:-1]
    # runs of consecutive non-increasing steps: segment from index s-1 (its start value) to e-1
    edges = np.flatnonzero(np.diff(np.r_[0, dec.astype(np.int8), 0]))
    rates, nseg = [], 0
    for s, e in zip(edges[::2], edges[1::2]):
        i0, i1 = s - 1 + skip, e - 1  # first and last value kept
        if i1 - i0 < min_len or not (q[i0] > 0 and q[i1] > 0) or q[i1] > 0.99 * q[i0]:
            continue
        seg = q[i0:i1 + 1]
        q0, q1 = seg[:-lag], seg[lag:]
        dn = q1 < q0  # days that fall at all (1e-5 m3/s storage steps leave flat hours)
        if dn.any():
            nseg += 1
            rates.append((q1[dn] / q0[dn]) ** (1.0 / lag))
    if nseg < 3:
        return A_FALLBACK, nseg
    return float(np.quantile(np.concatenate(rates), quantile)), nseg


def eckhardt(Q: np.ndarray, a, bfimax) -> np.ndarray:
    """Base flow for Q of shape (n_series, n_steps) or (n_steps,); a and bfimax scalars or per series.
    NaN steps keep the previous base flow and give NaN."""
    Q = np.atleast_2d(np.asarray(Q, float))
    a = np.broadcast_to(np.asarray(a, float), Q.shape[:1])
    B = np.broadcast_to(np.asarray(bfimax, float), Q.shape[:1])
    c1 = (1 - B) * a / (1 - a * B)
    c2 = (1 - a) * B / (1 - a * B)
    out = np.full(Q.shape, np.nan)
    b = np.where(np.isfinite(Q[:, 0]), Q[:, 0], 0.0)  # start at the first flow value (WY start, in recession)
    out[:, 0] = Q[:, 0]
    for t in range(1, Q.shape[1]):
        q = Q[:, t]
        fin = np.isfinite(q)
        nb = np.minimum(c1 * b + c2 * q, q)
        b = np.where(fin, nb, b)
        out[:, t] = np.where(fin, b, np.nan)
    return out


def mask_from(Q: np.ndarray, base: np.ndarray, threshold: float) -> np.ndarray:
    Q = np.atleast_2d(Q)
    with np.errstate(invalid="ignore", divide="ignore"):
        r = np.where(Q > 0, base / Q, 1.0)  # zero flow: nothing but base flow
    m = (r >= threshold - 1e-12).astype(np.uint8)
    m[~np.isfinite(Q)] = NODATA
    return m


def longest_run(m: np.ndarray, k0: int, k1: int):
    """Longest contiguous run of m == 1 within steps k0..k1 (inclusive): (start, end, hours) or None."""
    x = (np.asarray(m[k0:k1 + 1]) == 1).astype(np.int8)
    edges = np.flatnonzero(np.diff(np.r_[0, x, 0]))
    if len(edges) == 0:
        return None
    s, e = edges[::2], edges[1::2]
    i = int(np.argmax(e - s))
    return int(k0 + s[i]), int(k0 + e[i] - 1), int(e[i] - s[i])


# ---------------------------------------------------------------- io
def step_time(start_time: str, k: int) -> str:
    return (datetime.fromisoformat(start_time) + timedelta(hours=int(k))).strftime("%Y-%m-%d %H:%M")


def step_of(start_time: str, t: str) -> int:
    d = datetime.fromisoformat(t) - datetime.fromisoformat(start_time)
    return int(d.total_seconds() // 3600)


def load_bundle_target(bundle: Path):
    meta = json.loads((bundle / "meta.json").read_text())
    n, c = meta["n_steps"], len(meta["catchments"])
    s = np.fromfile(bundle / "series.f64", "<f8").reshape(c, 3, n)
    return meta, s[:, 0].copy()


def write_mask(d: Path, header: dict, cat_mask: np.ndarray, basin_mask: np.ndarray | None):
    d.mkdir(parents=True, exist_ok=True)
    assert cat_mask.dtype == np.uint8 and cat_mask.shape == (len(header["catchments"]), header["n_steps"])
    cat_mask.tofile(d / "baseflow_mask.u8")
    if basin_mask is not None:
        basin_mask.astype(np.uint8).tofile(d / "basin_mask.u8")
    (d / "baseflow_mask.json").write_text(json.dumps(header, indent=1))


def read_mask(d: Path):
    """(header, [catchment][step] uint8 mask, basin mask or None)."""
    h = json.loads((Path(d) / "baseflow_mask.json").read_text())
    if h.get("format") != FORMAT:
        raise ValueError(f"{d}: not a {FORMAT}")
    m = np.fromfile(Path(d) / "baseflow_mask.u8", np.uint8).reshape(len(h["catchments"]), h["n_steps"])
    bp = Path(d) / "basin_mask.u8"
    return h, m, (np.fromfile(bp, np.uint8) if bp.exists() else None)


def window_steps(run: Path, start_time: str) -> dict:
    return {w: [step_of(start_time, s), step_of(start_time, e)] for w, (s, e) in windows(run).items()}


# ---------------------------------------------------------------- make
def make_one(run: Path, out: Path, bfimax: float, threshold: float, aq: float, skip: int, min_len: int) -> dict:
    meta, Q = load_bundle_target(run / "bundle")
    ids = [c["id"] for c in meta["catchments"]]
    st = meta["start_time"]
    fits = [recession_constant(q, skip, min_len, aq) for q in Q]
    a = np.array([f[0] for f in fits])
    base = eckhardt(Q, a, bfimax)
    m = mask_from(Q, base, threshold)
    qb = Q.sum(0)  # NaN if any catchment is missing at that step
    ab, nb = recession_constant(qb, skip, min_len, aq)
    bm = mask_from(qb, eckhardt(qb, ab, bfimax), threshold)[0]
    wins = window_steps(run, st)
    longest = {}
    for w, (k0, k1) in wins.items():
        r = longest_run(bm, k0, k1)
        longest[w] = None if r is None else {"start": r[0], "end": r[1], "hours": r[2],
                                             "start_time": step_time(st, r[0]), "end_time": step_time(st, r[1])}
    with np.errstate(invalid="ignore"):
        bfi = np.nansum(base, 1) / np.nansum(Q, 1)
    share = {w: (m[:, k0:k1 + 1] == 1).mean(1).round(4).tolist() for w, (k0, k1) in wins.items()}
    h = {"format": FORMAT, "source": "eckhardt", "values": {"1": "base-flow dominant", "0": "event / not base flow",
                                                             str(NODATA): "no target"},
         "method": {"filter": "Eckhardt 2005", "bfimax": bfimax, "threshold": threshold, "a_quantile": aq,
                    "skip_hours": skip, "min_segment_hours": min_len, "a_fallback": A_FALLBACK,
                    "target": "bundle NWM target (qSfcLatRunoff + qBucket per catchment)"},
         "bundle": str(run / "bundle"), "bundle_start_time": st, "n_steps": meta["n_steps"], "step_hours": 1,
         "catchments": ids, "windows": wins,
         "a": a.round(8).tolist(), "a_segments": [f[1] for f in fits], "bfi": np.round(bfi, 4).tolist(),
         "share_flagged": share,
         "basin": {"a": ab, "segments": nb, "longest": longest,
                   "share_flagged": {w: float((bm[k0:k1 + 1] == 1).mean()) for w, (k0, k1) in wins.items()}}}
    write_mask(out, h, m, bm)
    return h


def make(a):
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    for gage, _ in gage_list(a.gages):
        run = Path(a.runs.format(gage=gage))
        if not (run / "bundle" / "meta.json").exists():
            print(f"{gage}: no bundle in {run}; skipped", file=sys.stderr)
            continue
        h = make_one(run, out / gage, a.bfimax, a.threshold, a.a_quantile, a.skip, a.min_len)
        lv = h["basin"]["longest"].get("valid")
        rows.append(f"{gage}: {len(h['catchments'])} catchments, median a {np.median(h['a']):.6f} "
                    f"(fallback {sum(s < 3 for s in h['a_segments'])}), flagged held-out "
                    f"{np.median(h['share_flagged']['valid']):.0%}, basin longest held-out "
                    f"{lv['hours'] if lv else 0} h from {lv['start_time'] if lv else '-'}")
        print(rows[-1], file=sys.stderr)
    (out / "README.md").write_text(README.format(bfimax=a.bfimax, threshold=a.threshold, aq=a.a_quantile,
                                                 skip=a.skip, min_len=a.min_len))


README = """# Base-flow masks (X0.7, for X3.17)

Made by `scripts/baseflow_flags.py make` (Eckhardt 2005 filter on the bundle's NWM target, BFImax {bfimax},
threshold {threshold}, recession constant = {aq} quantile of recession-segment rates, first {skip} h of each
segment skipped, segments >= {min_len} h).

Per basin folder `<gage>/`:

- `baseflow_mask.u8`: uint8 `[catchment][step]`, catchments in the bundle's order (`catchments` in the header),
  `n_steps` = the bundle's; step k is the hour starting `bundle_start_time` + k h, the same indexing as the
  bundle's series (`cfe-calib` window steps k0..k1). 1 = base-flow dominant, 0 = not, 255 = no target value.
- `basin_mask.u8`: uint8 `[step]`, the same for the basin-sum target.
- `baseflow_mask.json`: header (`format` = "baseflow-mask-1", `source`, `catchments`, `n_steps`,
  `bundle_start_time`, `windows` as inclusive step ranges, per-catchment `a`, `bfi`, `share_flagged`, and
  `basin.longest`: the longest contiguous base-flow-dominant period per window on the basin-sum target).

Read: `np.fromfile(d / "baseflow_mask.u8", np.uint8).reshape(len(h["catchments"]), h["n_steps"])`.

Replacing the filter with external 0/1 flags (e.g. Gus's group): `baseflow_flags.py import --csv flags.csv
--run <run folder with bundle/> --out <dir>` writes the same three files with `source` = "import"; steps
without a flag get 255.
"""


# ---------------------------------------------------------------- import
def import_flags(a):
    """Long CSV time,cat_id,flag (0/1) -> the mask format aligned to the run's bundle."""
    import pandas as pd
    run = Path(a.run)
    meta = json.loads((run / "bundle" / "meta.json").read_text())
    ids = [c["id"] for c in meta["catchments"]]
    st, n = meta["start_time"], meta["n_steps"]
    df = pd.read_csv(a.csv)
    k = ((pd.to_datetime(df["time"]) - pd.Timestamp(st)) / pd.Timedelta(hours=1)).to_numpy()
    if not np.allclose(k, np.round(k)):
        raise SystemExit("flag times are not on the bundle's hourly steps")
    k = np.round(k).astype(int)
    pos = {c: i for i, c in enumerate(ids)}
    ci = df["cat_id"].map(pos)
    keep = ci.notna().to_numpy() & (k >= 0) & (k < n)
    m = np.full((len(ids), n), NODATA, np.uint8)
    m[ci[keep].astype(int).to_numpy(), k[keep]] = (df["flag"].to_numpy()[keep] > 0).astype(np.uint8)
    h = {"format": FORMAT, "source": "import", "csv": str(a.csv), "bundle": str(run / "bundle"),
         "bundle_start_time": st, "n_steps": n, "step_hours": 1, "catchments": ids,
         "windows": window_steps(run, st),
         "values": {"1": "base-flow dominant", "0": "event / not base flow", str(NODATA): "no flag"}}
    write_mask(Path(a.out), h, m, None)
    print(f"{int(keep.sum())} flags written; {int((~keep).sum())} rows outside the bundle", file=sys.stderr)


# ---------------------------------------------------------------- self-test
def synthetic(n=24 * 365, seed=0, k=0.9995, every=720):
    """Base flow from a linear reservoir (recession k per hour) recharged in proportion to the storm quick
    flow, plus storms (6 h rise, quick-flow recession 0.9/h) every `every` hours. Returns (Q, truth, late)
    where truth marks the hours when the quick flow is under 5% of the base flow (the recessions) and late
    the second half of each storm-to-storm gap."""
    rng = np.random.default_rng(seed)
    t = np.arange(n)
    quick = np.zeros(n)
    late = np.zeros(n, bool)
    for s in range(100, n - 50, every):
        late[s + every // 2:s + every] = True
        peak = rng.uniform(2, 8)
        dt = np.maximum(t - s, 0)
        quick += np.where(t >= s, peak * np.where(dt < 6, dt / 6.0, 0.9 ** np.maximum(dt - 6, 0)), 0)
    base = np.empty(n)
    b = 2.0
    for i in range(n):
        b = k * b + (1 - k) * 0.0 + 0.004 * quick[i]  # recharge = 0.4% of quick flow per hour
        base[i] = b
    q = base + quick
    return q, quick < 0.05 * base, late


def selftest(_=None):
    q, truth, late = synthetic()
    a, nseg = recession_constant(q)
    assert nseg >= 3, nseg
    assert abs(a - 0.9995) < 1e-4, a  # recovers the base-flow recession, not the storm one
    for bfimax, min_late in ((0.8, 0.9), (0.5, 0.0)):
        m = mask_from(q, eckhardt(q, a, bfimax), 0.9)[0]
        prec = truth[m == 1].mean()  # flagged hours that are recession hours
        late_found = (m[late] == 1).mean()  # second half of each dry spell found
        print(f"selftest BFImax {bfimax}: a {a:.5f} ({nseg} segments); flagged {(m == 1).mean():.0%} of hours, "
              f"{prec:.1%} of them recession hours; late-recession hours flagged {late_found:.0%}; storm hours "
              f"flagged {(m[~truth] == 1).mean():.1%}")
        assert prec > 0.99 and late_found >= min_late, (prec, late_found)
    # pure recession at rate a: ratio stays 1; constant flow: ratio -> BFImax
    r = 0.9995 ** np.arange(500)
    assert np.allclose(eckhardt(r, 0.9995, 0.8)[0], r)
    c = eckhardt(np.ones(20000), 0.9995, 0.8)[0]
    assert abs(c[-1] - 0.8) < 1e-3, c[-1]
    # longest run and NaN handling
    m = np.array([0, 1, 1, 0, 1, 1, 1, 0, 1], np.uint8)
    assert longest_run(m, 0, 8) == (4, 6, 3) and longest_run(m, 0, 2) == (1, 2, 2) and longest_run(m, 0, 0) is None
    qn = q.copy()
    qn[50] = np.nan
    assert mask_from(qn, eckhardt(qn, a, 0.8), 0.9)[0][50] == NODATA
    print("selftest ok")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("make")
    s.add_argument("--runs", required=True, help="run folder pattern with {gage} (holds bundle/, method.toml)")
    s.add_argument("--gages", required=True)
    s.add_argument("--out", required=True)
    s.add_argument("--bfimax", type=float, default=0.8)
    s.add_argument("--threshold", type=float, default=0.9)
    s.add_argument("--a-quantile", type=float, default=0.9)
    s.add_argument("--skip", type=int, default=24)
    s.add_argument("--min-len", type=int, default=72)
    i = sub.add_parser("import")
    i.add_argument("--csv", required=True)
    i.add_argument("--run", required=True)
    i.add_argument("--out", required=True)
    sub.add_parser("selftest")
    a = ap.parse_args()
    {"make": make, "import": import_flags, "selftest": selftest}[a.cmd](a)


if __name__ == "__main__":
    main()
