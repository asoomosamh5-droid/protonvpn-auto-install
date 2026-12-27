"""Batch 45 (ARGUS IMPORT): the 229k-camera MIT dataset from
GoSlowPoke168/Argus is imported smartly — streamed once in the
background at first boot, priority countries only (MENA/Horn
complete-first), capped so the free-tier DB/API stay healthy.
HLS feeds land in metadata.stream_url (Batch 43 viewer plays
them); JPEG feeds land in source_url (Batch 41 proxy serves
them). Unit tests use synthetic features — no network, no DB.

Static contracts + parser unit tests (isolated).
"""

import importlib.util
import json
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent


def _load_argus():
    spec = importlib.util.spec_from_file_location(
        "argus_import", BACKEND / "argus_import.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_iter_features_streams_collection(tmp_path):
    mod = _load_argus()
    payload = {"type": "FeatureCollection", "metadata": {"x": 1},
               "features": [
                   {"type": "Feature", "geometry": {"type": "Point",
                    "coordinates": [1.0, 2.0]},
                    "properties": {"id": "a{b}c", "country": "YE"}},
                   {"type": "Feature", "geometry": {"type": "Point",
                    "coordinates": [3.0, 4.0]},
                    "properties": {"id": "b", "country": "US"}},
               ]}
    path = tmp_path / "cams.geojson"
    path.write_text(json.dumps(payload), encoding="utf-8")
    feats = list(mod._iter_features(str(path)))
    assert len(feats) == 2
    assert feats[0]["properties"]["id"] == "a{b}c"  # braces in strings safe


def test_map_feature_snapshot_and_stream():
    mod = _load_argus()
    snap = mod.map_feature({
        "geometry": {"coordinates": [44.2, 15.5]},
        "properties": {"id": "x1", "name": "Sanaa Rd", "type": "traffic",
                       "city": "sanaa", "country": "YE",
                       "feedUrl": "https://example.com/cam.jpg",
                       "streamUrl": "", "source": "opencctv"}},
    )
    assert snap["content_type"] == "snapshot"
    assert snap["source_url"] == "https://example.com/cam.jpg"
    assert snap["country_code"] == "YE" and snap["latitude"] == 15.5

    video = mod.map_feature({
        "geometry": {"coordinates": [-118.2, 34.0]},
        "properties": {"id": "x2", "name": "I-10", "type": "traffic",
                       "city": "la", "country": "US",
                       "feedUrl": "https://example.com/poster.jpg",
                       "streamUrl": "https://example.com/live.m3u8",
                       "source": "caltrans"},
    })
    assert video["content_type"] == "stream"
    assert video["cam_metadata"]["stream_url"] == "https://example.com/live.m3u8"
    assert mod.map_feature({
        "geometry": {"coordinates": [0.0, 0.0]},
        "properties": {"id": "x3", "country": "AQ",
                       "feedUrl": "https://e.com/a.jpg",
                       "streamUrl": ""}}) is None  # unprioritized country
    oversized = "https://example.com/" + "a" * 600 + ".jpg"
    row = mod.map_feature({
        "geometry": {"coordinates": [44.0, 15.0]},
        "properties": {"id": "x4", "country": "YE", "feedUrl": oversized,
                       "streamUrl": "https://e.com/s.m3u8"}})
    assert row["source_url"] is None and row["content_type"] == "stream"


def test_priority_caps_and_boot_wiring():
    mod = _load_argus()
    assert mod.COUNTRY_CAPS["YE"] == 250 and mod.TOTAL_CAP == 1500
    assert "YE" in mod.COUNTRY_CAPS and "SA" in mod.COUNTRY_CAPS
    main_py = (BACKEND / "app/main.py").read_text(encoding="utf-8")
    lifespan = main_py.split("async def lifespan")[1].split("app = FastAPI")[0]
    assert "import_argus_cameras" in lifespan
    assert "create_task" in lifespan
    dockerfile = (BACKEND / "Dockerfile").read_text(encoding="utf-8")
    assert "argus_import.py" in dockerfile
