"""Batch 43 (REAL VIDEO CAMERAS): the user correctly reported
the viewer opens a still picture, not live video. Diagnosis:
the HK TD source officially publishes JPEG snapshots only
(DATA.GOV.HK: "Traffic snapshot images", measured cadence ~1
snapshot/minute, no HLS/video endpoint exists). Batch 43 adds
10 verified Caltrans District 7 HLS live-video cameras
(wzmedia.dot.ca.gov playlists probed live: HTTP 200, #EXTM3U,
CORS *, JPEG stills every 2s as fallback) seeded with their
stream URL in camera metadata, exposed as stream_url on the
camera API, and played in the viewer via native HLS / hls.js
with automatic stills fallback. Snapshot cams keep the
Batch 42 auto-refresh viewer.

Static-contract tests (isolated). Live proof is the production
build + Jest run alongside this file.
"""

import re
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
FRONTEND = BACKEND.parent / "frontend"


def _read(rel: str, base: Path = FRONTEND) -> str:
    return (base / rel).read_text(encoding="utf-8")


def test_seed_has_verified_hls_cameras():
    seed = _read("seed_sources.py", BACKEND)
    assert len(re.findall(r"^\s+_cal_cam\(", seed, re.M)) == 10
    assert seed.count("wzmedia.dot.ca.gov") >= 10
    assert "California Traffic Cameras (Caltrans)" in seed
    assert '"stream_url": stream_url' in seed  # stored in metadata


def test_stream_url_exposed_by_api():
    schema = _read("app/schemas/camera.py", BACKEND)
    assert "stream_url: Optional[str] = None" in schema
    api_py = _read("app/api/v1/cameras.py", BACKEND)
    assert 'get("stream_url")' in api_py and "cam_metadata" in api_py
    api_ts = _read("src/lib/api.ts")
    assert "stream_url: string | null" in api_ts


def test_viewer_plays_hls_with_fallback():
    viewer = _read("src/components/feed/camera-viewer.tsx")
    assert 'import("hls.js")' in viewer
    assert "canPlayType" in viewer and "application/vnd.apple.mpegurl" in viewer
    assert "camera.stream_url" in viewer
    assert "refreshMs={camera.stream_url ? 2000 : 5000}" in viewer
    dash = _read("src/app/dashboard/page.tsx")
    assert "b.stream_url" in dash  # video cameras lead the tile wall
