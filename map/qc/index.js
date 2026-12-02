// ====================================================================
// Target-QC layers: how NWM's reach inflow is re-cast onto NextGen
// catchments, and where that mapping looks wrong.
//
// One entry point, addQcLayers(map, bundle, ui). It owns its sources and
// layers (all prefixed "qc-") and draws nothing outside them, so it can sit
// in another MapLibre app. Feature ids match OmniMap's tiles: divides and
// flowpaths use the N of cat-N / wb-N, NWM reaches use the COMID, so the
// same stats could paint OmniMap's own sources by feature-state.
//
// bundle = { meta, divides, flowpaths, nwm_reaches?, nwm_catchments?, land_cells? }
// (map/data/<region>/, built by scripts/build_map_data.py)
// ====================================================================
import { gridLines, cellPolygons } from "./grids.js";
import { SCALES, colorExpr, legendItems } from "./scales.js";

const EMPTY = { type: "FeatureCollection", features: [] };
const GRID_ZOOM = { land_1km: 9, routing_250m: 11 }; // lines appear from these zooms

export function addQcLayers(map, bundle, ui) {
  const { meta } = bundle;
  const has = (k) => (bundle[k] && bundle[k].features?.length) || (bundle.lazy && k in bundle.lazy);

  map.addSource("qc-divides", { type: "geojson", data: bundle.divides });
  map.addSource("qc-flowpaths", { type: "geojson", data: bundle.flowpaths });
  map.addSource("qc-nwm-reaches", { type: "geojson", data: has("nwm_reaches") ? bundle.nwm_reaches : EMPTY });
  map.addSource("qc-nwm-catchments", { type: "geojson", data: bundle.nwm_catchments || EMPTY });
  map.addSource("qc-grid-land_1km", { type: "geojson", data: EMPTY });
  map.addSource("qc-grid-routing_250m", { type: "geojson", data: EMPTY });
  map.addSource("qc-sel-cells", { type: "geojson", data: EMPTY });

  map.addLayer({ id: "qc-divides-fill", type: "fill", source: "qc-divides",
    paint: { "fill-color": "#999", "fill-opacity": 0.62 } });
  map.addLayer({ id: "qc-nwm-catchments-line", type: "line", source: "qc-nwm-catchments",
    layout: { visibility: "none" },
    paint: { "line-color": "#5b2a86", "line-width": 1, "line-dasharray": [2, 2] } });
  map.addLayer({ id: "qc-grid-land_1km", type: "line", source: "qc-grid-land_1km",
    paint: { "line-color": "#202020", "line-width": 0.7, "line-opacity": 0.55 } });
  map.addLayer({ id: "qc-grid-routing_250m", type: "line", source: "qc-grid-routing_250m",
    layout: { visibility: "none" },
    paint: { "line-color": "#202020", "line-width": 0.4, "line-opacity": 0.35 } });
  map.addLayer({ id: "qc-sel-cells", type: "fill", source: "qc-sel-cells",
    paint: { "fill-color": "#f2c400", "fill-opacity": ["interpolate", ["linear"], ["get", "v"], 0, 0.1, 0.25, 0.55] ,
      "fill-outline-color": "#7a6300" } });
  map.addLayer({ id: "qc-divides-line", type: "line", source: "qc-divides",
    paint: { "line-color": "#ffffff", "line-width": ["interpolate", ["linear"], ["zoom"], 7, 0.3, 12, 1.4] } });
  map.addLayer({ id: "qc-flowpaths", type: "line", source: "qc-flowpaths",
    paint: { "line-color": "#0a3d91", "line-width": ["interpolate", ["linear"], ["zoom"], 7, 0.8, 13, 3] } });
  map.addLayer({ id: "qc-nwm-reaches", type: "line", source: "qc-nwm-reaches",
    paint: {
      "line-color": ["case", ["==", ["get", "orphan"], 1], "#d7191c", "#18a0d8"],
      "line-width": ["interpolate", ["linear"], ["zoom"], 7, 0.6, 13, 2.2],
      "line-dasharray": [1.5, 1],
    } });
  map.addLayer({ id: "qc-nwm-points", type: "circle", source: "qc-nwm-reaches", filter: ["==", ["geometry-type"], "Point"],
    paint: { "circle-radius": ["interpolate", ["linear"], ["zoom"], 5, 1.2, 12, 4],
      "circle-color": ["case", ["==", ["get", "orphan"], 1], "#d7191c", "#18a0d8"], "circle-opacity": 0.8 } });
  map.addLayer({ id: "qc-sel-reaches", type: "line", source: "qc-nwm-reaches", filter: ["==", ["get", "wb_id"], "-"],
    paint: { "line-color": "#f2c400", "line-width": 5, "line-opacity": 0.9 } });
  map.addLayer({ id: "qc-sel-catchments", type: "line", source: "qc-nwm-catchments", filter: ["==", ["get", "wb_id"], "-"],
    paint: { "line-color": "#5b2a86", "line-width": 2.5 } });
  map.addLayer({ id: "qc-sel-divide", type: "line", source: "qc-divides", filter: ["==", ["id"], -1],
    paint: { "line-color": "#111", "line-width": 3 } });

  // ---- colouring by a stat ------------------------------------------
  let stat = null;
  function setStat(key) {
    stat = key;
    map.setPaintProperty("qc-divides-fill", "fill-color", colorExpr(key, meta));
    ui.legend(legendItems(key, meta), SCALES[key]?.note || meta.stats[key]?.description || "");
  }

  // ---- grids (redrawn for the view) ----------------------------------
  const gridOn = { land_1km: true, routing_250m: false };
  function redrawGrids() {
    const b = map.getBounds();
    const bounds = [[b.getWest(), b.getSouth()], [b.getEast(), b.getNorth()]];
    for (const g of Object.keys(gridOn)) {
      const ok = gridOn[g] && map.getZoom() >= GRID_ZOOM[g];
      const fc = ok ? gridLines(meta.grids[g], meta.lcc, bounds) : null;
      map.getSource(`qc-grid-${g}`).setData(fc || EMPTY);
      ui.gridState?.(g, gridOn[g] ? (fc ? "shown" : `zoom in to see (from z${GRID_ZOOM[g]})`) : "off");
    }
  }
  map.on("moveend", redrawGrids);

  function setLayer(name, on) {
    const ids = {
      divides: ["qc-divides-fill"], flowpaths: ["qc-flowpaths"], nwm_reaches: ["qc-nwm-reaches", "qc-nwm-points"],
      nwm_catchments: ["qc-nwm-catchments-line"],
    }[name];
    if (name in gridOn) {
      gridOn[name] = on;
      map.setLayoutProperty(`qc-grid-${name}`, "visibility", on ? "visible" : "none");
      redrawGrids();
      return;
    }
    for (const id of ids || []) map.setLayoutProperty(id, "visibility", on ? "visible" : "none");
    // large optional layers load the first time they are switched on (bundle.lazy[name]() -> geojson)
    if (on && !bundle[name] && bundle.lazy?.[name]) {
      const load = bundle.lazy[name];
      delete bundle.lazy[name];
      ui.status?.(`Loading ${name.replace("_", " ")}…`);
      load().then((fc) => {
        bundle[name] = fc;
        map.getSource(`qc-${name.replace("_", "-")}`).setData(fc);
        ui.status?.("");
      }).catch((e) => ui.status?.(`Could not load ${name}: ${e.message}`));
    }
  }

  // ---- selection ------------------------------------------------------
  function select(f) {
    const p = f ? f.properties : null;
    map.setFilter("qc-sel-divide", ["==", ["id"], f ? f.id : -1]);
    const wb = p?.wb_id || "-";
    // wb_id lists every flowpath a shared reach belongs to, ";"-joined; match whole entries
    const hit = ["in", `;${wb};`, ["concat", ";", ["get", "wb_id"], ";"]];
    map.setFilter("qc-sel-reaches", hit);
    map.setFilter("qc-sel-catchments", hit);
    const cells = f && bundle.land_cells ? bundle.land_cells[String(f.id)] : null;
    map.getSource("qc-sel-cells").setData(cells ? cellPolygons(meta.grids.land_1km, meta.lcc, cells) : EMPTY);
    let reaches = [];
    if (p && has("nwm_reaches")) {
      reaches = bundle.nwm_reaches.features.filter((r) => (r.properties.wb_id || "").split(";").includes(p.wb_id));
    }
    ui.details(p, { cells, reaches });
  }
  map.on("click", "qc-divides-fill", (e) => select(e.features[0]));
  map.on("click", (e) => {
    if (!map.queryRenderedFeatures(e.point, { layers: ["qc-divides-fill"] }).length) select(null);
  });
  map.on("mouseenter", "qc-divides-fill", () => (map.getCanvas().style.cursor = "pointer"));
  map.on("mouseleave", "qc-divides-fill", () => (map.getCanvas().style.cursor = ""));

  function selectById(catId) {
    const n = Number(String(catId).replace(/^cat-/, ""));
    const f = bundle.divides.features.find((d) => d.id === n);
    if (!f) return false;
    select(f);
    const xs = [], ys = [];
    for (const ring of f.geometry.type === "Polygon" ? f.geometry.coordinates : f.geometry.coordinates.flat())
      for (const [x, y] of ring) { xs.push(x); ys.push(y); }
    map.fitBounds([[Math.min(...xs), Math.min(...ys)], [Math.max(...xs), Math.max(...ys)]], { padding: 80, maxZoom: 12 });
    return true;
  }

  redrawGrids();
  return { setStat, setLayer, selectById, available: (k) => has(k) };
}
