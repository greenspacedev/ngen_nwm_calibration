# Run 7: why arid calibration to NWM fails, and what could fix it (2026-11-28, laptop)

Goal: find a path that keeps NWM as the target. Diagnostics (`scripts/diag_arid.py`) plus cheap
Rust-kernel pilots (13-40 s per 3 seeds) and one Python `calibrate.py` pilot for Xinanjiang (the
Rust kernel is Schaake-only). All scored with the distributed C CFE (`eval_run3.py`), held-out
WY2020-21, catchment median KGE vs NWM; Rust and C agree (checked on d025 s1: -1.032 both).

## 1. Mechanism at Susie Ck [E]

| | WY2018-19 (cal) | WY2020-21 (held-out) |
|---|---|---|
| NWM target: surface / bucket share | 37% / 63% | 20% / 80% |
| CFE (run 3 ref): direct runoff / subsurface | 92% / 8% | 96% / 4% |
| KGE components (r, alpha, beta) | 0.32, 1.11, 0.80 | **0.01**, 1.96, 0.85 |
| CFE's 10 biggest days: share of CFE / NWM volume | | 42% / 3% |

- Held-out failure is timing (r ~ 0), not volume. CFE makes one-day spikes on autumn/winter
  storms (e.g. 2020-11-15, 2021-01-13) where NWM's target is ~0.
- NWM's flow there is a smooth spring-melt bucket pulse (Mar-May recharge, summer recession);
  autumn/winter rain gives nothing (Sep 2019 43 mm, Nov 2020 27 mm: no response).
- Schaake infiltration is P·Ic/(P+Ic), so runoff P²/(P+Ic) never reaches zero on dry soil. This
  floor is what makes the spikes.

## 2. Pilots at Susie Ck (3 seeds unless noted)

| Pilot | Cal KGE | Held-out KGE | What it showed |
|---|---|---|---|
| run 3 ref (Schaake) | 0.23 | -0.58 | baseline |
| refkdt range to 30 | 0.24 | -0.57 | refkdt rises (>4 in 80%), split unchanged |
| refkdt pinned 29-30 | 0.20 | -0.52 | split unchanged |
| refkdt pinned 290-300 | 0.21 | -0.39 | calibrator cuts satdk 20x and maxsmc to keep surface runoff; held-out volume 0.52 |
| soil depth 1.0 / 0.5 / 0.25 m (fixed) | 0.28-0.33 | -0.70 / -0.62 / -1.08 | better fit, GW share up (14%), more spikes (smaller Ic, higher Schaake floor) |
| bucket-only target, surface blocked | n/a | n/a | CFE can't fit NWM's bucket: KGE vs qBucket -0.28 cal / -0.39 held-out (-0.16 / -0.34 with --fix-gw-init) |
| Schaake, warm start + 500 its (s1, control) | 0.28 | -0.49 | matched control for the next row |
| **Xinanjiang**, warm start + 500 its (s1, Python) | 0.10 | -0.75 | spikes gone (direct runoff 0%), but held-out volume 0.21: half the catchments run dry |
| Xinanjiang + GW to 1 m, Cgw to 1e-8, warm start from row above (s1) | 0.18 | -0.73 | calibration fit recovers, held-out still dry (basin volume 0.25); cluster daily -0.23 vs Schaake -0.50, basin monthly vs USGS -0.09 vs 0.42 |

The partition is not identified by total-flow KGE: at refkdt 300 CFE produced 64% subsurface
flow in the calibration years at the same KGE (0.21) as 8%.

## 3. Two more arid basins (run 3 ref setup, 3 seeds)

| Basin | Regime | NWM surface / bucket (held-out) | Held-out KGE | r / alpha / beta |
|---|---|---|---|---|
| Susie Ck NV 10321590 | snowmelt, 31% zero days | 20 / 80 | -0.58 | 0.01 / 1.96 / 0.85 |
| Martin Ck NV 10329500 | snowmelt, perennial | 9 / 91 | -0.52 | 0.04 / 2.14 / 0.56 |
| Cave Ck AZ 09512280 | rain-fed, 77% zero days | 95 / 5 | **-0.11** | 0.51 / 0.37 / 0.34 |

