"""Where code and data live. The code is the cloned repo; data goes in a workspace folder.

Workspace (default <repo>/workspace, or $NGENCAL_WORKSPACE, or --workspace):
    basins/gage-<id>_<label>/      NGIAB folder from ngiab-prep (shared by every run of that basin)
    data/nwm/gage-<id>_<label>/    crosswalk, NWM CHRTOUT + LDASOUT subsets, target_check.csv
    data/usgs/usgs_<id>_daily_cms.csv
    runs/<name>/                   one calibration run: method.toml, state.json, run.log, steps' folders
<label> is the period's water years, e.g. WY2017-2021.
"""

import os
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

REPO = Path(__file__).resolve().parent.parent
SCRIPTS = REPO / "scripts"
RUST = REPO / "rust"


def wy_label(start: str, end: str) -> str:
    """Water-year label of [start, end): 2016-10-01..2021-10-01 -> WY2017-2021."""
    s, e = pd.Timestamp(start), pd.Timestamp(end) - pd.Timedelta("1h")
    return f"WY{s.year + (s.month >= 10)}-{e.year + (e.month >= 10)}"


@dataclass
class Workspace:
    root: Path

    @classmethod
    def resolve(cls, arg: Path | None) -> "Workspace":
        root = arg or (Path(os.environ["NGENCAL_WORKSPACE"]) if os.environ.get("NGENCAL_WORKSPACE") else REPO / "workspace")
        root = Path(root).expanduser().resolve()
        for sub in ("basins", "data/nwm", "data/usgs", "runs"):
            (root / sub).mkdir(parents=True, exist_ok=True)
        return cls(root)

    def basin(self, gid: str, label: str) -> Path:
        return self.root / "basins" / f"gage-{gid}_{label}"

    def nwm(self, gid: str, label: str) -> Path:
        return self.root / "data" / "nwm" / f"gage-{gid}_{label}"

    def usgs_daily(self, gid: str) -> Path:
        return self.root / "data" / "usgs" / f"usgs_{gid}_daily_cms.csv"

    def run(self, name: str) -> Path:
        return self.root / "runs" / name
