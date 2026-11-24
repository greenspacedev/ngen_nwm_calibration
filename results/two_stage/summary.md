# Two-stage vs flow-only calibration, six basins (2026-11-24)

- **Flow-only** = calib15: 13 CFE + Noah SCAMAX, HVT against NWM flow (KGE), no HVT bound.
- **Two-stage** = stage 1, Noah MFSNO/SCAMAX/RSURF_SNOW/HVT (HVT ≥ HVB + 0.5) against NWM SWE,
  only in catchments with ≥ 50 mm peak SWE and a poor baseline fit (Provo 35/53, Vermont 27/30);
  then stage 2, 13 CFE params against flow + ET (`kge_et`, ET weight 1) with Noah fixed.
- Both: 200 DDS iterations, calibrate WY2018–19, validate WY2020–21, bmi-driver. Evaluation is a
  full ngen + t-route run. Flagged targets are excluded from catchment medians. Numbers come from
  `summary.csv` (`scripts/summarize_two_stage.py`).

| Basin | Catchment KGE valid, flow-only → two-stage | Outlet KGE valid vs NWM | CFE ET / NWM ET: baseline, flow-only, two-stage | SWE KGE baseline → two-stage | Glaciers flow-only → two-stage |
|---|---|---|---|---|---|
| Provo UT | 0.82 → 0.80 | 0.94 → 0.82 | 1.29, 0.70, **0.85** | 0.92 → 0.93 | 0 → 0 |
| Black R VT | 0.57 → 0.54 | 0.76 → 0.74 | 1.76, 1.27, **1.10** | 0.71 → **0.90** | 1 → 0 |
| Chehalis WA | 0.85 → 0.77 | 0.83 → 0.80 | 1.67, 1.48, **1.00** | — | 0 → 0 |
| Greenbrier WV | 0.70 → 0.58 | 0.86 → 0.77 | 1.54, 1.43, **1.22** | — | 0 → 0 |
| Robinson Ck IL | 0.74 → 0.75 | 0.75 → 0.74 | 1.01, 0.97, 0.98 | — | 1 → 0 |
| Sipsey AL | 0.84 → 0.81 | 0.76 → 0.77 | 1.17, 1.02, 1.04 | — | 0 → 0 |

## Findings

1. **ET is fixed.** Median CFE ET is within 0–22% of NWM in every basin, against 3–48% off with
   flow-only calibration. Chehalis goes from 1.48 to 1.00 and Provo from 0.70 to 0.85.
2. **The glaciers are gone, and Vermont's snow is much better.** Stage 1 raised Vermont's SWE KGE
   from 0.71 to 0.90 and moved melt-out from 17 to 10 days early. Provo was already good
   (0.92 → 0.93).
3. **Flow skill drops where ET had been doing the work.** Held-out catchment KGE falls by 0.02–0.12,
   most in Greenbrier (−0.12) and Chehalis (−0.08). Those are the basins where flow-only
   calibration left ET furthest from NWM. Illinois and Sipsey, where ET was already about right,
   hardly change. Part of the flow-only skill was getting runoff right by distorting ET.
4. **CFE can't match NWM's flow and ET at once in some basins.** Greenbrier stays 22% high on ET
   even with the ET term. Provo ends 15% low on ET and loses outlet KGE (0.94 → 0.82). CFE, fed
   by Noah's PET, partitions water differently from NWM's Noah-MP. Calibration can trade between
   the two but can't fix both.

## Next options

- Tune the ET weight (e.g. 0.5) to place each basin on its flow/ET trade-off curve; cheap at ~1 s per iteration.
- Look at the PET input: Noah in PET mode gives CFE 1.6–2× NWM's actual ET as PET. A PET scaling
  parameter, or a different Noah option set, may let CFE match both.
- Check whether the drop is concentrated in particular catchments (per-catchment CSVs in
  `runs/stage2_<id>/eval/`).

## Stage 2b (2026-11-24): warm start + 500 iterations + wider ranges + ±10% ET tolerance

Run on three basins: Provo, plus the two where two-stage lost the most flow skill. Config:
`config/stage2b_cfe_gage-10154200.toml`. Table: `stage2b.csv` (`scripts/summarize_stage2b.py`).
Catchment KGE is the median vs NWM with flagged targets excluded; ET ratio is the median CFE/NWM over WY2017–2021.

