// Standalone shell for the target-QC layers: picks a region, makes the map,
// wires the panel. Everything about the QC itself is in qc/ (addQcLayers),
// so another MapLibre app (e.g. OmniMap) can use qc/ without this file.
import * as maplibregl from "./vendor/maplibre-gl.js";
import { addQcLayers } from "./qc/index.js";
import { SCALES } from "./qc/scales.js";

globalThis.maplibregl = maplibregl;
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
const fmt = (v, d = 2) => (v === null || v === undefined || v === "" ? "–" : typeof v === "number" ? (Math.abs(v) >= 100 ? Math.round(v).toLocaleString() : v.toFixed(d)) : esc(v));

async function getJson(url, optional = false) {
  const r = await fetch(url);
  if (!r.ok) { if (optional) return null; throw new Error(`${url}: ${r.status}`); }
  return r.json();
}

const regions = await getJson("data/regions.json");
const want = location.hash.slice(1);
const region = regions.find((r) => r.id === want) || regions[0];
$("region").innerHTML = regions.map((r) => `<option value="${esc(r.id)}"${r.id === region.id ? " selected" : ""}>${esc(r.label)}</option>`).join("");
$("region").addEventListener("change", (e) => { location.hash = e.target.value; location.reload(); });
window.addEventListener("hashchange", () => { if (location.hash.slice(1) !== region.id) location.reload(); });

const base = `data/${region.id}/`;
const meta = await getJson(base + "meta.json");
$("region-name").textContent = meta.name;
$("region-name").textContent = `${meta.name} (loading data…)`;
const [divides, flowpaths, nwm_reaches, land_cells] = await Promise.all([
  getJson(base + "divides.json"), getJson(base + "flowpaths.json"),
  getJson(base + "nwm_reaches.json", true), getJson(base + "land_cells.json", true),
]);
$("region-name").textContent = meta.name;
// NHDPlus catchments are only drawn on request, so fetch them then
const lazy = meta.layers.includes("nwm_catchments") ? { nwm_catchments: () => getJson(base + "nwm_catchments.json") } : {};

const map = new maplibregl.Map({
  container: "map",
  bounds: [[meta.bounds[0], meta.bounds[1]], [meta.bounds[2], meta.bounds[3]]],
  fitBoundsOptions: { padding: 30 },
  style: {
    version: 8,
    sources: { osm: { type: "raster", tiles: ["https://tile.openstreetmap.org/{z}/{x}/{y}.png"], tileSize: 256, maxzoom: 19,
      attribution: "© OpenStreetMap contributors" } },
    layers: [
      { id: "bg", type: "background", paint: { "background-color": "#eef0f1" } },
      { id: "osm", type: "raster", source: "osm", paint: { "raster-saturation": -0.7, "raster-opacity": 0.55 } },
    ],
  },
  attributionControl: { compact: true },
});
map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right");
map.addControl(new maplibregl.ScaleControl({ unit: "metric" }), "bottom-right");

