// ====================================================================
// Colour scales for each QC stat: one MapLibre expression for the divide
// fill and the legend rows that describe it. Palettes are ColorBrewer
// PuOr / RdBu / YlGnBu (colour-vision safe); grey = no value.
// ====================================================================

const NA = "#c8c8c8";
const RATIO = [[0.5, "#b35806"], [0.8, "#f1a340"], [1, "#f7f7f7"], [1.25, "#998ec3"], [2, "#542788"]];

export const SCALES = {
  area_ratio: { kind: "ratio", stops: RATIO,
    note: "NextGen divide area / NHDPlus area of the NWM reaches mapped to it. 1 = same area; orange = NextGen smaller (target too wet), purple = NextGen larger (target too dry)." },
  tot_da_ratio: { kind: "ratio", stops: RATIO,
    note: "NextGen total drainage area / NHDPlus total drainage area at the mapped outlet reach." },
  kge_valid: { kind: "interp", stops: [[-0.41, "#b2182b"], [0, "#ef8a62"], [0.5, "#d1e5f0"], [0.75, "#67a9cf"], [1, "#2166ac"]],
    note: "Held-out KGE of calibrated CFE vs the NWM target. -0.41 = no better than the mean flow." },
  kge_valid_base: { kind: "interp", stops: [[-0.41, "#b2182b"], [0, "#ef8a62"], [0.5, "#d1e5f0"], [0.75, "#67a9cf"], [1, "#2166ac"]] },
  runoff_ratio: { kind: "interp", stops: [[0, "#ffffcc"], [0.1, "#a1dab4"], [0.25, "#41b6c4"], [0.45, "#2c7fb8"], [0.7, "#253494"]],
    note: "NWM target runoff / AORC precipitation, whole record." },
  budget_resid_frac: { kind: "interp", stops: [[-0.5, "#b2182b"], [-0.15, "#ef8a62"], [0, "#f7f7f7"], [0.15, "#67a9cf"], [0.5, "#2166ac"]],
    note: "(P - ET - Q) / P from NWM. Red = NWM's target has more water than falls on the catchment; blue = water missing." },
  flag: { kind: "cat", cats: [[0, "#d9d9d9", "passes"], [1, "#d7191c", "flagged"]] },
  flag_budget: { kind: "cat", cats: [[0, "#d9d9d9", "passes"], [1, "#d7191c", "flagged"]] },
  n_comids: { kind: "interp", stops: [[1, "#ffffcc"], [3, "#a1dab4"], [6, "#41b6c4"], [12, "#2c7fb8"], [30, "#253494"]] },
  n_orphan_in: { kind: "step", stops: [[0, "#e5e5e5"], [1, "#fdae61"], [10, "#f46d43"], [100, "#a50026"]],
    note: "NWM reaches mapped to no NextGen catchment that drain into this one. Their inflow is in NWM but in no target." },
  exit_to: { kind: "exit" },
  sfc_mm: { kind: "interp", stops: [[0, "#ffffcc"], [100, "#a1dab4"], [400, "#41b6c4"], [1000, "#2c7fb8"], [3000, "#253494"]],
    note: "NWM surface inflow (qSfcLatRunoff) the crosswalk gives each catchment. NWM routes surface runoff over its 250 m grid to channel cells, so it can pile up on some reaches and skip others." },
  bkt_mm: { kind: "interp", stops: [[0, "#ffffcc"], [50, "#a1dab4"], [150, "#41b6c4"], [300, "#2c7fb8"], [600, "#253494"]] },
  ugdrnoff_mm_yr: { kind: "interp", stops: [[0, "#ffffcc"], [50, "#a1dab4"], [150, "#41b6c4"], [300, "#2c7fb8"], [600, "#253494"]] },
  bucket_ratio: { kind: "ratio", stops: RATIO,
    note: "qBucket in the target / NWM underground runoff over the catchment's own area (1 km grid). 1 = the ID mapping hands the catchment the water its land makes." },
  bucket_ratio_k2: { kind: "ratio", stops: RATIO,
    note: "Bucket / grid ratio divided by k², NWM's map-projection area factor (WRF-Hydro counts each Lambert cell as exactly 1 km², so its buckets get k² of the land's water: 0.93 at 45°N, 1.0 at 30°N). 1 = fully explained." },
  k2: { kind: "ratio", stops: RATIO,
    note: "k²: the share of the land model's runoff volume NWM passes to its buckets and channels at this latitude (Lambert conformal grid, cells counted as their nominal area)." },
};

const value = (k) => ["to-number", ["get", k]];
const present = (k) => ["all", ["has", k], ["!=", ["get", k], null]];

export function colorExpr(key, meta) {
  const s = SCALES[key];
  if (!s) return NA;
  let e;
  if (s.kind === "ratio") {
    // log scale so 0.5 and 2 sit the same distance from 1
    e = ["interpolate", ["linear"], ["ln", ["max", 0.01, value(key)]], ...s.stops.flatMap(([v, c]) => [Math.log(v), c])];
  } else if (s.kind === "interp") {
    e = ["interpolate", ["linear"], value(key), ...s.stops.flat()];
  } else if (s.kind === "step") {
    e = ["step", value(key), s.stops[0][1], ...s.stops.slice(1).flat()];
  } else if (s.kind === "cat") {
    e = ["match", value(key), ...s.cats.flatMap(([v, c]) => [v, c]), NA];
  } else if (s.kind === "exit") {
    const g = ["get", key];
    e = ["case",
      ["==", g, "ds"], "#d9d9d9",
      ["==", g, "converge1"], "#9ecae1",
      ["==", ["slice", g, 0, 8], "converge"], ["case", ["in", ";", g], "#fdae61", "#3182bd"],
      ["in", "other", g], "#d7191c",
      ["in", "unmapped", g], "#d7191c",
      ["in", ";", g], "#fdae61",
      "#a50026"];
  }
  return ["case", present(key), e, NA];
}

export function legendItems(key) {
  const s = SCALES[key];
  if (!s) return [];
  const na = [NA, "no value"];
  if (s.kind === "ratio") return [...s.stops.map(([v, c]) => [c, v === 1 ? "1 (match)" : `${v}`]), na];
  if (s.kind === "interp") return [...s.stops.map(([v, c]) => [c, `${v}`]), na];
  if (s.kind === "step") return [...s.stops.map(([v, c], i) => [c, i === s.stops.length - 1 ? `${v}+` : `${v}${s.stops[i + 1][0] - 1 > v ? `-${s.stops[i + 1][0] - 1}` : ""}`]), na];
  if (s.kind === "cat") return [...s.cats.map(([, c, l]) => [c, l]), na];
  if (s.kind === "exit") return [
    ["#d9d9d9", "drains into NextGen's downstream flowpath"],
    ["#9ecae1", "joins a sibling first (confluence moved)"],
    ["#3182bd", "joins NextGen's path 2+ flowpaths down"],
    ["#fdae61", "several exits (reaches split two ways)"],
    ["#d7191c", "drains somewhere NextGen doesn't"],
    na];
  return [];
}
