# NWM target water budget per catchment (2026-11-25)

Scripts: `scripts/diagnose_et.py` (model ET split), `scripts/check_budget.py` (target QA column
`flag_budget`). Runs: `runs/stage2d_03180500`, `runs/et_diag_03180500`, `runs/noah_swe2_<gage>`
(rescored with flow KGE).

## 1. Stage 2d: ET term on total ET (Greenbrier)

`et_scope = "total"` scores P − QINSUR − ΔSWE + CFE ACTUAL_ET against NWM ET (stage 2c scored CFE
ET only). Medians over catchments, runoff-flagged targets excluded; ET area-weighted.

| | Total ET / NWM (held-out) | Flow KGE calib | Flow KGE held-out |
|---|---|---|---|
| 2c (CFE ET only) | 1.32 | 0.677 | 0.628 |
| 2d (total ET) | 1.23 | 0.633 | 0.572 |

ET moved 9 points toward NWM; held-out flow KGE fell 0.056; median PET multiplier 0.76 (floor 0.3).

## 2. Where the model's ET comes from (Greenbrier, mm/yr, calibration window)

| Variant | Noah loss (ECAN) | CFE ET from rain | CFE soil ET | Total ET | NWM ET | Q | NWM Q | ΔS |
|---|---|---|---|---|---|---|---|---|
| flow-only (calib15) | 82 (47) | 63 | 434 | 579 | 458 | 749 | 762 | 28 |
| 2d | 67 (47) | 47 | 427 | 540 | 458 | 739 | 762 | 78 |

The model budget closes exactly. NWM's own P − ET − Q for these (unflagged) catchments is
+136 mm/yr in the calibration window and +131 in the held-out window, ~10% of P, while the basin
as a whole closes to 3–4%. The runoff-flagged catchments are strongly negative.

## 3. Per-catchment NWM budget, all six basins

Residual (P − ET_nwm − Q_nwm)/P, WY2017–21. `flag_budget`: more than 10 points from the basin.

| Basin | Basin residual | Budget flags | Unflagged median / p90 |
|---|---|---|---|
| Provo UT | +4.7% | 8/53 | 6% / 11% |
| Sipsey AL | +4.8% | 7/31 | 4% / 10% |
| Greenbrier WV | +2.5% | **52/58** | 26% / 47% |
| Black R VT | +4.8% | **22/30** | 17% / 41% |
| Robinson IL | +3.6% | 12/34 | 9% / 19% |
| Chehalis WA | +6.5% | 6/19 | 10% / 20% |

Held-out flow KGE (median; runoff-flagged excluded), budget pass / fail:

| Basin | n pass/fail | Flow-only | Two-stage | Two-stage CFE ET/NWM, pass |
|---|---|---|---|---|
| Provo | 45/7 | 0.82 / 0.70 | 0.80 / 0.76 | 0.85 |
| Sipsey | 24/6 | 0.85 / 0.69 | 0.82 / 0.62 | 1.04 |
| Greenbrier | 6/34 | 0.75 / 0.69 | 0.71 / 0.53 | 1.01 |
| Vermont | 8/20 | 0.64 / 0.56 | 0.64 / 0.52 | 1.01 |
| Robinson IL | 22/12 | 0.76 / 0.73 | 0.76 / 0.73 | 0.98 |
| Chehalis | 13/6 | 0.88 / 0.72 | 0.78 / 0.63 | 1.01 |

Passing catchments score higher everywhere. Where the target closes, two-stage gets ET right at
0 to −0.04 flow KGE (Chehalis −0.10): most of the ET-vs-flow trade-off comes from the targets.

## 4. Cause: NWM surface runoff, not the crosswalk

- Geometry is fine. NHDPlusV2 catchment polygons (USGS WFS `wmadata:catchmentsp`) for Greenbrier's
  162 NWM reaches: every one lies inside its linked NextGen divide; per-divide areas match 0.99–1.01.
- `qSfcLatRunoff` is the misallocated part. Across catchments:

| Basin | Surface share of target | CV surface depth | CV bucket depth | CV of P − ET | corr(residual, surface depth) |
|---|---|---|---|---|---|
| Greenbrier | 78% | 1.31 | 0.36 | 0.08 | −1.00 |
| Vermont | 41% | 1.14 | 0.61 | 0.10 | −0.94 |
| Sipsey | 68% | 0.44 | 0.51 | 0.04 | −0.90 |
| Provo | 5% | 0.99 | 0.84 | 0.25 | −0.64 |

NWM routes overland flow on its 250 m terrain grid (DEM flow directions), so a reach's surface
inflow drains a different area than its NHD catchment. Basins dominated by surface runoff on
rugged terrain (WV, VT) are worst; bucket-dominated Provo is fine.

## 5. Options (decision pending; advisor)

- (a) Calibrate groups of catchments whose NWM budget closes (shared target, split by area).
- (b) Budget-scaled targets: keep NWM's hydrograph shape, rescale each catchment's volume so its
  budget closes like the basin's (basin volume unchanged). Experimental, branch
  `budget-scaled-targets` (`scripts/scale_targets.py`); not pure NWM output, which matters for parity.
- (c) Leave targets as NWM gives them; budget-failing catchments go to the fallback or a looser ET term.