- Martin Ck reproduces Susie's failure exactly (storm spikes, r ~ 0, bucket-dominated NWM).
- Cave Ck fails differently: NWM is flashy surface runoff, CFE gets timing (r 0.51) but makes a
  third of NWM's volume in the dry held-out years.
- [H] "Arid" is two classes: snowmelt-arid (NWM bucket-dominated; CFE-Schaake timing failure) and
  rain-fed ephemeral (NWM surface-dominated; volume failure, much milder).

## Reading

- [E] For snowmelt-arid basins, the failure is CFE structure, not the objective, record, or
  donors. Schaake's runoff floor makes spikes NWM doesn't have, and CFE's subsurface can't
  reproduce NWM's bucket memory (wet-year melt carried into dry years).
- [E] Xinanjiang, which per the CFE source is NWM v3.0's own partitioning scheme, removes the spikes.
  What's left is storage memory: CFE's subsurface drains before the dry years.
- [E] A bigger, slower GW reservoir alone doesn't fix it: the calibration window (WY2018-19) never
  asks the model to carry water into a drought, so nothing pushes the fit toward NWM's memory.
- Next [P]: Xinanjiang + a component objective (CFE subsurface vs NWM qBucket, CFE direct vs NWM
  qSfcLatRunoff), which scores the bucket recession directly; and/or a calibration window that
  includes a dry year.

## 4. Component objective and calibration window (afternoon, Susie Ck, held-out WY2020-21)

Component objective (`calibrate.py`: `component_weight`, `share_weight`; both 1.0 here):
1 - sqrt((1 - KGE_total)^2 + (1 - KGE_slow)^2 + e_share^2), KGE_slow = CFE Nash lateral + deep GW
vs NWM qBucket, e_share = |CFE direct-runoff share - NWM surface share|, inside the usual ET band.
Windows on the 10-yr basin (WY2012 spin-up and more): 2-yr WY2018-19, 3-yr WY2017-19, 5-yr WY2015-19
(WY2015 dry, WY2017/2019 wet). Xinanjiang arms: seed 1, warm start from run 3 ref s1, Python.

| Arm | Cal KGE | Held-out catchment KGE | Held-out vol | Cluster daily | Basin monthly vs USGS |
|---|---|---|---|---|---|
| Schaake 2-yr (3 seeds) | 0.21 | **-0.57** | 0.88 | -0.52 | **0.39** |
| Schaake 3-yr (3 seeds) | | -2.11 | | | |
| Schaake 5-yr (3 seeds) | 0.29 | -1.70 | 0.74 | -1.04 | 0.39 |
| Xinanjiang 5-yr | **0.37** | -0.76 | 0.00 | -0.74 | -0.53 |
| Xinanjiang + components 2-yr | -0.32 | -0.64 | 0.09 | -0.36 | -0.04 |
| Xinanjiang + components 5-yr | -0.12 | -0.65 | 0.05 | -0.60 | -0.23 |

Martin Ck NV, Schaake (3 seeds), held-out catchment KGE: 2-yr -0.45, 3-yr -0.46, 5-yr -0.54.

- The component objective does what it's built for in calibration (slow-flow KGE vs qBucket
  ~0.5, where Schaake fit to qBucket alone reached -0.28), but it pushes surface flow to 0%, drops
  calibration volume to 0.39 of NWM, and the drought years still run dry.
- The 5-yr wet+dry window gives Xinanjiang its best calibration fit (0.37) and doesn't help held-out.
  With Schaake a wider window hurts Susie (WY2017 is very wet) and is neutral at Martin.
- Every Xinanjiang arm produces no surface runoff at all, even in wet springs where NWM is 37%
  surface. [H] The Xinanjiang b/x ranges here ([0.01, 1], a judgment call) may be too narrow, and
  in this CFE version surface runoff needs the free-water store above field capacity, which arid
  soils rarely reach.
- [H] Reading: within CFE (Schaake or Xinanjiang, any objective or window tried), per-catchment
  calibration to NWM doesn't reach positive held-out skill in snowmelt-arid basins. Plain Schaake
  on a short recent window stays the best per catchment and at basin scale.
