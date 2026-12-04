# Target QC: findings (2026-12-02, overnight)

Answers the advisor's questions (email 2026-12-01): where do the comparison values come from, how
are they built, and can we QC them by contributing area and by topological connection?
Labels: [E] evidence (a run or check, with its file), [H] hypothesis, [P] proposal.
Plan and data sources: `docs/target_qc_plan.md`. Map: `map/` (see its README); published as a private artifact https://claude.ai/artifact/6zCKb48hGbQkbmpP5Vb5k7 (Greenbrier + VPU 09).

## 1. How the target is built

- Flow, by ID [E]. Each NextGen flowpath `wb-N` lists the NHDPlus reach IDs (COMIDs) it was built from
  (`network.hf_id`); NWM uses the same COMIDs as `feature_id`. Target for `cat-N` = NWM
  `qSfcLatRunoff + qBucket` summed over those reaches; a reach split between flowpaths is shared by
  length (`scripts/fetch_nwm.py: crosswalk_from`). CONUS: 2.64M NWM reaches mapped to 828k
  catchments (median 2-3 per catchment).
- ET and snow, by area [E]: exact overlap of divide polygons with the 1 km LDASOUT cells.
- In NWM the two inflow terms reach a channel differently [E: NWM/WRF-Hydro design; checked below]:
  `qBucket` comes from the land model's underground runoff (UGDRNOFF) under each NHDPlus catchment;
  `qSfcLatRunoff` is surface water routed over the 250 m terrain grid to whatever channel (or lake)
  cell it reaches first.

## 2. Topology (NWM RouteLink vs the NextGen network)

`scripts/qc_crosswalk.py`; results `results/target_qc/{conus,vpu09,gage-*,sweep}/`.

- CONUS [E, `conus/qc_summary.json`, `conus/by_vpu.csv`, 72 s run]: in 69% of catchments the mapped
  reaches drain exactly into NextGen's downstream flowpath; 95% once confluences moved by one
  flowpath are allowed (27% of catchments: NWM joins a sibling flowpath just before NextGen's nexus).
  1,193 catchments have reaches in two disconnected pieces. Moved confluences don't change an unrouted
  target; they do change where a tributary's flow enters in a routed comparison.
- Orphan NWM reaches [E]: 131,588 of RouteLink's 2.78M reaches (4.7%) belong to no NextGen
  catchment but drain into one. 48k are north of 49N (Canada); big clusters around the Great Lakes
  (VPU 04: 47,887) and the Columbia (VPU 17: 25,384), the Red/Rainy (VPU 09: 13,730) and the Rio
  Grande's Mexican side (VPU 13: 10,631).
- Giant divides [E]: 108 divides over 1,000 km2 hold 530,272 km2 (6.4% of the hydrofabric), up to
  65,026 km2; nearly all are cross-border areas lumped into one divide that maps to 1-4 NWM reaches.
  Share of VPU area in them: VPU 13 38%, VPU 09 24%, VPU 17 13%, VPU 03S 6%, VPU 04 5%, others ~0.
- Sweep basins (45) [E, `sweep_summary.csv`]: 78-98% topology OK (loose); orphans small. Topology
  doesn't explain which basins have flagged targets (Spearman -0.01).

## 3. Contributing area

- NextGen divide area vs the NHDPlus area of its mapped COMIDs (reference fabric v2.2) [E]: equal to
  within 0.5% for 90% of catchments at Greenbrier, VPU 09 and all of CONUS (CONUS: 12,855 of 828k =
  1.6% outside 0.8-1.25, `conus/qc_summary.json`); 312 of 11,134 outside 0.8-1.25 in
  VPU 09, flagged about as often as the rest (32% vs 28%). The test is weak by construction: the
  reference fabric gives the cross-border COMIDs the same lumped polygons NextGen has, so the giant
  divides pass it. NWM itself drains that land through separate (orphan) reaches.
- The real area test is against what NWM's land model puts on the ground [E, Greenbrier,
  `gage-03180500/bucket_check.csv`]: UGDRNOFF off the 1 km grid per catchment vs the qBucket its
  target holds: ratio median 0.93 (0.71-1.14), basin 170 vs 181 mm/yr. The ID mapping hands each
  catchment the bucket water its land makes.
- The surface part is where the re-casting goes wrong [E, same file]: qSfcLatRunoff per catchment
  ranges 0-4,630 mm/yr against ~1,200 mm/yr of precipitation (basin 594 mm/yr). The outlet catchment
  (cat-796202) collects 4,630 mm/yr; neighbours get ~0. This is NWM's 250 m terrain routing, as
  suspected on 2026-11-25, now shown per catchment.
