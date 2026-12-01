# Brief: NextGen NOM-CFE calibrated to NWM across basin types

Figures, tables and the PDF for the brief "Emulating the NWM with NextGen: Basin-by-Basin Calibration
of NOM-CFE" (December 2026). Every number in the brief comes from these scripts' outputs.

## Inputs

- **Sweep**: 45 `ngencal basin` runs at default settings (`sweep-<gage>`; 35 CAMELS basins across
  climate classes + 9 earlier test basins + Seco Ck TX, which is excluded as ephemeral). The basin list
  with group labels is a CSV passed as `<sweep basin list>`.
- **All-13 variant**: the same basins recalibrated with all 13 CFE parameters, best of 3 DDS searches
  × 500 iterations, by `scripts/variant_sweep.py` (branch `improve`). This is the method the brief
  reports; the sweep supplies baselines, classes and targets.

## Steps

| Step | Script | Output |
|---|---|---|
| 1 | `sync_sweep.sh <workspace> <results>` | small result files of each sweep run + target QA tables |
| 2 | `rerun_eval.py` | the all-13 variant re-scored with the standard modules in ngen (`<variant>/eval/`) |
| 3 | `rescreen.py`, then `fig_test2.py` | test 2: re-screening at the all-13 optimum (`test2_summary.csv`) |
| 4 | `fig_identifiability.py` | test 1: parameter identifiability across seeds (`test1_summary.csv`) |
| 5 | `build.sh <results> <basin list> <out> <variant>` | everything below, then `brief.pdf` |

`build.sh` runs, in order: `overlay_variant.py` (swap the all-13 results into sweep-format folders),
`fig_kge_by_class.py` (Figure 1), `fig_kge_vs_runoff.py` (Figure 2), `fig_param_tests.py` (Figure 3,
from the two test summaries), `fig_params_by_class.py` (Figure 4), `make_tables.py` (Table 1 and the
per-basin table), `facts.py` (key numbers as JSON), and compiles `brief.typ` with Typst. `collect.py`
is the shared loader: basin groups, QA exclusions (ephemeral gages, subsets whose area doesn't match
the gage) and per-basin metrics.

Steps 2–4 run where the sweep's workspace lives (they need the model engine and the Rust kernel).

## Supplementary figures (not in the brief)

| Script | Figure |
|---|---|
| `fig_screening.py` | Morris screening ranks by basin and class |
| `fig_variant.py` | a calibration variant vs the sweep, by basin group |
| `usgs_hourly.py`, `fig_usgs_hourly.py` | daily vs hourly KGE against USGS gages (unrouted basin sums) |

## Notes

- The target is NWM Retrospective v3.0 catchment inflow, not observed streamflow; USGS comparisons are
  secondary and use unrouted basin sums.
- The prose in `brief.typ` is written by hand; its numbers were checked against `facts.json` and the
  test summaries.
- The VPU 06 full-region numbers in the brief come from `results/vpu06/` (branch `cfe-rust`).
