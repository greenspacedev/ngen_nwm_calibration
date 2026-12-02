# Target QC and maps: plan (started 2026-12-02)

Advisor's ask (email, 2026-12-01, replying to the brief): NextGen catchments are not 1:1 with NWM
inflow points. Show how the comparison values are re-cast, QC them by contributing area and by
topology, and make maps (NWM 1 km land grid, 250 m terrain grid, NWM channels, NextGen divides +
flowpaths, with statistics), in the style of Josh's OmniMap.

Test cases: VPU 09 (worst, 28% fail runoff-ratio QA, 38% fail budget; held-out 0.30), VPU 06
(0.775; 695 mainstem/reservoir catchments with ~no NWM local inflow), Greenbrier 03180500
(budget failures blamed on NWM 250 m terrain routing, checked only there).

## How targets are built today (answer to "where is it coming from")

- Flow: by ID only. `network.hf_id` on each flowpath `wb-X` = NHDPlus COMID = NWM feature_id.
  Target for `cat-X` = sum of `qSfcLatRunoff + qBucket` over the NWM reaches that point to it
  (VPU 09: median 2, max 61). An NWM reach split across flowpaths is shared by flowpath length
  (495 of 29,132 rows in VPU 09). Code: `crosswalk_from()` in scripts/fetch_nwm.py, reused by
  scripts/fetch_nwm_vpu.py.
- Land (ET, SWE): by area. Exact overlap of divide polygons with 1 km LDASOUT cells
  (`grid_weights` in scripts/fetch_nwm_land.py).
- QC today is symptom-only: runoff depth 1/3x-3x basin median, runoff <= P (check_targets in
  fetch_nwm.py); water budget P - ET - Q within 0.10 of the basin's (check_budget.py).
  No area or topology check except a one-off at Greenbrier (2026-11-25, NHDPlus polygons
  from USGS WFS matched divides within 1%).

## QC tests

1. Area, per catchment: NextGen divide `areasqkm` / sum of NHDPlus catchment `AreaSqKM` over
   its mapped COMIDs (weighted like the flow target).
2. Area, accumulated: NextGen `tot_drainage_areasqkm` at each flowpath outlet vs NHDPlus
   `TotDASqKM` at the outlet COMID.
3. Topology: with RouteLink `to`, each catchment's COMIDs should form one connected chain that
   drains into the COMIDs of the downstream NextGen flowpath. Count breaks per VPU, by type.
4. End-to-end: route the re-cast NWM inflow on the NextGen network (scripts/route_nwm_inflow.py)
   vs NWM streamflow at outlets -> a routing-ceiling map.
5. Cross-tab 1-4 against the existing flags: does a mismatch in area or connections explain the
   VPU 09 / VPU 06 flags, or is it the 250 m routing / prairie hydrology?

## Data (prep done 2026-12-01 night)

- runs/vpu09_mac/: VPU 09 results; region/ = crosswalk.csv, divides.csv, flow_reaches.nc,
  land_weights.csv, missing_reaches.csv; config/ = the VPU 09 gpkg. NWM flow/land zarrs stay
  on the Mac (~/cal/vpu/data/nwm/vpu09_WY2017-2021, 3.8 GB) for map statistics.
- runs/vpu06_mac/: VPU 06 results (pulled 2026-12-01).
- data/reference/22_reference.tar.gz: hydrofabric v2.2 reference fabric (NHDPlus-based;
  expected to hold COMID areas / TotDA, not yet checked) from s3://communityhydrofabric.
- data/reference/rtout_201801010000.nc: one NWM retro RTOUT file; its x/y give the 250 m
  terrain-routing grid (LCC). If it lacks a full grid definition, NWM v3.0 Fulldom_hires from the
  NCO parm tarball is the fallback (location not confirmed).
- RouteLink: not downloaded yet. Candidates: the NWM v3.0 parm files, or the RouteLink
  attributes in Josh's nwm flowline tiles (below).

## Map tool design (ours, built to merge into OmniMap)

Will's call: our own simple tool, designed so it can drop into joshcu/datastream_viewer.
OmniMap facts (checked 2026-12-01): vanilla ES modules, no build step; MapLibre GL v6 + pmtiles
+ d3 from CDN; layers painted by `feature-state` keyed on integer feature ids.

- Use the same tile sources and source ids as OmniMap, so our layers sit on the same features:
  `divides` and `flowpaths` = communityhydrofabric map/only_geometry/upstream_index/*.pmtiles
  (id = the N in cat-N / wb-N), `nwm-flowlines` = map/pmtiles/nwm/flowpaths_attrs.pmtiles
  (RouteLink v3.1.6, id = COMID, MLT encoding, attributes from z7).
- Our code in one folder (`qc/`) with one entry point, e.g. `addQcLayers(map, stats)`, plus one
  panel. Stats as a static file per region keyed by integer id per layer set (divide /
  flowpath / NWM reach). Merging = copy qc/ into OmniMap's src/ and add a panel button.
- New layers we add: NWM 1 km LDAS cells and 250 m routing cells (GeoJSON at basin scale;
  tiles or raster only if VPU-scale is needed), and the crosswalk links (catchment -> COMIDs).
- Stats to colour by: area ratio, topology breaks, runoff/P, budget residual, held-out KGE,
  QA flag. Click a catchment: its COMIDs highlighted, numbers in a panel.
- Order: Greenbrier basin first (all layers incl. 250 m), then VPU 09 catchment level.
