# Where NWM's storm spikes come from (storm-shape check, 2026-12-05)

Script `spike_source.py`; per-catchment table `spike_source.csv.gz`; console output `spike_source_output.txt`.

Data:
- T2 · M4 · B-dev, 858 QA-passing catchments in 24 basins, held-out WY2020–21.
- NWM's own surface / bucket split of the target (form m components).
- CFE's input water: Noah QINSUR from the bundle; its sum matches basin precipitation (3,023 vs 3,107 mm on
  02014000).
- M4's simulated flow.

A spike is an hour in the top 1% of hourly rises in the NWM target.

| class | NWM hourly variance from the surface part | spikes carried by the surface part | spikes with input > 0.1 mm/h within 3 h / 12 h / 24 h | CFE rise at NWM spikes (÷ NWM's) | corr(input, Δflow) NWM / CFE |
|---|---|---|---|---|---|
| rain | 1.00 | 100 % | 64 / 85 / 96 % | 0.12 | 0.28 / 0.61 |
| snow | 1.00 | 100 % | 73 / 79 / 84 % | 0.05 | 0.19 / 0.46 |
| arid rain-fed | 1.00 | 100 % | 38 / 45 / 56 % | 0.00 | 0.26 / 0.56 |
| mixed snow/rain | 0.98 | 11 % | 22 / 34 / 46 % | 0.00 | 0.02 / 0.56 |
| arid snowmelt | 1.00 | 4 % | 13 / 23 / 34 % | 0.00 | 0.01 / 0.49 |
| all | 1.00 | 79 % | 49 / 69 / 80 % | 0.00 | 0.19 / 0.56 |

(Medians over catchments. Both models respond in the same hour: best lag 0 h.)

## Reading
- **Rain and snow basins:** NWM's spikes are surface runoff, and CFE's input has water at the time (96% within
  24 h in rain basins). CFE's rise at those hours is ~0.1 of NWM's. The mismatch here is how CFE turns input into
  surface runoff (response size and shape), i.e. model structure.
- **Arid rain-fed basins:** about half of NWM's spikes have no input water in CFE's forcing within 24 h. CFE can't
  produce those at all. That part is an input / target mismatch, not structure.
- **Mixed and snowmelt basins:** the top spikes are mostly in NWM's *bucket* part. Most have no input within
  24 h, so they come from NWM's own snow and bucket dynamics, which Noah-OWP's QINSUR doesn't reproduce.
- **CFE is more input-driven than NWM** (correlation 0.56 vs 0.19). NWM's flow changes are much less tied to the
  water input CFE sees. Rewarding CFE for NWM's spike timing (as the flashiness band did, X0.8) can't work
  where the input isn't there.
