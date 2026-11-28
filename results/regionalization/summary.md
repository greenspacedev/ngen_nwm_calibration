# Run 5: regionalization at Susie Ck NV (10321590), 2026-11-28, laptop

No new calibration. Each of the 67 Susie Ck catchments (receivers) gets a donor catchment's run 3
ref parameters (per catchment, NWM targets, WY2018-19, 500 its). Donor seed s gives result seed s.
Scored by `scripts/eval_run3.py` (distributed C CFE, Docker `ngiab-bmidriver-fork:7dd77ad`) on the
same windows as run 3. The laptop rescored run 3 ref s1 at -0.576 held-out, the same as the Mac.
Built by `scripts/make_regional_params.py`, summarized by `scripts/summarize_run5.py`.

Donors are the nearest by z-scored attributes: log P, NWM ET/P, NWM runoff/P, elevation, slope,
mean TWI, bexp, log dksat, smcmax.

| Variant | Donors |
|---|---|
| default | none: hydrofabric CFE .ini values |
| innn | Susie Ck, outside the receiver's own upstream cluster |
| ingood | as innn, top third by calibration objective only |
| xall | the six other basins pooled (all picks came from Provo, so this equals Provo-only) |
| ...k5 | per-parameter median of the 5 nearest donors (log params in log space) |

Mean attribute distance to the donor: 0.41 inside Susie Ck, 3.07 to the nearest outside catchment.
One Provo catchment supplied 62 of the 67 cross-basin receivers.

## Held-out WY2020-21, mean over 3 seeds

| Variant | Catchment KGE vs NWM | Cluster daily KGE | Cluster vol ratio | Basin monthly KGE vs USGS | Basin vol vs USGS |
|---|---|---|---|---|---|
| ref: own calibration (run 3) | **-0.59** | **-0.52** | 0.62 | 0.38 | 1.08 |
| default (no calibration) | -25.7 | -14.4 | 4.23 | -5.74 | 5.35 |
| innn | -2.00 | -1.35 | 0.81 | **0.42** | 1.07 |
| innn k5 | -1.27 | -1.01 | 0.58 | 0.41 | 0.78 |
| ingood | -3.76 | -2.87 | 1.20 | 0.07 | 1.44 |
| ingood k5 | -4.80 | -2.46 | 1.01 | -0.17 | 1.47 |
| xall (Provo) | -2.78 | -1.47 | 2.52 | -4.73 | 5.44 |
| xall k5 | -2.04 | -1.70 | 3.10 | -3.72 | 4.70 |
| NWM itself vs USGS | | | | 0.22 | |

Seed ranges, basin monthly KGE vs USGS: innn 0.41-0.43, innn k5 0.39-0.45, ref 0.37-0.38,
xall -5.8 to -3.6.

## Reading

- **Regionalization does not fix the arid catchments.** No variant beats each catchment's own
  calibration at catchment or cluster scale.
- **In-basin transfer holds the basin-scale result.** Nearest in-basin donors give basin monthly
  KGE vs USGS of 0.41-0.42, the same as own calibration (0.38) and above NWM (0.22). Per-catchment
  calibration buys little at basin scale here. Caveat: the donors share the receivers' basin and
  forcing regime, so this is an optimistic transfer.
- **Cross-region transfer fails.** Provo (snow-fed) parameters give 4.7-5.4x the USGS volume. With
  no arid basin in the donor pool, the nearest analog is 7x farther than an in-basin neighbour.
- **Defaults are not a fallback.** Uncalibrated CFE gives 5.4x the USGS volume.
- **Best-fit donors transfer worse** (ingood). [H] The catchments that fit best in WY2018-19 are
  the wetter ones, so their parameters make too much water (vol 1.44x) in the drought.
- **Implication for question 8.** Regionalization is a usable arid fallback only with arid donors
  from the same region. That needs a second arid test basin (VPU 16) to test real cross-basin
  transfer. The 6 humid/snow basins can't serve as donors.
