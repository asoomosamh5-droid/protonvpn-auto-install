"""Batch 41 (SNAPSHOT PROXY): live channels were fixed by Batch
40, but dashboard camera snapshots stayed black in the user's
browser despite raw URLs (B39) and eager loading (B40) — the
browser-direct fetch to the HK TD origin is the unreliable
layer (sandbox curl/Chromium fetch the same JPEGs fine).
Snapshots now proxy through our API: the backend loads the
camera by id, SSRF-validates the DB-stored URL, fetches
server-side and streams image bytes (private cache 55s);
the frontend renders them via an authed blob fetch
(AuthedImg, same pattern as report export) in both the
dashboard popup and the /cameras page.

Static-contract tests (isolated). Live proof is the production
build + Jest run alongside this file.
"""

from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
FRONTEND = BACKEND.parent / "frontend"


def _read(rel: str) -> str:
    return (FRONTEND / rel).read_text(encoding="utf-8")


def test_snapshot_proxy_endpoint():
    src = (BACKEND / "app/api/v1/cameras.py").read_text(encoding="utf-8")
    assert '@router.get("/{camera_id}/snapshot")' in src
    assert "_validate_cam_url(camera.source_url)" in src  # DB URL only
    assert "image/" in src and "max-age=55" in src


def test_frontend_authed_snapshots():
    api_ts = _read("src/lib/api.ts")
    assert "getCameraSnapshot" in api_ts
    comp = _read("src/components/feed/authed-img.tsx")
    assert "createObjectURL" in comp and "revokeObjectURL" in comp
    dash = _read("src/app/dashboard/page.tsx")
    assert "<AuthedImg cameraId={c.id}" in dash
    assert "src={c.source_url" not in dash  # no direct-origin imgs left
    page = _read("src/app/cameras/page.tsx")
    assert "<AuthedImg cameraId={c.id}" in page
