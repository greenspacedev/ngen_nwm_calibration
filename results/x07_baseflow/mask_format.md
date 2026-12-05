# Base-flow masks (X0.7, for X3.17)

Made by `scripts/baseflow_flags.py make` (Eckhardt 2005 filter on the bundle's NWM target, BFImax 0.8,
threshold 0.9, recession constant = 0.9 quantile of recession-segment rates, first 24 h of each
segment skipped, segments >= 72 h).

Per basin folder `<gage>/`:

- `baseflow_mask.u8`: uint8 `[catchment][step]`, catchments in the bundle's order (`catchments` in the header),
  `n_steps` = the bundle's; step k is the hour starting `bundle_start_time` + k h, the same indexing as the
  bundle's series (`cfe-calib` window steps k0..k1). 1 = base-flow dominant, 0 = not, 255 = no target value.
- `basin_mask.u8`: uint8 `[step]`, the same for the basin-sum target.
- `baseflow_mask.json`: header (`format` = "baseflow-mask-1", `source`, `catchments`, `n_steps`,
  `bundle_start_time`, `windows` as inclusive step ranges, per-catchment `a`, `bfi`, `share_flagged`, and
  `basin.longest`: the longest contiguous base-flow-dominant period per window on the basin-sum target).

Read: `np.fromfile(d / "baseflow_mask.u8", np.uint8).reshape(len(h["catchments"]), h["n_steps"])`.

Replacing the filter with external 0/1 flags (e.g. Gus's group): `baseflow_flags.py import --csv flags.csv
--run <run folder with bundle/> --out <dir>` writes the same three files with `source` = "import"; steps
without a flag get 255.
