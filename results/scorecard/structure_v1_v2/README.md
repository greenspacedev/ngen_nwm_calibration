# Scorecard: structure variants X3.15 v1 and v2 vs the current design (M2), T1, B-dev

Scored 2026-12-02 on benchmac by the optimizer/structure session with `scripts/scorecard.py` (PR #14 build,
~/cal/scorecard/repo). Each variant was scored on its own rebuilt bundle (its own Noah outputs); the
bundles were deleted afterwards. Seeds 1–3; seeds 4–6 are in Mac `~/cal/structure/compare_v1.md`.

- `v1/`: no Noah calibration (stage 1 off), the 12 B-dev basins where stage 1 runs (459 catchments)
- `v2/`: stage 1 ungated (every catchment with peak SWE ≥ 10 mm, no fit gate), 24 B-dev basins (875)

Each folder: `summary.md`, `scorecard.json`, `per_catchment.csv` (read with dtype={"gage": str}), and the
per-arm, per-gage score files.
