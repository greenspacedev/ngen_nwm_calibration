"""Write per-basin two-stage configs into config/basins/ from the Provo templates.

    stage1_snow_gage-<id>.toml   Noah snow vs NWM SWE (only basins listed in SNOW_BASINS)
    stage2_cfe_gage-<id>.toml    CFE vs NWM flow + ET, Noah held at stage-1 values where stage 1 ran

Usage: python scripts/make_stage_configs.py
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GAGES = ["02450250", "03180500", "04296000", "05592050", "10154200", "12020000"]
# Basins with enough snow for a snow stage (results/noah_swe: NWM mean peak SWE >= 50 mm in
# a meaningful share of catchments). The others go straight to stage 2 with table Noah values.
SNOW_BASINS = {"10154200", "04296000"}


def main():
    s1 = (ROOT / "config" / "stage1_snow_gage-10154200.toml").read_text()
    s2 = (ROOT / "config" / "stage2_cfe_gage-10154200.toml").read_text()
    out = ROOT / "config" / "basins"
    for g in GAGES:
        sub = lambda t: t.replace("10154200", g)
        if g in SNOW_BASINS:
            (out / f"stage1_snow_gage-{g}.toml").write_text(sub(s1))
            (out / f"stage2_cfe_gage-{g}.toml").write_text(sub(s2))
        else:
            lines = [ln for ln in sub(s2).splitlines() if not ln.startswith("fixed_params")]
            (out / f"stage2_cfe_gage-{g}.toml").write_text("\n".join(lines) + "\n")
        print(g, "stage1+2" if g in SNOW_BASINS else "stage2 only")


if __name__ == "__main__":
    main()
