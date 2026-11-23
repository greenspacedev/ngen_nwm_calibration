# Morris screening: Provo River (gage-10154200), 2026-11-23

Which Noah-OWP-Modular and CFE parameters change how well each NextGen catchment matches NWM?

- 53 catchments, 28 parameters (13 CFE, 13 Noah, 2 inert controls), 8 Morris trajectories per
  catchment, 4 levels (step = 2/3 of each range). 232 ngen runs, 17.2 s each, about 67 min, no failures.
- Target: NWM Retrospective v3.0 `qSfcLatRunoff + qBucket` summed per catchment.
  Scored WY2018-2021 (WY2017 warmup), hourly.
- Ranking metric: bounded KGE, KGE / (2 - KGE). `mu*` = mean absolute elementary effect, in
  bounded-KGE units per full parameter range. Median across catchments.
- Config: `config.toml` (ranges and their sources). Code: `scripts/screen_morris.py`.

## Ranking (median mu* of bounded KGE)

| Rank | Parameter | mu* | In top 10 of | Mostly moves |
|---:|---|---:|---:|---|
| 1 | CFE satdk | 0.222 | 100% | variability, bias |
| 2 | CFE maxsmc | 0.159 | 100% | variability, bias (largest effect on bias) |
| 3 | CFE b | 0.086 | 89% | variability, bias |
| 4 | CFE wltsmc | 0.076 | 85% | variability, bias |
| 5 | CFE Cgw | 0.074 | 72% | variability, timing |
| 6 | CFE refkdt | 0.074 | 77% | variability, bias |
| 7 | Noah SCAMAX | 0.072 | 92% | variability, timing (largest effect on correlation) |
| 8 | CFE slope | 0.062 | 64% | variability |
| 9 | CFE satpsi | 0.055 | 62% | variability, bias |
| 10 | CFE Kn | 0.053 | 53% | variability, bias |
| 11 | CFE expon | 0.046 | 53% | variability, timing |
| 12 | Noah HVT | 0.043 | 32% | variability, timing |
| 13 | CFE max_gw_storage | 0.041 | 49% | variability |
| 14 | CFE Klf | 0.039 | 43% | variability |
| 15 | CFE alpha_fc | 0.026 | 17% | variability |
| 16 | Noah MFSNO | 0.012 | 4% | |
| 17 | Noah CWP | 0.012 | 2% | |
| 18 | Noah RSURF_SNOW | 0.011 | 6% | |
| 19 | Noah BEXP | 0.006 | 0% | |
| 20 | Noah SMCMAX | 0.004 | 0% | |
| - | Noah MP, VCMX25, RSURF_EXP, DKSAT, REFKDT, SLOPE | 0 | 0% | inert in PET mode |
| - | Controls: CFE Kinf_nash_surface, Noah AXAJ | 0 | 0% | inert by construction |

"Mostly moves" compares mu* for the KGE components: bias (mean ratio), variability (std ratio),
and timing (correlation). See `sensitivity_summary.csv`, all metrics.

## Takeaways

- **About 15 parameters are worth calibrating against flow:** CFE's 13 (all but the control) plus
  Noah's SCAMAX and HVT. The rank-3-to-7 group shuffled between 3, 6, and 8 trajectories; the
  top two and the set of the top 15 did not.
- **Six Noah parameters are exactly inert**, the same as the controls. Not a bug: the NGIAB
  `.input` files set `stomatal_resistance_option = 4` and `evap_srfc_resistance_option = 5`
  (noah-owp-modular PR #125, Feb 2026), which make Noah compute a potential ET for CFE. Stomata,
  soil-surface resistance, and Noah's own soil water no longer reach an output. Three of these
  (MP, VCMX25, RSURF_EXP) are in ngiab-cal's default calibration list.
- **wltsmc (rank 4) is not in ngiab-cal's list**, but matters in 85% of catchments.
- **Noah's snow parameters (MFSNO, RSURF_SNOW) rank low against hourly flow.** SCAMAX is the
  exception and has the largest effect on correlation of any parameter: snowmelt timing. A
  Noah-first calibration against NWM snow water equivalent may rank them differently.

## Caveats

- One basin (snow-dominated, Utah), one 4-year scoring window.
- Ranges: ngiab-cal for its 18; Noah soil/vegetation tables for the new ones; `alpha_fc` 0.1-0.5
  was chosen (no published range). Wider ranges raise mu*.
- Morris screens one parameter at a time; sigma (in the CSVs) is large for most parameters,
  meaning strong interactions or nonlinearity. It ranks importance; it doesn't quantify it.
