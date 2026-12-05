"""Checks of scripts/baseflow_flags.py (X0.7 base-flow mask): the filter self-test on a synthetic hydrograph
(exponential recession plus storms), the mask file round trip, `make` on a fake bundle, and `import`.

Run: uv run --no-project --python 3.12 --with pandas --with numpy --with pytest pytest tests/test_baseflow_flags.py
"""
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import baseflow_flags as bf  # noqa: E402

SCRIPT = ROOT / "scripts" / "baseflow_flags.py"


def test_selftest():
    bf.selftest()


def test_recession_constant_ignores_quantization():
    # a slow recession stored in 1e-5 steps: most hours are flat, the 24 h rates still find k
    k = 0.9999
    q = np.round(0.05 * k ** np.arange(24 * 60), 5)
    q = np.concatenate([q, q, q])  # three segments (jumps up between them)
    a, nseg = bf.recession_constant(q, quantile=0.5)
    assert nseg == 3
    assert abs(a - k) < 2e-5, a


def fake_run(tmp: Path, q: np.ndarray, start="2016-10-01 00:00:00") -> Path:
    """Run folder with a cfe-bundle-2-shaped bundle (only what baseflow_flags reads) and a method.toml."""
    run = tmp / "t2m4-00000001"
    (run / "bundle").mkdir(parents=True)
    c, n = q.shape
    meta = {"format": "cfe-bundle-2", "start_time": start, "n_steps": n,
            "catchments": [{"id": f"cat-{i}"} for i in range(c)]}
    (run / "bundle" / "meta.json").write_text(json.dumps(meta))
    s = np.zeros((c, 3, n))
    s[:, 0] = q
    s.astype("<f8").tofile(run / "bundle" / "series.f64")
    (run / "method.toml").write_text('[period]\ncalib_start = "2016-10-11"\ncalib_end = "2016-12-31 23:00"\n'
                                     'valid_start = "2017-01-01"\nvalid_end = "2017-03-31 23:00"\n')
    return run


def test_make_and_read(tmp_path):
    q1, truth, _ = bf.synthetic(n=24 * 182)
    q = np.vstack([q1, 0.5 * q1])
    q[1, 100] = np.nan
    run = fake_run(tmp_path, q)
    out = tmp_path / "masks"
    r = subprocess.run([sys.executable, SCRIPT, "make", "--runs", str(run).replace("00000001", "{gage}"),
                        "--gages", "00000001", "--out", out], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    h, m, bm = bf.read_mask(out / "00000001")
    assert h["format"] == bf.FORMAT and h["source"] == "eckhardt"
    assert m.shape == (2, q.shape[1]) and bm.shape == (q.shape[1],)
    assert m[1, 100] == bf.NODATA and bm[100] == bf.NODATA  # basin sum is NaN where a catchment is
    # scaling the flow doesn't change the mask; the flagged hours are recession hours
    ok = np.arange(q.shape[1]) != 100
    assert (m[0, ok] == m[1, ok]).all()
    assert truth[m[0] == 1].mean() > 0.99
    k0, k1 = h["windows"]["valid"]
    assert k0 == 92 * 24 and k1 == k0 + 90 * 24 - 1
    lv = h["basin"]["longest"]["valid"]
    assert k0 <= lv["start"] <= lv["end"] <= k1 and lv["hours"] == lv["end"] - lv["start"] + 1
    assert (bm[lv["start"]:lv["end"] + 1] == 1).all()
    assert (out / "README.md").exists()


def test_import(tmp_path):
    q = np.ones((2, 48))
    run = fake_run(tmp_path, q)
    rows = [("2016-10-01 05:00", "cat-1", 1), ("2016-10-01 06:00", "cat-1", 0), ("2016-10-02 23:00", "cat-0", 1),
            ("2016-10-03 00:00", "cat-0", 1), ("2016-10-01 00:00", "cat-9", 1)]  # last two outside the bundle
    pd.DataFrame(rows, columns=["time", "cat_id", "flag"]).to_csv(tmp_path / "flags.csv", index=False)
    r = subprocess.run([sys.executable, SCRIPT, "import", "--csv", tmp_path / "flags.csv", "--run", run,
                        "--out", tmp_path / "imp"], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    h, m, bm = bf.read_mask(tmp_path / "imp")
    assert h["source"] == "import" and bm is None
    assert m[1, 5] == 1 and m[1, 6] == 0 and m[0, 47] == 1
    assert (m == bf.NODATA).sum() == 2 * 48 - 3