- VPU 09 [E, `vpu09/target_components.csv`, `vpu09/ugdrnoff.csv`]: the bucket part matches the grid
  in flagged and unflagged catchments alike (ratio median 0.93; outside 0.5-2 in 182 of 10,481;
  VPU 58.9 vs 64.9 mm/yr). The ~7% shortfall is the same at Greenbrier (0.93) [H: water cells or
  bucket storage, unchecked].
  - Flagged too low (1,936): the land itself is low-yield in NWM: 1,416 also have grid UGDRNOFF
    below a third of the VPU median (flagged median 12 vs 49 mm/yr). Only 50 lose bucket water in the
    mapping. So most of VPU 09's runoff flags mark real NWM prairie hydrology, not a bad crosswalk.
  - Flagged too high (1,237): their target is 88% surface inflow (unflagged 26%) with a normal bucket
    part: surface runoff piled onto them by the terrain routing (723 exceed 3x the median on the
    surface part alone).
  - Held-out KGE (calibrated): unflagged 0.32 (normal yield) / 0.15 (low yield); flagged 0.08 /
    -2.76. VPU 09's low score is mostly low-yield hydrology (cf. classify_v2's low-yield class),
    not the crosswalk.
- Mechanism of the surface pile-up [E, VPU 09 reaches with NHDPlus areas]: per reach, surface
  inflow tracks stream order, not area: median surface depth 2.1 mm/yr on first-order reaches vs
  51 on fourth-order; 32% of reaches get ~no surface inflow; reaches of order >= 4 get 24% of the
  surface flux from 15% of the area. Bucket depth is even across orders (26-47 mm/yr). Spearman of
  flux with own area: bucket 0.60, surface 0.27. [H] Small headwater reaches have few or no
  channel cells on the 250 m routing grid, so their surface water runs overland to a bigger channel
  downstream; check with Fulldom_hires CHANNELGRID/LINKID.

## 4. Water along the network (accumulation)

`scripts/qc_accumulate.py`: accumulate targets down the NextGen network and compare with NWM's mean
streamflow at the outlet reach (5 years, so storage is small).

- VPU 09 [E, `vpu09/qc_accumulate.csv`]: median ratio 0.95; 698 of 1,636 flowpaths with Q > 1 m3/s
  outside 0.9-1.1. Split into causes:
  - Orphans [E]: 514 of the 614 flowpaths missing > 10% have orphan reaches upstream. The orphan
    reaches carry 103.6 m3/s = 21.6% of VPU 09's mapped inflow (`vpu09/orphan_means.csv`).
  - Lakes [E]: the other ~100 sit below NWM lakes (98% vs 34% for healthy flowpaths). Lake inflow in
    LAKEOUT equals the streamflow entering (582.4 vs 582.1 m3/s over 305 lakes), but outflow is
    61 m3/s higher. Lake levels moved only cm over the 5 years, so it isn't storage; lake-reach
    lateral inflow covers < half and doesn't correlate (r 0.19).
    [H] Surface water routed over the 250 m grid straight into lake cells, which shows up in neither
    LAKEOUT inflow nor any reach's qSfcLatRunoff. If so, catchments around lakes get targets that
    are too dry, which would also explain VPU 06's mainstem/reservoir catchments with almost no
    local inflow. Testing it needs Fulldom_hires (LAKEGRID, CHANNELGRID).
  - VPU 06 check of the lake idea [E, `runs/vpu06_mac/catchments.csv` + RouteLink]: of the 695
    catchments with runoff/P < 0.10, 36% have a lake reach (30% mostly lake reaches) vs 13% (6%) of
    the rest; their area ratio is 1.000 like everyone else's. So lakes explain about a third; the
    rest are big mainstem reaches with ~no local inflow [H: same stream-order effect as VPU 09,
    where order 6-7 reaches get 3-7 mm/yr of surface inflow].
  - Moved confluences [E]: 171 flowpaths disagree by > 10% because NextGen joins a river one
    flowpath later than NWM (e.g. wb-1497808 carries 5 m3/s in NWM but is a headwater in NextGen);
    no effect on targets.
- Orphan fix [E, `vpu09/orphan_fix/`]: adding each orphan reach to the catchment whose divide
  contains it gives the three giant border divides 49-117 mm/yr (from ~0; VPU median 80) and moves
  the 25th-percentile accumulation ratio from 0.70 to 0.85 (outside 0.9-1.1: 698 -> 592).

## 5. What it means for the calibration

- [E] The ID mapping itself is sound for the bucket part and for area. The two real problems are
  (a) NWM water with no NextGen home (orphans, giant cross-border divides; regional, predictable per
  VPU from `conus/by_vpu.csv`) and (b) NWM's surface runoff landing on reaches by terrain routing
  rather than by catchment, which makes per-catchment surface targets noisy.
- [P] Orphans: add orphan reaches to the catchment whose divide contains them (tested above), and
  give the giant divides their own class (excluded or calibrated to the absorbed target).
