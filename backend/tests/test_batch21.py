"""Batch 21 (GLOBE): the user selected the 3D analyst-globe reference
as the platform shape. The dashboard centerpiece becomes a three-globe
sphere: atmosphere rim, theater polygons (Yemen amber / Iran red),
live points from the real map endpoints, animated arcs from the
Sanaa hub to the busiest cities, city labels, slow auto-rotation that
pauses on interaction — framed by the existing floating rails and a
timeline strip whose range chips drive the globe feed. Any WebGL or
boot failure falls back automatically to the 2D IntelMap (which also
remains the full-featured /map page).

Static-contract tests (isolated). Live proof is the production build
+ Jest run alongside this file.
"""

from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
FRONTEND = BACKEND.parent / "frontend"


def _read(rel: str) -> str:
    return (FRONTEND / rel).read_text(encoding="utf-8")


def test_globe_component_uses_three_globe():
    g = _read("src/components/feed/globe-map.tsx")
    assert 'from "three-globe"' in g
    assert "showAtmosphere(true)" in g
    assert "atmosphereColor" in g
    assert "autoRotate" in g
    assert "arcsData" in g
    assert "arcDashAnimateTime" in g
    assert "labelsData" in g
    assert "polygonsData" in g
    assert '"YEM"' in g and '"IRN"' in g
    assert "HUB" in g and "15.35" in g  # Sanaa arc hub [44.19, 15.35]


def test_globe_feeds_on_real_endpoints_with_fallback():
    g = _read("src/components/feed/globe-map.tsx")
    assert 'api.getMapPoints("news"' in g
    assert 'api.getMapPoints("events"' in g
    assert 'api.getMapPoints("social"' in g
    assert "onFallback" in g
    assert "webgl" in g.lower()  # capability probe before boot


def test_dashboard_lazy_globe_with_flat_fallback():
    dash = _read("src/app/dashboard/page.tsx")
    assert 'import("@/components/feed/globe-map")' in dash
    assert "ssr: false" in dash
    assert "globeFailed" in dash
    assert "<GlobeMap key={globeRetry} range={globeRange}" in dash  # Batch 22 retry remount
    assert "<IntelMap compact overlayClassName=" in dash  # fallback retained
    assert "TIMELINE" in dash
    assert "setGlobeRange(k)" in dash


def test_globe_deps_declared():
    pkg = _read("package.json")
    assert '"three-globe"' in pkg
    assert '"three"' in pkg