| Basin | Run | Catchment KGE calib | Catchment KGE held-out | Outlet KGE held-out | ET ratio |
|---|---|---|---|---|---|
| Provo UT | flow-only | 0.92 | 0.82 | 0.94 | 0.70 |
| | two-stage | 0.87 | 0.80 | 0.82 | 0.85 |
| | **stage 2b** | 0.92 | **0.84** | 0.90 | 0.79 |
| Chehalis WA | flow-only | 0.88 | 0.85 | 0.83 | 1.48 |
| | two-stage | 0.75 | 0.77 | 0.80 | 1.00 |
| | **stage 2b** | 0.79 | **0.81** | 0.82 | 1.10 |
| Greenbrier WV | flow-only | 0.75 | 0.70 | 0.86 | 1.43 |
| | two-stage | 0.61 | 0.58 | 0.77 | 1.22 |
| | **stage 2b** | 0.68 | **0.58** | 0.78 | 1.26 |

- **Provo:** stage 2b recovers all of the loss. Held-out catchment KGE 0.84 beats flow-only (0.82),
  the outlet is back to 0.90, and ET is 21% low against flow-only's 30% low.
- **Chehalis:** about half of the loss comes back (0.77 → 0.81, flow-only 0.85), with ET at
  the band edge (1.10) against 1.48 for flow-only.
- **Greenbrier:** nothing comes back on held-out years (0.58). The calibration-period gain
  (0.61 → 0.68) doesn't transfer, and ET stays 26% high. This looks structural: CFE fed with
  Noah's PET can't match NWM's flow and ET together here. It's the test case for the PET multiplier.

## Stage 2c (2026-11-24): stage 2b + PET multiplier, Greenbrier WV

The PET multiplier is a per-catchment factor on the PET Noah passes to CFE. It's applied by the
bmi-driver fork (`input-scale` @ 7dd77ad, `input_scale:water_potential_evaporation_flux`), range
0.3–1.5, starting at 1.0; otherwise the settings are the same as 2b. Scored with bmi-driver
(`runs/noah_swe4_03180500`), because ngen ignores the key. Check: bmi-driver held-out KGE matches
the ngen evaluation for 2b within 5.5e-6. 40 of 58 catchments (18 flagged targets excluded).

| Run | Flow KGE calib | Flow KGE held-out | ET ratio (median per catchment) |
|---|---|---|---|
| baseline | −0.04 | 0.03 | 1.54 |
| flow-only (calib15) | 0.75 | 0.70 | 1.43 |
| two-stage | 0.61 | 0.58 | 1.22 |
| stage 2b | 0.68 | 0.58 | 1.26 |
| **stage 2c (PET multiplier)** | 0.68 | **0.63** | 1.24 |

- **Flow improves a little on held-out years:** 0.577 → 0.628 (basin median). Per catchment the median
  gain is +0.017, better in 23 of 40. That is still below flow-only (0.70).
- **ET barely moves.** The calibration picked multipliers of 0.42–1.23 (median 0.79), but used them for
  flow: calibration-window ET at the best set is 1.27× NWM (2b: 1.28×).
- **The ET target is incomplete.** Noah removes ~61 mm/yr (canopy evaporation, sublimation) before CFE
  sees the water; NWM's ET includes those terms, but the objective compares CFE's ET only.
  Area-weighted, total model ET is 61 + 507 = 568 mm/yr against NWM's 456, about 25% high. The
  objective sees 507 (11% high), so it barely pushes.

Water budget (area-weighted, mm/yr, WY2017–21): AORC P 1245; NWM runoff 670 + ET 456. Stage 2c:
QINSUR 1184, CFE ET 507, Q 584. All variants put 50–90 mm/yr into storage, mostly spin-up from
CFE's near-empty initial storages; 2c stores ~30 mm/yr more than 2b.

**Next:** score total ET (P − QINSUR + CFE ET) against NWM ET in the `kge_et` objective, then rerun 2c.
Keep the PET multiplier in the Rust kernel's version 1 (it helps flow and costs nothing at 1.0), but
on its own it doesn't fix Greenbrier's ET.
