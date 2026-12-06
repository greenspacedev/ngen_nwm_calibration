"""Checks of the D0.9 shape metrics and guard in scripts/scorecard.py (flash, big, shape_guard) on synthetic
series and X0.7 masks, plus one end-to-end `baseflow` card on fake scored arms.

Run: uv run pytest tests/test_shape_guard.py
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import baseflow_flags as bf  # noqa: E402
import scorecard as sc  # noqa: E402

EV, BF, ND = 0, 1, 255


def synthetic(n_storms=12, storm_h=20, gap_h=30, seed=1):
    """Hourly NWM-like target with n_storms storms; mask 0 on storm hours, 1 between them."""
    rng = np.random.default_rng(seed)
    n = n_storms * (storm_h + gap_h) + gap_h
    q = 1.0 + 0.01 * rng.random(n)
    m = np.full(n, BF, np.uint8)
    for k in range(n_storms):
        a = gap_h + k * (storm_h + gap_h)
        t = np.arange(storm_h)
        q[a:a + storm_h] += (1 + k) * np.sin(np.pi * (t + 0.5) / storm_h) + 0.2 * rng.random(storm_h)
        m[a:a + storm_h] = EV
    return q, m


def test_identical_gives_one():
    q, m = synthetic()
    r = sc.shape_metrics(q, q.copy(), m)
    assert r["flash"] == 1.0 and r["big"] == 1.0
    assert r["storms"] == 12


def test_halved_on_event_hours():
    q, m = synthetic()
    s = q.copy()
    ev = m == EV
    mu = q.mean()
    s[ev] = mu + 0.5 * (q[ev] - mu)
    r = sc.shape_metrics(q, s, m)
    assert abs(r["flash"] - 0.5) < 1e-12
    # the storm volumes shrink towards the mean too (mu below the storm flows): big < 1
    assert r["big"] < 1


def test_storm_count_and_length():
    q, m = synthetic(n_storms=7)
    r = sc.shape_metrics(q, q.copy(), m)
    assert r["storms"] == 7 and np.isnan(r["big"]) and r["flash"] == 1.0
    q, m = synthetic(n_storms=8)
    assert sc.shape_metrics(q, q.copy(), m)["big"] == 1.0
    # runs of 11 event hours are not storms
    q, m = synthetic(n_storms=10, storm_h=11)
    r = sc.shape_metrics(q, q.copy(), m)
    assert r["storms"] == 0 and np.isnan(r["big"])
    # too few consecutive event-hour pairs: flash NaN (10 pairs is not enough, 11 is)
    for storm_h, nan in ((11, True), (12, False)):
        q, m = synthetic(n_storms=1, storm_h=storm_h)
        r = sc.shape_metrics(q, q.copy(), m)
        assert r["flash_pairs"] == storm_h - 1 and np.isnan(r["flash"]) == nan


def test_nodata_hours_never_used():
    q, m = synthetic(n_storms=9, storm_h=24)
    s = 0.7 * q + 0.1
    # cut one storm in two with a no-data hour: two 11/12 h runs, not one 24 h storm
    a = 30 + 2 * (24 + 30)
    m[a + 12] = ND
    base = sc.shape_metrics(q, s, m)
    assert base["storms"] == 9 and base["flash_pairs"] == 9 * 23 - 2  # one 12 h storm, one 11 h run
    for junk in (1e9, -1e9, np.nan):
        q2, s2 = q.copy(), s.copy()
        q2[m == ND], s2[m == ND] = junk, -junk
        r = sc.shape_metrics(q2, s2, m)
        assert r == base, (junk, r, base)
    # a NaN target on an event hour counts as missing too
    q3 = q.copy()
    q3[a + 12] = np.nan
    m3 = m.copy()
    m3[a + 12] = EV
    assert sc.shape_metrics(q3, s, m3) == base
    # all-no-data window: NaN, no crash
    r = sc.shape_metrics(q, s, np.full_like(m, ND))
    assert np.isnan(r["flash"]) and np.isnan(r["big"])


def test_guard_threshold():
    assert sc.shape_guard(-0.11) == "FAIL"
    assert sc.shape_guard(-0.09) == "PASS"
    assert sc.shape_guard(0.5) == "PASS"
    assert sc.shape_guard(float("nan")) == "n/a"


# ---------------------------------------------------------------- end to end: `baseflow` on fake arms
def fake_arms(tmp: Path, ks: dict, gages=("00000001", "00000002"), cats=("cat-1", "cat-2")):
    """Scored arms whose sim = mu + k (NWM - mu) on event hours (flash = k exactly) and masks for them."""
    root, masks = tmp / "scored", tmp / "masks"
    q, m = synthetic(n_storms=10)
    n = len(q)
    start = "2016-10-01 00:00:00"
    for gi, g in enumerate(gages):
        Q = np.vstack([q * (1 + gi + j) for j in range(len(cats))])
        M = np.vstack([m] * len(cats))
        hdr = {"format": bf.FORMAT, "bundle_start_time": start, "n_steps": n, "catchments": list(cats),
               "windows": {"valid": [0, n - 1]}, "method": {"filter": "synthetic"},
               "basin": {"longest": {"valid": {"start": 0, "end": 29, "hours": 30}}}}  # first base-flow gap
        bf.write_mask(masks / g, hdr, M, None)
        for arm, k in ks.items():
            d = root / arm / g
            sd = d / "series_valid"
            sd.mkdir(parents=True)
            S = Q.copy()
            for j in range(len(cats)):
                ev = M[j] == EV
                mu = Q[j].mean()
                S[j, ev] = mu + k * (Q[j, ev] - mu)
            np.stack([Q, S], axis=1).astype("<f4").tofile(sd / "series.f32")
            (sd / "series.json").write_text(json.dumps({"catchments": list(cats), "n_steps": n, "k0": 0,
                                                        "k1": n - 1, "bundle_start_time": start}))
            for w in ("calib", "valid"):
                pd.DataFrame({"cat_id": list(cats), "kge": 0.5, "nmae": 0.3}).to_csv(d / f"score_{w}.csv", index=False)
            info = {"arm": arm, "gage": g, "set": "", "source": str(tmp / "nowhere"), "uncalibrated": True,
                    "class": "rain" if gi == 0 else "snow", "qa_flag": {c: False for c in cats}, "giant": []}
            (d / "info.json").write_text(json.dumps(info))
    return root, masks


def test_card_guard(tmp_path):
    root, masks = fake_arms(tmp_path, {"ref": 1.0, "bad": 0.89, "ok": 0.91})
    bfr, _, card = sc.baseflow_tables(root, masks, "ref", "bad")
    cw = card["windows"]["valid"]
    assert set(card["arms"]) == {"ref", "bad", "ok"} and "calib" not in card["windows"]
    assert abs(cw["by_arm"]["ref"]["flash"] - 1) < 1e-6 and abs(cw["by_arm"]["bad"]["flash"] - 0.89) < 1e-6
    assert abs(cw["paired"]["bad"]["flash"]["basin_diff"] + 0.11) < 1e-6
    g = cw["guard"]
    assert g["bad"]["all"]["verdict"] == "FAIL" and g["ok"]["all"]["verdict"] == "PASS"
    assert set(g["bad"]) == {"all", "rain", "snow"}
    assert all(v["verdict"] == "FAIL" for v in g["bad"].values())
    assert all(v["verdict"] == "PASS" for v in g["ok"].values())
    md = sc.baseflow_markdown(card, "ref", "bad", root)
    assert "- bad: D0.9 guard: flashiness ratio change vs ref = -0.11 [-0.11, -0.11] → FAIL (limit -0.10)" in md
    assert "- ok: D0.9 guard: flashiness ratio change vs ref = -0.09 [-0.09, -0.09] → PASS (limit -0.10)" in md
    assert "- bad (snow, 1 basin): D0.9 guard" in md
    snow = [ln for ln in md.splitlines() if ln.startswith("- bad (snow, 1 basin): D0.9 guard")]
    assert len(snow) == 1 and snow[0].endswith(", information only")  # only the all-basin guard binds
    assert "information only" not in [ln for ln in md.splitlines() if ln.startswith("- bad: D0.9 guard")][0]
    assert {"flash", "big", "storms", "flash_pairs"} <= set(bfr.columns)
