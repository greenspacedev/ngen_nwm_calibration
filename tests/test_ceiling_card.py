"""End-to-end checks of scripts/ceiling_card.py on synthetic scorecard folders (X2.8 ceiling card).

Run: uv run --no-project --python 3.12 --with pandas --with numpy --with pytest pytest tests/test_ceiling_card.py
"""
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
CARD = ROOT / "scripts" / "ceiling_card.py"
C1 = ROOT / "ngencal" / "methods" / "C1.toml"
CATS = ["cat-1", "cat-2", "cat-3", "cat-4"]


def make_run(tmp: Path, gage: str, flagged=(), arm="m4") -> Path:
    """A fake ngencal run folder: stage2.toml pointing at an NWM folder with a target_check.csv, and a
    method.toml with the windows (swapped for the oracle, as C1o)."""
    nwm = tmp / "nwm" / gage
    nwm.mkdir(parents=True, exist_ok=True)
    pd.DataFrame({"divide_id": CATS, "flag": [c in flagged for c in CATS], "area_km2": 10.0,
                  "runoff_mm_yr": 100.0}).to_csv(nwm / "target_check.csv", index=False)
    run = tmp / "runs" / f"{arm}-{gage}"
    run.mkdir(parents=True, exist_ok=True)
    (run / "stage2.toml").write_text(f'[run]\nnwm_dir = "{nwm}"\n')
    a, b = ("2017-10-01", "2019-09-30 23:00"), ("2019-10-01", "2021-09-30 23:00")
    cw, vw = (b, a) if arm == "oracle" else (a, b)
    (run / "method.toml").write_text(f'[period]\ncalib_start = "{cw[0]}"\ncalib_end = "{cw[1]}"\n'
                                     f'valid_start = "{vw[0]}"\nvalid_end = "{vw[1]}"\n')
    return run


def make_arm(score: Path, arm: str, gage: str, run: Path, valid: dict, calib: dict, cls="rain"):
    """<score>/<arm>/<gage>/ with score_{calib,valid}.csv (nmae, kge, log_nse per cat), info.json, params.csv."""
    d = score / arm / gage
    d.mkdir(parents=True, exist_ok=True)
    for name, v in (("valid", valid), ("calib", calib)):
        pd.DataFrame({"cat_id": CATS, "nmae": v["nmae"], "kge": v["kge"], "log_nse": v.get("log_nse", 0.5)}) \
            .to_csv(d / f"score_{name}.csv", index=False)
    pd.DataFrame({"cat_id": CATS, "CFE.b": [1.0, 5.0, 10.0, 20.0]}).to_csv(d / "params.csv", index=False)
    info = {"arm": arm, "gage": gage, "set": "B-dev", "source": str(run), "bundle": str(run / "bundle"), "uncalibrated": False,
            "class": cls, "qa_flag": {}, "giant": [], "ranges": {"b": [1.0, 20.0]}, "manifest": None}
    (d / "info.json").write_text(json.dumps(info))


def run_card(tmp: Path, m4: Path, ce: Path, orc: Path) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(CARD), "--m4", str(m4), "--ceil", str(ce), "--oracle", str(orc),
                           "--ranges", str(C1), "--out", str(tmp / "card")], capture_output=True, text=True)