const ui = {
  legend(items, note) {
    $("legend").innerHTML = items.map(([c, l]) => `<div><i style="background:${esc(c)}"></i>${esc(l)}</div>`).join("");
    $("legend-note").textContent = note;
  },
  status(msg) { $("find-msg").textContent = msg; },
  gridState(g, s) { const el = $(`g-${g}`); if (el) el.textContent = s === "shown" || s === "off" ? "" : `(${s})`; },
  details(p, { cells, reaches }) {
    if (!p) { $("details").innerHTML = `<p class="note">Click a catchment to see its NWM reaches, its 1 km land cells and its numbers.</p>`; return; }
    const rows = [
      ["Area, NextGen", p.areasqkm, " km²"], ["Area, NHDPlus of mapped reaches", p.nwm_area_km2, " km²"],
      ["Area ratio", p.area_ratio, "", p.area_ratio < 0.8 || p.area_ratio > 1.25],
      ["Drainage-area ratio", p.tot_da_ratio, "", p.tot_da_ratio < 0.8 || p.tot_da_ratio > 1.25],
      ["NWM reaches mapped", p.n_comids, ""], ["Topology", p.exit_to, "", p.exit_to && p.exit_to !== "ds" && p.exit_to !== "converge1"],
      ["Orphan reaches draining in", p.n_orphan_in, "", p.n_orphan_in > 0],
      ["Runoff / P (NWM)", p.runoff_ratio, ""], ["Budget residual", p.budget_resid_frac, ""],
      ["Runoff QA flag", p.flag === 1 ? "flagged" : p.flag === 0 ? "passes" : "", "", p.flag === 1],
      ["Budget QA flag", p.flag_budget === 1 ? "flagged" : p.flag_budget === 0 ? "passes" : "", "", p.flag_budget === 1],
      ["Held-out KGE, calibrated", p.kge_valid, ""], ["Held-out KGE, uncalibrated", p.kge_valid_base, ""],
      ["1 km land cells overlapped", cells ? cells.length : null, ""],
    ].filter((r) => r[1] !== undefined && r[1] !== null && r[1] !== "");
    const ids = reaches.map((r) => r.id).slice(0, 12);
    $("details").innerHTML = `<h2>${esc(p.divide_id)}</h2><table>${rows.map(([k, v, u, bad]) =>
      `<tr><td>${esc(k)}</td><td class="${bad ? "bad" : ""}">${fmt(v)}${esc(u)}</td></tr>`).join("")}</table>` +
      (ids.length ? `<p class="note">NWM reaches (yellow): ${ids.map(esc).join(", ")}${reaches.length > ids.length ? " …" : ""}</p>` : "");
  },
};

map.on("load", () => {
  const qc = addQcLayers(map, { meta, divides, flowpaths, nwm_reaches, land_cells, lazy }, ui);
  const stats = Object.keys(meta.stats).filter((k) => SCALES[k]);
  const q = new URLSearchParams(location.search); // local use: ?stat=sfc_mm&cat=cat-796195
  const first = stats.includes(q.get("stat")) ? q.get("stat") : stats.includes("sfc_mm") ? "sfc_mm" : stats.includes("area_ratio") ? "area_ratio" : stats[0];
  $("stat").innerHTML = stats.map((k) => `<option value="${esc(k)}"${k === first ? " selected" : ""}>${esc(meta.stats[k].label)}</option>`).join("");
  $("stat").addEventListener("change", (e) => qc.setStat(e.target.value));
  qc.setStat(first);

  const on = new Set((q.get("on") || "").split(",").filter(Boolean)); // local use: ?on=routing_250m
  for (const box of document.querySelectorAll("#layers input")) {
    const name = box.dataset.layer;
    if (on.has(name)) box.checked = true;
    if ((name === "nwm_reaches" || name === "nwm_catchments") && !qc.available(name)) {
      box.checked = false; box.disabled = true; box.parentElement.title = "not in this region's bundle";
    }
    box.addEventListener("change", () => name === "basemap"
      ? map.setLayoutProperty("osm", "visibility", box.checked ? "visible" : "none")
      : qc.setLayer(name, box.checked));
    if (name !== "basemap" && !box.disabled) qc.setLayer(name, box.checked);
  }

  $("find").addEventListener("submit", (e) => {
    e.preventDefault();
    const v = $("find-id").value.trim();
    $("find-msg").textContent = v && !qc.selectById(v) ? `${v} is not in this region.` : "";
  });
  renderSummary(meta.summary);
  map.once("idle", () => { document.documentElement.dataset.ready = "1"; }); // for headless checks
  if (q.get("cat")) map.once("idle", () => qc.selectById(q.get("cat")));
});

function renderSummary(s) {
  if (!s) return;
  const pct = (a, b) => (b ? `${Math.round((100 * a) / b)}%` : "–");
  const figs = [
    [s.with_target.toLocaleString(), "catchments with a target"],
    [pct(s.topo_ok_loose ?? s.topo_ok, s.with_target), "topology OK (incl. moved confluences)"],
    [s.orphan_reaches.toLocaleString(), "orphan NWM reaches", s.orphan_reaches > 0],
  ];
  if (s.area_ratio_quantiles) figs.push([pct(s["area_ratio_outside_0.8_1.25"], s.with_target), "area ratio outside 0.8–1.25", s["area_ratio_outside_0.8_1.25"] > 0]);
  $("summary").innerHTML = figs.map(([v, l, bad]) => `<div class="fig"><b class="${bad ? "bad" : ""}">${esc(v)}</b><span>${esc(l)}</span></div>`).join("");
}