- [P] Surface part: calibrate qBucket per catchment and qSfcLatRunoff over small upstream clusters
  (option a from run 3), or redistribute the surface part by area within a cluster (option b).
  The bucket/grid check gives a per-catchment test of which catchments need it.
- [P] Pick VPUs for the next runs with `conus/by_vpu.csv`: VPUs 13, 09, 17, 04 need the orphan
  fix first.

## 6. NWM loses ~5% of its land runoff between grid and channel (map projection)

- Code [E, wrf_hydro_nwm_public@ca0beb5]: on a projected grid (NWM v3.0 CONUS: `DXRT = 250.0`,
  `UDMP_OPT = 1`), `get_dxdy_mp` (`src/Routing/module_HYDRO_utils.F90`) gives every land and routing
  cell its nominal area dx*dy. The bucket inflow (`module_GW_baseflow.F90`) and the channel inflow are
  depth x that nominal area. The NWM grid is Lambert conformal on a sphere (standard parallels 30/60N);
  a "1 km" cell covers 1/k^2 km^2 of ground, k the map scale factor. So the volume NWM puts in its
  buckets and channels is k^2 times the water its land model makes: k^2 = 1.01 at 28N, 0.95 at 38N,
  0.93 at 45N. Area-weighted over CONUS (RouteLink lat/lon x NHDPlus area): 0.952, a 4.8% loss.
- Greenbrier [E, GWOUT zarr]: bucket inflow 171.0 mm/yr vs land-grid UGDRNOFF 181.1 mm/yr: 0.944;
  k^2 there 0.946. Not storage: bucket depth rose 6 mm over the 5 years; mean inflow = outflow.
- Sweep basins, all 45 [E, `sweep_components/k2_test.txt`, `per_basin.csv`]: basin-total bucket/grid
  ratio 0.87-1.22, median 0.95; divided by k^2 it centres on 1.00 (mean 1.003): 33 of 45 basins
  within 2% of k^2, vs 4 of 45 within 2% of 1. Southern Texas (k^2 ~1.00) shows 1.006/1.006; the
  northern tier (k^2 0.933) 0.99-1.00. Outliers: Florida 02312200 (0.947 vs k^2 1.014; flat wetland)
  and Kansas 07145700 (0.873) below; four small dry/snowy Great Basin and Wyoming basins above
  (09306242 1.22, 10172700 1.05, 10023000 1.02, 09210500 0.99 vs 0.94) [H: deep percolation or snow
  over cells outside the bucket weights; not checked].
- Budget [E, 45 basins]: the predicted P - ET - Q residual (Q/P)(1/k^2 - 1) tracks the observed one
  (Spearman 0.76; mean 1.9% vs 1.5% of P): most of NWM's basin-wide budget gap (2026-11-25) is this
  area loss.
- Calibration test [E, all 45 basins, paired runs `k2test-{nwm,k2}-<gage>` on the Mac, default
  method, 1 seed; `k2_calibration/pairs.json`]: with k^2-corrected targets the calibrated outlet
  volume moves from 0.921 to 0.956 of USGS (held-out median; closer to 1 in 30 of 44 basins with
  usable USGS; NWM itself 1.007). Fit unchanged: catchment KGE vs own targets median difference
  0.000 (better in 22 of 45); USGS daily KGE 0.431 -> 0.467 but better in only 23 of 44 (noise);
  ET/NWM 0.974 -> 0.938 (closer in 21). So the correction fixes volume, not fit, and does not remove
  the ET-vs-flow tension at Greenbrier (ET 1.3x either way).
- For reference, same runs: held-out USGS daily KGE uncalibrated -0.05, calibrated 0.43, NWM 0.57
  (calibration beats NWM in 12 of 44, within 0.05 in 20); arid and plains basins pull the median down.
- What it means:
  - Our flow targets are NWM volume over the true (Albers) catchment area, so they are ~5% short of
    the water NWM's own land model (and its ET and SWE targets) imply. A calibration that matches NWM
    flow and NWM ET at once has to hide that 5%; part of the ET-vs-flow trade-off [H].
  - [P] Option: divide flow targets by k^2 at the catchment centroid (exact, cheap) to get
    land-consistent targets; or keep them as NWM flow, if the goal is to emulate NWM's streamflow.
    Will/advisor call. Either way, say it in the brief: NWM's lateral inflow under-counts its own
    land runoff by 0-7% depending on latitude.


## 7. q_lateral in the retrospective zarr is too coarse to use

- [E, zarr encodings] NWM retrospective v3.0 CHRTOUT zarr stores `q_lateral` as int32 with scale
  0.1 m3/s (and `streamflow` 0.01 m3/s), but `qSfcLatRunoff` and `qBucket` at 1e-5 m3/s.
