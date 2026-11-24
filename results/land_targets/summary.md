# NWM land-model targets on NextGen catchments (2026-11-24)

Step 1 of the Noah-first, two-stage calibration: NWM Retrospective v3.0 LDASOUT (1 km, 3-hourly)
averaged onto each NextGen catchment with `scripts/fetch_nwm_land.py`, WY2017–2021. Weights are
exact cell-overlap areas on the WRF-Hydro LCC grid; every catchment in all six basins is fully
covered (coverage 1.000) with no fill cells. Outputs are in `data/nwm/gage-<id>/` (not in git):
`nwm_ldasout_2016-10-01_2021-10-01.nc`, `land_weights.csv`, `land_check.csv`. Check figures:
`gage-<id>_grid.png` here.

Values are medians across catchments; peak SWE is the range of the five water-year peaks.

| Basin | Catchments | 1 km cells | Peak SWE (mm) | ET (mm/yr) | Melt (mm/yr) | Snow stage? |
|---|---|---|---|---|---|---|
| Provo UT 10154200 | 53 | 458 | 151–564 | 293 | 521 | yes |
| Black R VT 04296000 | 30 | 348 | 41–149 | 306 | 246 | yes |
| Chehalis WA 12020000 | 19 | 170 | 21–70 | 324 | 217 | marginal |
| Greenbrier WV 03180500 | 58 | 397 | 14–78 | 461 | 224 | marginal |
| Robinson Ck IL 05592050 | 34 | 303 | 10–55 | 829 | 140 | no |
| Sipsey Fork AL 02450250 | 31 | 285 | 2–45 | 940 | 25 | no |

## Water balance (area-weighted basin means, mm/yr)

AORC precipitation from the NGIAB forcing; runoff = NWM qSfcLatRunoff + qBucket target.

| Basin | Precip | NWM runoff | NWM ET | Residual |
|---|---|---|---|---|
| Sipsey AL | 1767 | 744 | 939 | 85 (5%) |
| Greenbrier WV | 1256 | 764 | 460 | 32 (3%) |
| Black R VT | 869 | 523 | 304 | 42 (5%) |
| Robinson Ck IL | 1249 | 371 | 833 | 45 (4%) |
| Provo UT | 725 | 397 | 293 | 34 (5%) |
| Chehalis WA | 2075 | 1614 | 325 | 136 (7%) |

The residual is positive everywhere (3–7%): storage change plus NWM's deep groundwater loss
and the 5 years' difference between NWM's own forcing run and the NGIAB AORC subset.

## Notes

- ACCET/ACSNOM restart at model segment boundaries (drops of 130–200 mm around Jan/Apr/Jul/Oct 1
  03:00). Per-step ET/melt treat drops > 2 mm as restarts; smaller drops are dew (99% < 0.07 mm
  per step) and stay as negative ET.
- NWM ET is actual ET. NGIAB's Noah runs in PET mode, so its EVAPOTRANS is not comparable; NWM ET
  is a check for the CFE stage (CFE produces the actual ET), not a Noah target.
- One S3 connection reset during the Sipsey download; the script now retries up to 4 times.
- Download time: 4.7–8.3 min per basin for 5 years × 4 variables (I/O-bound; 32 threads).
