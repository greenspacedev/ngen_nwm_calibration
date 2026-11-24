"""Stage 2b vs stage 2 vs flow-only (calib15) on the basins where stage 2b ran.

Usage: python scripts/summarize_stage2b.py   -> prints a table, writes results/two_stage/stage2b.csv
"""

import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
BASINS = {"10154200": "Provo UT", "12020000": "Chehalis WA", "03180500": "Greenbrier WV"}
RUNS = {"flow-only": "calib15", "two-stage": "stage2", "stage 2b": "stage2b"}
NOAH_VARIANT = {"flow-only": "calib15", "two-stage": "two_stage", "stage 2b": "stage2b"}


def outlet_valid(summary_txt: Path) -> float:
    txt = summary_txt.read_text().split("== 3.")[1].split("== 4.")[0]
    per = None
    for line in txt.splitlines():
        parts = line.split()
        if parts and parts[0] in ("calibration", "validation"):
            per, parts = parts[0], parts[1:]
        if per == "validation" and len(parts) >= 4 and parts[:3] == ["calibrated", "vs", "NWM"]:
            return float(parts[3])
    return float("nan")


def main():
    rows = []
    for g, name in BASINS.items():
        flagged = json.loads((ROOT / "results" / "basins" / f"{g}.json").read_text()).get("flagged_targets", [])
        m = pd.read_csv(ROOT / "runs" / f"noah_swe3_{g}" / "metrics.csv")
        m = m[~m.cat_id.isin(flagged)]
        for label, run in RUNS.items():
            pc = pd.read_csv(ROOT / "runs" / f"{run}_{g}" / "eval" / "per_catchment.csv")
            pc = pc[(pc.params == "calibrated") & ~pc.cat_id.isin(flagged)]
            mv = m[m.variant == NOAH_VARIANT[label]]
            rows.append({
                "basin": name, "run": label,
                "cat_kge_calib": pc[pc.period == "calibration"].KGE.median(),
                "cat_kge_valid": pc[pc.period == "validation"].KGE.median(),
                "outlet_kge_valid": outlet_valid(ROOT / "runs" / f"{run}_{g}" / "eval" / "summary.txt"),
                "et_ratio": (mv.et_cfe_mm_yr / mv.et_nwm_mm_yr).median(),
            })
    d = pd.DataFrame(rows).set_index(["basin", "run"])
    out = ROOT / "results" / "two_stage"
    d.to_csv(out / "stage2b.csv")
    print(d.round(2).to_string())


if __name__ == "__main__":
    main()
