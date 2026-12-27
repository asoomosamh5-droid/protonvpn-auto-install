"""Batch 42 (CAMERA VIEWER): the Batch 41 proxy made thumbnails
render (proven in the user's own screenshot of /cameras), but
clicking any camera still did nothing — dashboard tiles were
plain Links to /cameras, and the /cameras table rows/thumbs had
no click handler at all. Batch 42 adds a live viewer: click a
dashboard tile, a /cameras thumbnail, or a camera name to open
a large proxied stream that re-pulls every 5s (dashboard tiles
themselves refresh every 30s), with Esc/backdrop close.

Static-contract tests (isolated). Live proof is the production
build + Jest run alongside this file.
"""

from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
FRONTEND = BACKEND.parent / "frontend"


def _read(rel: str) -> str:
    return (FRONTEND / rel).read_text(encoding="utf-8")


def test_viewer_component_live_refresh():
    viewer = _read("src/components/feed/camera-viewer.tsx")
    assert "refreshMs={camera.stream_url ? 2000 : 5000}" in viewer  # Batch 43 stream-aware refresh
    assert "Escape" in viewer and "LIVE" in viewer
    assert "cam_openLive" in viewer  # original-stream fallback link


def test_authedimg_supports_refresh():
    comp = _read("src/components/feed/authed-img.tsx")
    assert "refreshMs" in comp and "setInterval" in comp
    api_ts = _read("src/lib/api.ts")
    assert 'cache: "no-store"' in api_ts  # polls never serve the 55s cache


def test_dashboard_tiles_open_viewer():
    dash = _read("src/app/dashboard/page.tsx")
    assert "onClick={() => setViewingCam(c)}" in dash
    assert "<CameraViewer camera={viewingCam}" in dash
    assert "refreshMs={30000}" in dash
    assert '<Link key={c.id} href="/cameras"' not in dash  # tiles no longer just navigate away


def test_cameras_page_rows_open_viewer():
    page = _read("src/app/cameras/page.tsx")
    assert page.count("onClick={() => setViewing(c)}") >= 2  # name + thumbnail
    assert "<CameraViewer camera={viewing}" in page
    i18n = _read("src/lib/i18n.tsx")
    assert i18n.count("cam_watchLive:") == 2  # ar + en
    assert i18n.count("cam_autoRefresh:") == 2
