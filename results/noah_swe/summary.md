# Noah-OWP snow and CFE ET vs NWM (2026-11-24)

Step 2 of the Noah-first plan. `scripts/compare_noah_swe.py` runs each basin with bmi-driver
(~1–3 s per run) for two parameter sets, writes Noah's SNEQV/ACSNOM/SNOWH/QINSUR/EVAPOTRANS and
CFE's ACTUAL_ET, and scores them against the NWM land targets from `fetch_nwm_land.py`
(WY2017–2021, NWM's 3-hourly times):

- **baseline**: the uncalibrated model (calibrate.py iteration 0: AWI realization + .ini + tables)
- **calib15**: the six-basin 15-parameter flow calibration (`runs/calib15_<id>/best_params.csv`)

Medians across catchments (per-basin CSVs and figures here; per-catchment rows in
`runs/noah_swe_<id>/metrics.csv`).

| Basin | NWM peak SWE (mm) | SWE KGE base / cal | Peak ratio base / cal | Melt-out (days) base / cal | Melt ratio base | CFE ET base / cal (mm/yr) | NWM ET (mm/yr) |
|---|---|---|---|---|---|---|---|
| Provo UT | 366 | 0.92 / 0.93 | 1.03 / 1.03 | −6 / −7 | 0.88 | 374 / 206 | 293 |
| Black R VT | 83 | 0.71 / 0.71 | 0.92 / 0.96 | −18 / −10 | 0.99 | 535 / 371 | 306 |
| Chehalis WA | 48 | 0.42 / 0.60 | 0.92 / 0.96 | −3 / −1 | 0.99 | 556 / 482 | 324 |
| Greenbrier WV | 41 | 0.68 / 0.67 | 0.98 / 0.97 | −1 / −1 | 0.95 | 703 / 646 | 460 |
| Robinson Ck IL | 32 | 0.55 / 0.56 | 0.94 / 0.95 | −2 / −2 | 1.01 | 826 / 803 | 828 |
| Sipsey AL | 13 | 0.93 / 0.92 | 0.94 / 1.00 | 0 / 0 | 0.97 | 1098 / 963 | 940 |

## Findings

1. **Noah's snow already matches NWM.** Uncalibrated, peak SWE is within 8% of NWM in every
   basin and total melt within 12%; Provo's SWE KGE is 0.92. NWM's land model is Noah-MP, the
   forcing is AORC in both, and the snow physics options evidently line up. The one clear
   timing gap is Vermont: Noah melts out ~18 days early with ~22 fewer snow days per year. Provo
   melts ~6 days early and undershoots the dry WY2018 by ~20%. A Noah snow stage has little to
   gain except at Vermont-like sites.
2. **ET is the bigger mismatch, and the flow calibration is compensating through it.** Baseline
   CFE actual ET is above NWM's in 5 of 6 basins (+17% to +75%); only Illinois matches. Flow
   calibration moved it but not to NWM: Provo overshot to 206 vs 293 (30% low), Vermont, Chehalis
   and WV stayed 21–49% high. It also changed Noah's PET (Sipsey 1399 → 1268 mm/yr): HVT, which
   is a snow/canopy parameter, is being used as a PET knob.
3. **Two calibrated catchments grow glaciers.** `cat-19565` (VT) and `cat-1071220` (IL) have snow
   that never melts in calib15 (late-summer SWE 940 and 665 mm, rising every year). They are
   exactly the 2 of 225 catchments whose calibrated HVT (canopy top) fell below the table HVB
   (canopy bottom) for their forest type: 1.5 m vs 10 m and 2.8 m vs 7 m. The HVT range
   [0.5, 20] allows this. The flow KGE didn't catch it because the snowpack builds slowly over
   the two calibration years.

## What this changes in the plan

- Constrain HVT ≥ HVB per catchment (or calibrate it as a multiplier on the table value),
  in any calibration that includes it.
- Stage 1 (Noah snow): run it only where the baseline SWE fit is poor; for these basins that is
  Vermont. Candidate parameters MFSNO, SCAMAX, RSURF_SNOW, with HVT kept physical.
- Stage 2 (CFE on saved Noah outputs): add NWM ET to the objective (e.g. flow KGE plus an
  ET-bias penalty), so the calibration can't trade ET for runoff.

## Notes

- Noah-OWP's BMI `ACSNOM` is melt per step (mm), not an accumulation as its name and NWM's
  variable suggest.
- Melt-out = first time after NWM's WY peak with SWE below max(5 mm, 5% of that peak).
  Water years with NWM peak < 10 mm are skipped for peak ratio and melt-out.
- Low-snow basins (AL, IL, WV, WA) have episodic snow, so their SWE KGE is noisy and not a
  useful target.
