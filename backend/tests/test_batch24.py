"""Batch 24 (GLOBE FIT): the Batch 23 screenshot proved the globe
renders (Yemen amber, Iran red, hub arcs, 3D GLOBE // LIVE) but at
the wrong shape: the sphere overflowed the short wide panel and was
clipped top/bottom, every point rendered BLACK (three-globe's
points layer is MeshLambertMaterial and the scene had no lights),
and city labels at size 0.85 were sub-visible.

Batch 24: scene lights (ambient + key directional); camera distance
fitted to the container aspect so sphere+atmosphere sit fully
inside the panel (the reference shape); graticules on; points
0.55/0.8 with altitude 0.02; labels size 2.1 with altitude and an
explicit SANAA hub label; bottom strip slimmed (264->232,
live pane 128->112) to give the globe panel more height.

Static-contract tests (isolated). Live proof is the production
build + Jest run alongside this file.
"""

from pathlib import Path

FRONTEND = Path(__file__).resolve().parent.parent.parent / "frontend"


def _read(rel: str) -> str:
    return (FRONTEND / rel).read_text(encoding="utf-8")


def test_scene_lights_for_lambert_points():
    g = _read("src/components/feed/globe-map.tsx")
    assert "new THREE.AmbientLight(0xffffff, 1.7)" in g
    assert "new THREE.DirectionalLight(0xffffff, 1.1)" in g


def test_fit_to_panel_distance():
    g = _read("src/components/feed/globe-map.tsx")
    assert "const fitDistance = (aspect: number)" in g
    assert "fitDistance(w / h)" in g
    assert "controls.maxDistance = 600" in g
    assert "latLngToVec3(24, 45, 245)" not in g


def test_visible_points_labels_graticules():
    g = _read("src/components/feed/globe-map.tsx")
    assert ".showGraticules(true)" in g
    assert "is_breaking ? 0.95 : 0.65" in g  # Batch 25 rounder/bigger
    assert ".labelSize(() => 1.5)" in g  # Batch 30: sane at immersive size
    assert "name: HUB.name" in g


def test_globe_panel_gains_height():
    dash = _read("src/app/dashboard/page.tsx")
    # Batch 28 supersedes: bottom strip 232->192, live pane 112->96.
    assert "xl:h-[192px]" in dash
    assert "h-[96px]" in dash
