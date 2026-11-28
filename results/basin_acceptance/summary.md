# Run 6: basin-scale acceptance test at Susie Ck NV (10321590), 2026-11-28, laptop

Question: if arid basins are judged at the gauge rather than per catchment, do our calibrations
pass? Earlier basin scores (runs 2-5) were unrouted catchment sums on WY2020-21 only. Here every
run is rerun with the distributed C CFE, routed by t-route (`scripts/route_run.py`), and scored at
the outlet against USGS daily values in both windows (`scripts/summarize_run6.py`, all numbers in
`scores.csv`). Runs: run 3 ref / clusters / basin / swap and run 5 in-basin donors, 3 seeds each,
and run 5 defaults.

Benchmarks: NWM streamflow at the outlet reach, NWM's own inflow routed by t-route (the routing
ceiling), and the USGS daily climatology WY1993-2016 (day-of-year mean, 15-day smoothed).
USGS daily values came from NWIS dv (`data/usgs/usgs_10321590_daily_cms_1990_2021.csv`). The record
is very variable: annual mean flow 0.02-0.92 m3/s; WY2017 and WY2019 wet, WY2020-21 dry.

## Outlet vs USGS, mean over seeds

| Run | Window (role) | Daily KGE | Monthly KGE | Monthly NSE | Volume | Peak ratio |
|---|---|---|---|---|---|---|
| NWM streamflow | WY2018-19 | **0.40** | **0.35** | **0.58** | 0.57 | 0.90 |
| NWM inflow, t-route | WY2018-19 | 0.40 | 0.35 | 0.58 | 0.57 | 0.93 |
| Climatology | WY2018-19 | 0.09 | 0.20 | 0.29 | 0.57 | 0.17 |
| ref | WY2018-19 (calibration) | 0.12 | -0.01 | 0.10 | 0.44 | 0.99 |
| basin (one set) | WY2018-19 (calibration) | 0.50 | 0.46 | 0.53 | 0.67 | 0.96 |
| swap | WY2018-19 (held-out) | -0.14 | -0.17 | -0.00 | 0.25 | 0.39 |
| NWM streamflow | WY2020-21 | -0.10 | 0.17 | -1.14 | 1.25 | 6.5 |
| Climatology | WY2020-21 | -4.33 | -4.15 | -30.0 | 4.03 | 5.6 |
| ref | WY2020-21 (held-out) | -2.35 | 0.35 | -0.57 | 1.12 | 12.3 |
| clusters | WY2020-21 (held-out) | -2.32 | 0.38 | -0.46 | 1.02 | 15.0 |
| basin (one set) | WY2020-21 (held-out) | -2.11 | 0.42 | -0.28 | 1.02 | 12.4 |
| in-basin donors k5 | WY2020-21 (held-out) | -1.38 | 0.43 | -0.08 | 0.82 | 9.5 |
| swap | WY2020-21 (calibration) | -0.14 | 0.25 | 0.04 | 0.60 | 5.5 |
| defaults | WY2020-21 | -21.7 | -6.01 | -55.0 | 5.56 | 64.6 |

t-route reproduces NWM streamflow from NWM's inflow (identical scores), so routing is not the issue.

## Reading

- **"Beats NWM at basin scale" only holds in the drought.** In WY2020-21 monthly KGE is 0.35-0.43
  vs NWM 0.17. In the wetter WY2018-19, NWM scores 0.40 daily / 0.35 monthly, and per-catchment
  calibrations score 0.12 / -0.01 even on their own calibration years (-0.14 / -0.17 held-out,
  swap). They also lose to plain climatology there (monthly 0.20). The run 2-5 basin-scale result
  came from one dry test period.
- **Daily skill fails on a few storm spikes.** In WY2020-21 the model makes ~2 m3/s one-day spikes
  where USGS and NWM show ~0.01 (e.g. 2020-11-16, 2021-01-14). Dropping the model's 10 largest days
  brings daily KGE to -0.18 vs NWM -0.11. [H] Parameters fit to wet years make fast runoff on dry
  soil in winter storms.
- **Volume swings by year type.** 0.44x USGS in the wet years, 1.1x in the drought.
- **One lumped set per basin is the best at the gauge.** It is the only run that beats NWM at the
  gauge in its calibration years (0.50 / 0.46) and is as good as any held-out (0.42 monthly). It
  was calibrated to the summed NWM target, not USGS, and it is the worst per catchment (run 3/4).
- **Verdict on basin-scale acceptance as it stands: not promising.** A rule like "match or beat NWM
  at the gauge in both windows" fails every per-catchment variant. What it would accept is a
  basin-scale calibration. The next test is to calibrate at basin scale (lumped, or distributed
  with a summed objective) against the gauge, with swapped windows, and check it holds up in both
  wet and dry years.