- [E, VPU 09, 40,313 non-lake reaches with orphans] sum of q_lateral 424.5 vs qSfcLatRunoff + qBucket
  548.2 m3/s (0.77); per reach median 0.26 with many exact zeros; the gap shrinks with stream order
  (0.74 on first-order reaches, 0.83 on fourth) as expected from rounding small values.
- Our targets use qSfcLatRunoff + qBucket (chosen on 2026-11 because q_lateral didn't close the
  outlet balance, `compare_nwm.py`); this is the reason. Anyone pulling NWM lateral inflow from the
  retrospective zarr for small reaches (NGIAB tools, other calibration efforts) should do the same.
  Hourly streamflow on small headwater reaches is also quantised to 0.01 m3/s.

## 8. Orphan inflow across CONUS

- [E, `conus/orphan_inflow_by_vpu.csv`, q_lateral, so a lower bound per section 7] 4,114 m3/s of NWM
  lateral inflow enters orphan reaches. Almost all in VPU 04 Great Lakes (2,192 m3/s, 218 mm/yr over
  the VPU's NextGen area) and VPU 17 Columbia (1,569, 63 mm/yr); then 01 (142), 13 (133), 09 (56;
  103.6 with qSfc+qBucket). Elsewhere ~0. The orphan fix matters for 5 VPUs, mostly where NextGen
  stops at the border but NWM's network does not.

## 9. Calibration absorbs bad surface targets by distorting soil parameters

- [E, 45 sweep basins, 1,955 catchments; best_params of runs `sweep-<gage>` x
  `sweep_components/per_catchment.csv`] Held-out KGE barely depends on surface pile-up (catchment
  Spearman 0.02 with surface share, 0.15 with surface depth relative to the basin median), so the
  calibration fits even physically wrong targets. It does so with parameters at their range limits:
  share of parameters within 2% of a bound is 26% where the catchment gets < 0.1x the basin's median
  surface inflow, 21% at 0.1-0.5x, 16% at 0.5-2x, 13% at 2-5x, 19% above 5x.
- Signature where surface water was routed away (< 0.1x): maxsmc at its maximum 35% (vs 7% for
  0.5-2x), satdk at its maximum 21% (5%), wltsmc at its minimum 36% (6%): soils made to swallow all
  rain so no surface runoff forms. Where surface water piles up (> 5x): maxsmc at max 18%, b at max
  12%.
- What it means: per-catchment KGE against NWM is not a sufficient quality signal; parameters from
  starved or piled-up catchments are target artefacts, not soil properties, and would mislead
  regionalization or a CONUS parameter map. [P] Flag them (surface depth vs basin median from
  `qc_components.py`, cheap) and exclude them from parameter transfer, or calibrate the surface part
  on clusters (option a).

## 10. Orphan coverage across CONUS (D1.4 check)

`scripts/orphan_coverage.py`; results `results/target_qc/conus/orphan_coverage/` (summary.txt, by_vpu.csv,
orphan_homes_summary.csv). Water = NWM mean qSfcLatRunoff + qBucket, 4,764 m3/s over all orphans.

- [E] Every orphan has a home in the CONUS homes table (`ngencal/data/orphan_homes.csv.gz`), and every home
  is a real divide. 87,598 orphans (50.7% of the water) sit inside a divide; 43,990 (49.3%) sit outside every
  divide and were homed by the flowpath they drain into.
- [E] Inside homes are sound: 365 catchments receive water, absorbed depth median 129 mm/yr, p99 1,083, max
  1,734. The biggest is the upper Columbia's border divide (cat-3024574, 54,881 km2, 727 mm/yr). Water
  enters NextGen at the home or below it for 99% of the water; 1.2% has home and entry on separate paths
  (VPU 17, 04), 0.1% enters above the home.
- [E] The drains-into fallback is not: 2,345 m3/s of it is VPU 04, Canada's Great Lakes drainage, which
  RouteLink routes through the lakes into the connecting channels. It would land on four tiny lake-outlet
  catchments: cat-653294 (St. Clair at Port Huron, 8.5 km2, 3.5M mm/yr), cat-660158 (St. Marys, 39.8 km2),
  cat-677996 (St. Lawrence at Lake Ontario, 42.5 km2) and cat-670032 (Niagara at Buffalo, 8.2 km2).
- Decision D1.4 (2026-12-02): absorb inside homes only (`absorb_orphans.apply` filters `how == inside`).
  The Great Lakes water is real NWM inflow with no NextGen land: a boundary inflow for routed comparisons,
  not a calibration target. VPU 09's earlier test was 100% inside homes, so its result stands.
- [E] 46% of all orphan water lands in giant divides (> 1,000 km2; VPU 17 98%, VPU 13 96%, VPU 09 87%):
  D1.5 makes them their own class (`giant` in `ngencal classify`, `giant` column in target_check.csv,
  reported apart in `scripts/scorecard.py`).