def setup(tmp: Path, oracle_extra_gage=False, nan_cat=None):
    rng = np.random.default_rng(1)
    m4s, xs = tmp / "t2run", tmp / "x28"
    for g, cls in (("01000001", "rain"), ("01000002", "snow")):
        runs = {x: make_run(tmp, g, flagged=("cat-4",), arm=x) for x in ("t2m4", "ceil", "oracle")}
        v = lambda lo, hi: {"nmae": rng.uniform(lo, hi, 4), "kge": rng.uniform(0, 0.9, 4)}
        m4v, cev, orv_valid, orv_calib = v(0.5, 0.9), v(0.4, 0.6), v(0.4, 0.8), v(0.1, 0.3)
        if nan_cat:
            orv_calib["nmae"][CATS.index(nan_cat)] = np.nan
        make_arm(m4s, "t2m4", g, runs["t2m4"], m4v, v(0.3, 0.5), cls)
        make_arm(xs, "ceil", g, runs["ceil"], cev, v(0.2, 0.4), cls)
        # oracle: score_calib.csv is its own calibration window (WY2020-21); valid is WY2018-19
        make_arm(xs, "oracle", g, runs["oracle"], orv_valid, orv_calib, cls)
    if oracle_extra_gage:  # the ceil run of this basin failed, the oracle's finished
        g = "01000003"
        v = {"nmae": [0.5] * 4, "kge": [0.5] * 4}
        make_arm(m4s, "t2m4", g, make_run(tmp, g, arm="t2m4"), v, v)
        make_arm(xs, "oracle", g, make_run(tmp, g, arm="oracle"), v, v)
    return m4s / "t2m4", xs / "ceil", xs / "oracle"


def test_gaps_add_up_and_use_the_right_windows(tmp_path):
    m4, ce, orc = setup(tmp_path)
    r = run_card(tmp_path, m4, ce, orc)
    assert r.returncode == 0, r.stderr
    d = pd.read_csv(tmp_path / "card" / "per_catchment.csv", dtype={"gage": str}).set_index(["gage", "cat_id"])
    # cat-4 is QA-flagged in both basins: left out
    assert sorted(d.index.get_level_values(1).unique()) == ["cat-1", "cat-2", "cat-3"]
    assert len(d) == 6
    for name in ("nmae", "1-kge"):
        tot = d[f"{name}_structure"] + d[f"{name}_transfer"] + d[f"{name}_search"]
        assert np.allclose(tot, d[f"{name}_m4"])
    for (g, c), row in d.iterrows():
        m4v = pd.read_csv(m4 / g / "score_valid.csv").set_index("cat_id").loc[c]
        cev = pd.read_csv(ce / g / "score_valid.csv").set_index("cat_id").loc[c]
        orc_cal = pd.read_csv(orc / g / "score_calib.csv").set_index("cat_id").loc[c]
        assert np.isclose(row.nmae_m4, m4v.nmae) and np.isclose(row.nmae_ceil, cev.nmae)
        assert np.isclose(row.nmae_structure, orc_cal.nmae)  # oracle's own window = WY2020-21
        assert np.isclose(row["1-kge_structure"], 1 - orc_cal.kge)
        assert np.isclose(row.log_nse_oracle, orc_cal.log_nse)


def test_oracle_basin_without_ceil_does_not_crash(tmp_path):
    m4, ce, orc = setup(tmp_path, oracle_extra_gage=True)
    r = run_card(tmp_path, m4, ce, orc)
    assert r.returncode == 0, r.stderr
    d = pd.read_csv(tmp_path / "card" / "per_catchment.csv", dtype={"gage": str})
    assert "01000003" not in set(d.gage)


def test_nan_part_drops_the_catchment_from_that_split(tmp_path):
    m4, ce, orc = setup(tmp_path, nan_cat="cat-2")
    r = run_card(tmp_path, m4, ce, orc)
    assert r.returncode == 0, r.stderr
    d = pd.read_csv(tmp_path / "card" / "per_catchment.csv", dtype={"gage": str})
    card = pd.read_csv(tmp_path / "card" / "card.csv", index_col=0)
    ok = d.dropna(subset=["nmae_structure", "nmae_transfer", "nmae_search"])
    assert len(ok) == 4
    shares = sum(float(card.loc["all", f"nmae {p} share"]) for p in ("structure", "transfer", "search"))
    assert np.isclose(shares, 1.0)
    assert np.isclose(float(card.loc["all", "nmae total (M4)"]), ok.nmae_m4.median())


def test_swapped_ceil_and_oracle_stop(tmp_path):
    m4, ce, orc = setup(tmp_path)
    r = run_card(tmp_path, m4, orc, ce)
    assert r.returncode != 0 and "WY2020-21" in r.stderr
