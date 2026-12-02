Vendored so the page works offline and as a claude.ai artifact (no cross-origin workers):
- MapLibre GL JS 6.16.0 (BSD-3, LICENSE.maplibre.txt) from unpkg dist/; renamed .mjs -> .js and the
  worker file name inside maplibre-gl.js patched to match (sed s/maplibre-gl-worker.mjs/maplibre-gl-worker.js/).
- proj4js 2.15.0 (MIT, LICENSE.proj4.md) from cdnjs.
