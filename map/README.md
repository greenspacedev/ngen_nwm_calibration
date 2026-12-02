# Target-QC map

A static MapLibre page showing how NWM reach inflow is re-cast onto NextGen catchments and where that
goes wrong: NextGen divides coloured by a QC statistic, NextGen flowpaths, NWM reaches (orphans in
red), NHDPlus catchments of the mapped reaches, and the NWM 1 km land and 250 m routing grids (drawn
in the browser from their LCC definition). Click a catchment for its numbers, its NWM reaches and
its 1 km land cells. Findings: `docs/target_qc_findings.md`.

Run locally: `python -m http.server -d map 8765`, open http://127.0.0.1:8765/#gage-03180500.
Local-only URL options: `?stat=sfc_mm&cat=cat-796202&on=routing_250m,nwm_catchments`.

## Data

One folder per region in `data/<region>/` (listed in `data/regions.json`), built by
`scripts/build_map_data.py` from `scripts/qc_crosswalk.py` output (plus optional per-catchment CSVs
via `--extra`, e.g. qc_components / qc_ugdrnoff results). VPU-size bundles (~35-55 MB) are not in
git; rebuild them (commands in the script's docstring).

## Merging into OmniMap (joshcu/datastream_viewer)

Built to drop in:
- Same stack: plain ES modules, no build step, MapLibre GL 6, proj4.
- All QC logic is in `qc/` behind one call, `addQcLayers(map, bundle, ui)`, which adds only
  `qc-`-prefixed sources and layers. `app.js` is just the standalone shell.
- Feature ids match OmniMap's tiles: divides and flowpaths use the N of cat-N / wb-N, NWM reaches the
  COMID, so the same stats could paint OmniMap's `divides` / `flowpaths` / `nwm-flowlines` sources by
  feature-state at CONUS scale.
- `vendor/` exists only so the page runs offline and as a claude.ai artifact; OmniMap loads MapLibre
  from unpkg already.
