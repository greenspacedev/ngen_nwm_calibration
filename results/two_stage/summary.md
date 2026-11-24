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
