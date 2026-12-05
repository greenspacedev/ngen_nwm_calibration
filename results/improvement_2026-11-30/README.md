# Calibration improvement research, 2026-11-30 (results)

Write-up and ranking: the improvement-research write-up (methodology, private). All runs on the Mac (`~/cal/variants/`,
`~/cal/variants_confirm/`, `~/cal/research/`); kernel from branch `improve-research`.

| Folder / file | What |
|---|---|
| `yearcfg/` | calibration on dry / wet / both years (`analyze_yearcfg.py` on `raw/yearcfg_results.csv`): `pairwise.csv`, `direction.csv`, `per_basin.csv`, `extreme_years.csv` |
| `winlen/` | 2 vs 3 calibration years (`analyze_winlen.py` on `raw/winlen_results.csv`) |
| `variants_dev/` | every dev-half variant vs control with the seed noise floor (`summarize_improvement.py`): `basin_level.csv`, `catchment_level.csv`, `noise_by_basin.csv`, `other_metrics.csv` (daily / sqrt KGE, volume) |
| `variants_confirm/` | the same for the confirmation half (dev winners only) |
| `search/` | iterations vs seeds (`analyze_search.py` on the `search_matrix.py` output): `screened/`, `all13/`, `combined_vs_screened_control.csv`, `per_catchment_b5_vs_b1.csv` |
| `variant_summaries/` | each variant's `summary.csv` (per-basin medians) |
| `raw/` | inputs copied from the Mac; per-catchment scores and parameters are not tracked (re-fetch with rsync) |

Variant names: `b1_*`, `b3_*`, `b5_*` from the main session; `b6_*` (noise, objectives, priors),
`b9_*` (all-13 noise), `b10_*` (combination), `b11_*` (Split KGE) dev half; `c_*` confirmation half.
