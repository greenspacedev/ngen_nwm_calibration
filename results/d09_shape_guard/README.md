# D0.9 shape guard in the scorecard: regression on the X2.9 arms

`scorecard.py baseflow` now reports two hydrograph-shape metrics on event hours (X0.7 mask) next to nMAE,
and the D0.9 guard:

- **flash**: std of hour-to-hour changes of sim over consecutive event-hour pairs / the same for NWM
  (1 = as flashy as NWM, < 1 smoother). NaN with 10 or fewer pairs.
- **big**: Σ sim / Σ NWM over the top-quartile storms by NWM volume (storm = run of ≥ 12 event hours).
  NaN with fewer than 8 storms.
- **D0.9 guard**: FAIL when an arm's basin-median flash change vs the reference is below −0.10, overall
  and per class.

Same arithmetic as `scripts/experiments/X2.10/analyze.py` (`shape_metrics()` in `scripts/scorecard.py`).

## Result (`compare.md`)

On S, Sb, X (2,574 QA-passing catchment-arms, held-out WY2020–21), flash and big are bit-identical
per catchment to analyze.py (max |diff| = 0, NaN in the same catchments). Medians and paired point
estimates match `results/x29_xinanjiang/tables.md`: flash S 0.660, X 0.171; big S 0.747, X 0.740;
X − S flash −0.378, big −0.009. Guard: X FAIL (all basins and every class), Sb PASS.

Two differences from tables.md, both by design of the scorecard:

- **CIs** differ slightly (X − S flash: scorecard [−0.960, −0.220], analyze [−1.049, −0.220]).
  analyze.py draws all its bootstraps from one shared `default_rng(0)` stream, so a CI depends on
  how many were computed before it; the scorecard's `basin_paired()` starts a fresh `default_rng(0)` per
  metric (2,000 resamples, same basin-block method). Point estimates are unaffected.
- **Classes**: the scorecard relabels 10329500 as `arid-like` (`GROUP_OVERRIDE`); analyze.py keeps it
  in `mixed snow/rain`. Per-class tables differ for those two classes only.

## Files

- `baseflow_tables.md`, `baseflow.json`, `basin_longest.csv`: the card (`scorecard.py baseflow`).
- `per_catchment_shape.csv.gz`: per-catchment flash / big / storm counts (subset of the card's
  `per_catchment_baseflow.csv`, which is 2.4 MB and not kept; 6 significant digits).
- `compare.py`, `compare.md`: the regression check.

## Reproduce

```
uv run --no-project --python 3.12 --with pandas --with numpy python scripts/scorecard.py baseflow \
   <x29scored> --masks <workspace>/agents/runs/x07-baseflow-scorecard/scratch/masks44/b080_t090 \
   --ref S --arm X --out <out>
uv run --no-project --python 3.12 --with pandas --with numpy python results/d09_shape_guard/compare.py \
   <out> results/x29_xinanjiang/per_catchment.csv.gz
uv run --with pytest pytest tests
```
