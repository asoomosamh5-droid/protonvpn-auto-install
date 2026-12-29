"""Batch 56: cameras on the globe + click-any-point inspector.

No backend change (CameraRead already exposes latitude/longitude
and stream_url). Contracts pin the frontend wiring: the cameras
query with _camera payloads, the invisible InstancedMesh raycast
picking in globe-map (three-globe 2.42 has no onPointClick), the
dashboard routing camera picks to the live viewer, and the
GlobePointPopup detail card for every other kind.
"""

import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[2]
GLOBE = (ROOT / "frontend/src/components/feed/globe-map.tsx").read_text()
PAGE = (ROOT / "frontend/src/app/dashboard/page.tsx").read_text()
POPUP = (ROOT / "frontend/src/components/feed/globe-point-popup.tsx").read_text()


def test_batch56_globe_pick_wiring():
    assert "globe-cameras" in GLOBE
    assert 'kind: "camera"' in GLOBE
    assert "-11000000" in GLOBE and "_camera" in GLOBE
    assert "InstancedMesh" in GLOBE and "Raycaster" in GLOBE
    assert "intersectObject" in GLOBE
    assert "pickMeshRef" in GLOBE and "pickPointsRef" in GLOBE
    assert "onPointPick" in GLOBE
    assert "camerasQ.dataUpdatedAt" in GLOBE


def test_batch56_dashboard_routing():
    assert "handlePointPick" in PAGE
    assert "onPointPick={handlePointPick}" in PAGE
    assert "setViewingCam(cam)" in PAGE
    assert "GlobePointPopup" in PAGE
    assert "pickedPoint" in PAGE


def test_batch56_popup_kinds():
    assert "كاميرا مباشرة" in POPUP
    assert "زلزال" in POPUP and "ممر استراتيجي" in POPUP
    assert "مشاهدة البث المباشر" in POPUP
    assert "فتح المصدر" in POPUP and "ExternalLink" in POPUP
    assert "Escape" in POPUP
