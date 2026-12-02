// ====================================================================
// NWM grids drawn in the browser from their definition, not from files:
// the 1 km land-model grid (LDASOUT) and the 250 m terrain-routing grid
// (RTOUT / Fulldom). Both are WRF-Hydro Lambert conformal conic grids on a
// 6,370 km sphere with the same origin, so every 1 km cell holds 4 x 4
// routing cells. Lines are rebuilt for the view on each move, only past a
// zoom where they are readable. Needs the `proj4` global.
// ====================================================================

const MAX_LINES = 500; // per direction; past this the grid is too dense to read

export function gridLines(grid, lcc, bounds) {
  const toLcc = proj4("EPSG:4326", lcc);
  const fromLcc = proj4(lcc, "EPSG:4326");
  // the view's corners and edge midpoints in grid coordinates (LCC bends lines of latitude)
  const [[w, s], [e, n]] = bounds;
  const probe = [[w, s], [w, n], [e, s], [e, n], [(w + e) / 2, s], [(w + e) / 2, n], [w, (s + n) / 2], [e, (s + n) / 2]];
  const xy = probe.map((p) => toLcc.forward(p));
  const xs = xy.map((p) => p[0]), ys = xy.map((p) => p[1]);
  const { x0, y0, dx, nx, ny } = grid;
  // y0 is the grid's top edge; rows count down from it
  let c0 = Math.max(0, Math.floor((Math.min(...xs) - x0) / dx));
  let c1 = Math.min(nx, Math.ceil((Math.max(...xs) - x0) / dx));
  let r0 = Math.max(0, Math.floor((y0 - Math.max(...ys)) / dx));
  let r1 = Math.min(ny, Math.ceil((y0 - Math.min(...ys)) / dx));
  if (c1 - c0 > MAX_LINES || r1 - r0 > MAX_LINES) return null;
  const features = [];
  const seg = Math.max(1, Math.ceil((r1 - r0) / 40)); // vertices along each line
  for (let c = c0; c <= c1; c++) {
    const x = x0 + c * dx, coords = [];
    for (let r = r0; r <= r1; r += seg) coords.push(fromLcc.forward([x, y0 - r * dx]));
    coords.push(fromLcc.forward([x, y0 - r1 * dx]));
    features.push({ type: "Feature", properties: {}, geometry: { type: "LineString", coordinates: coords } });
  }
  const segc = Math.max(1, Math.ceil((c1 - c0) / 40));
  for (let r = r0; r <= r1; r++) {
    const y = y0 - r * dx, coords = [];
    for (let c = c0; c <= c1; c += segc) coords.push(fromLcc.forward([x0 + c * dx, y]));
    coords.push(fromLcc.forward([x0 + c1 * dx, y]));
    features.push({ type: "Feature", properties: {}, geometry: { type: "LineString", coordinates: coords } });
  }
  return { type: "FeatureCollection", features };
}

// Cell polygons for a list of [ix, iy, value] on a grid (iy counted from the grid's south edge,
// the way LDASOUT's y index runs: y increases northward).
export function cellPolygons(grid, lcc, cells) {
  const fromLcc = proj4(lcc, "EPSG:4326");
  const { x0, y0, dx, ny } = grid;
  const ySouth = y0 - ny * dx;
  return {
    type: "FeatureCollection",
    features: cells.map(([ix, iy, v]) => {
      const xa = x0 + ix * dx, xb = xa + dx, ya = ySouth + iy * dx, yb = ya + dx;
      const ring = [[xa, ya], [xb, ya], [xb, yb], [xa, yb], [xa, ya]].map((p) => fromLcc.forward(p));
      return { type: "Feature", properties: { ix, iy, v }, geometry: { type: "Polygon", coordinates: [ring] } };
    }),
  };
}
