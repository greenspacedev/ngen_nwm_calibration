# X2.11: where is the water at NWM's spikes that CFE never gets? (Q2.10, follows F2.17)

Script `scripts/experiments/X2.11/spike_input.py`; console output `output.txt`; one row per spike in
`spikes.csv.gz`.

Data:
- T2 · M4 bundles of the 24 B-dev basins, 856 QA-passing catchments, held-out WY2020–21.
- A spike is an hour in the top 1% of hourly rises in the NWM target, per catchment (161,402 spikes), as in F2.17.
- Per spike, within the 24 h up to it:
  - Noah-OWP's water to the soil surface (QINSUR, rain + melt);
  - AORC precipitation over the catchment and anywhere in the basin (bundle series);
  - NWM's own snowmelt and snowpack (LDASOUT MELT_3h / SNEQV, area-weighted per divide, from the target fetch).

Spikes with no Noah input go into the first kind that fits:
- **held**: rain in our forcing, but Noah-OWP passed none (split by Noah snowpack).
- **nwmmelt**: no rain, but NWM melted snow.
- **late**: rain only 1–3 days earlier.
- **nearby**: rain elsewhere in the basin only.
- **none**: no rain, and no NWM melt.

## By count (mean share of spikes over catchments)

| class | with input | held | held (snow) | NWM melt | late | nearby | none |
|---|---|---|---|---|---|---|---|
| rain | 0.90 | 0.00 | 0.00 | 0.02 | 0.07 | 0.00 | 0.00 |
| snow | 0.76 | 0.02 | 0.03 | 0.08 | 0.05 | 0.01 | 0.05 |
| mixed snow/rain | 0.54 | 0.02 | 0.04 | 0.13 | 0.09 | 0.01 | 0.17 |
| arid rain-fed | 0.58 | 0.01 | 0.03 | 0.05 | 0.14 | 0.01 | 0.18 |
| arid snowmelt | 0.36 | 0.01 | 0.04 | 0.08 | 0.15 | 0.05 | 0.31 |

## By size (share of the summed rise, rise ÷ mean target flow)

| class | with input | held (both) | NWM melt | late | nearby | none |
|---|---|---|---|---|---|---|
| rain | **0.985** | 0.001 | 0.007 | 0.005 | 0.000 | 0.001 |
| snow | **0.905** | 0.017 | 0.052 | 0.017 | 0.000 | 0.008 |
| mixed snow/rain | **0.732** | 0.052 | **0.188** | 0.014 | 0.001 | 0.012 |
| arid rain-fed | **0.890** | 0.009 | 0.030 | 0.031 | 0.002 | 0.037 |
| arid snowmelt | **0.704** | 0.009 | **0.275** | 0.006 | 0.000 | 0.005 |

Median rise size (÷ mean flow):
- spikes with input: 1.10;
- NWM melt: 0.10;
- late, none, nearby and held: 0.003–0.018.

78% of the no-input spikes fall in February–May.

## Reading

- **Our forcing is not missing rain.** Rain falling only on a neighbouring catchment accounts for ≤ 0.2% of the
  spike rise in every class. Rain that Noah-OWP holds back is ≤ 2% outside mixed basins, and 5% in mixed basins,
  mostly onto a snowpack.
- **Most no-input spikes are tiny.** By count they are many (F2.17: about half in arid basins), but "late" and
  "none" have median rises of 0.7–1.8% of the mean flow. They are small steps in NWM's slow part, not storms.
  Weighted by size, **89% of the arid rain-fed spike rise comes with Noah input**. So the arid rain-fed storm gap
  is CFE's response (structure, F2.13: Schaake fails storm by storm), not an input mismatch. This corrects the
  arid half of F2.17's reading.
- **The one material input gap is NWM snowmelt.** In arid snowmelt and mixed basins, 28% and 19% of the spike
  rise comes from snow that NWM melts while Noah-OWP delivers no water at the time (5% in snow basins). Nearly
  all of it happens with an NWM snowpack (0.9). So it's a difference in snow timing or melt rate between NWM's
  Noah-MP and Noah-OWP, which stage 1 doesn't fix. This fits Q2.7 (Vermont melts early) and Q2.11 (Iman's snow
  elevation bands).
- **Card prediction:** partly wrong. The card predicted held-back rain in snow-affected arid basins; it is NWM
  melt without Noah melt. It predicted rain-fed arid spikes with no AORC rain; those exist but are negligible by
  size.

## Caveats

- The thresholds (0.1 mm/h, 1 mm melt, 24 h) are choices. The by-size split is what's robust: the no-input
  kinds stay small for any reasonable threshold, because their rises are small.
- NWM melt is 3-hourly and area-averaged over 1 km cells per divide.
