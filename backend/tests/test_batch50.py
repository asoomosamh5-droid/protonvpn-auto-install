"""Batch 50 (OSIRIS LAYERS I): earthquakes + satellites on the
3D globe, OSIRIS-style. USGS 2.5_day GeoJSON (CORS-open, no key)
renders magnitude-colored quake points; CelesTrak stations TLE
(CORS-open) propagates live satellite positions via satellite.js
(refreshed every minute). Both merge into the existing points
layer without touching the city/arcs aggregation or the
immersive fit.

Static-contract tests (isolated). Live proof is the production
build + Jest run alongside this file.
"""

import json
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
FRONTEND = BACKEND.parent / "frontend"


def test_globe_layers_wired():
    src = (FRONTEND / "src/components/feed/globe-map.tsx").read_text(encoding="utf-8")
    assert "earthquake.usgs.gov" in src and "2.5_day.geojson" in src
    assert "celestrak.org" in src and "GROUP=stations" in src
    assert 'import("satellite.js")' in src
    assert 'kind: "earthquake"' in src and 'kind: "satellite"' in src
    assert "earthquakesQ.data" in src and "satellitesQ.data" in src
    assert 'gp.kind === "satellite"' in src and 'gp.kind === "earthquake"' in src


def test_satellite_js_dependency():
    pkg = json.loads((FRONTEND / "package.json").read_text(encoding="utf-8"))
    assert "satellite.js" in pkg["dependencies"]
