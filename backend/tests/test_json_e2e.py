"""Part 39 — Universal JSON Intelligence Connector end-to-end E2E tests.

Isolated integration tests using synthetic fixtures (TEST DATA) against a
dedicated test scenario. Follows the PART35/PART37 batch-test conventions:
unique MARK per run, cleanup-after-each-test, no production data mutation.

Run inside backend container:
    docker exec -w /tmp -e PYTHONPATH=/tmp:/app newsintel_backend \
        python -m pytest /tmp/test_json_e2e.py -q

These tests:
- Create NewsSource type="json" rows with unique marker names.
- Monkeypatch JSONConnector._fetch_page to serve synthetic JSON (no network).
- Route records through the existing collector pipeline.
- Verify DB rows: news_articles, cameras (FK -> camera_sources.id),
  satellite_scenes, dedup on repeat ingestion.
- Delete all test rows after each test so DB state does not leak.
"""
from __future__ import annotations

import asyncio
import uuid
from datetime import datetime, timezone
from typing import Any

import pytest
from sqlalchemy import delete, select

from app.core.database import AsyncSessionLocal
from app.core.security import create_access_token, get_password_hash
from app.db.models import (
    Camera,
    CameraSource,
    NewsArticle,
    NewsSource,
    SatelliteScene,
    User,
)
from app.connectors.json import (
    JSONConnector,
    JSONSourceCategory,
    JSONSourceConfig,
    JSONFieldMapping,
    JSONValidationError,
    JSONSchemaValidator,
    JSONFieldMapper,
)
from app.connectors.base import ConnectorConfig, ConnectorRegistry
from app.services.json_ingest import (
    deduplicate_json_records,
    fetch_and_normalize_json_source,
    route_record_to_pipeline,
)
from app.services.normalize import normalize_article

MARK = f"p39json-{uuid.uuid4().hex[:8]}"

_READER_EMAIL = f"p39json-reader{MARK}@example.com"
_READER_TOKEN: str | None = None


def _auth() -> dict:
    global _READER_TOKEN
    if _READER_TOKEN:
        return {"Authorization": f"Bearer {_READER_TOKEN}"}

    async def run() -> int:
        async with AsyncSessionLocal() as session:
            u = (await session.execute(select(User).where(
                User.email == _READER_EMAIL))).scalar_one_or_none()
            if u is None:
                u = User(
                    email=_READER_EMAIL,
                    hashed_password=get_password_hash("reader-pass-123"),
                    is_active=True,
                    account_status="active",
                    is_superuser=True,
                )
                session.add(u)
                await session.commit()
                await session.refresh(u)
            return u.id

    _READER_TOKEN = create_access_token({"sub": str(asyncio.run(run()))})
    return {"Authorization": f"Bearer {_READER_TOKEN}"}


@pytest.fixture(autouse=True)
def cleanup():
    """Delete every test-marked JSON source row family after each test."""
    yield

    async def _cleanup():
        async with AsyncSessionLocal() as session:
            await session.execute(delete(NewsSource).where(
                NewsSource.name.like(f"%{MARK}%")))
            await session.execute(delete(NewsArticle).where(
                NewsArticle.url.like(f"%{MARK}%")))
            await session.execute(delete(Camera).where(
                Camera.name.like(f"%{MARK}%")))
            await session.execute(delete(CameraSource).where(
                CameraSource.name.like(f"%{MARK}%")))
            await session.execute(delete(SatelliteScene).where(
                SatelliteScene.provider_scene_id.like(f"%{MARK}%")))
            await session.commit()
    asyncio.run(_cleanup())


# ── helpers ───────────────────────────────────────────────────────────────

async def _create_json_source(session, name: str, category: str,
                              endpoint: str = "https://example.test/feed",
                              record_path: str = "$.records",
                              field_mappings: list | None = None) -> NewsSource:
    cfg = {
        "endpoint": endpoint,
        "method": "GET",
        "headers": {},
        "auth_type": None,
        "auth_config": {},
        "record_path": record_path,
        "field_mappings": [
            {"source_path": m.source_path, "target_field": m.target_field,
             "required": m.required, "transform": m.transform}
            for m in (field_mappings or [])
        ],
        "pagination": None,
        "refresh_interval_seconds": 3600,
        "max_records_per_fetch": 1000,
        "max_nesting_depth": 10,
        "max_response_bytes": 5_000_000,
        "enabled": True,
        "category": category,
    }
    src = NewsSource(
        name=name,
        type="json",
        url=endpoint,
        config=cfg,
        is_active=True,
        language=None,
    )
    session.add(src)
    await session.flush()
    await session.refresh(src)
    await session.commit()
    return src


def _build_connector_for(source: NewsSource) -> JSONConnector:
    cfg = ConnectorConfig(
        name=source.name,
        type="json",
        enabled=source.is_active,
        config=source.config or {},
        credentials=None,
        rate_limit=60,
        timeout=30,
    )
    return JSONConnector(cfg)


class _FakePage:
    """Serves synthetic JSON per endpoint URL, monkeypatched in tests."""

    def __init__(self, payload: dict | list):
        self.payload = payload
        self.calls = 0

    async def __call__(self, client, url: str, params=None):
        self.calls += 1
        import json as _json
        body = _json.dumps(self.payload).encode("utf-8")
        return body, {"content-type": "application/json"}


# ── 1. Connector config & mapping unit behavior (no DB) ───────────────

def test_json_schema_validator_rejects_deep_nesting():
    obj: Any = 1
    for _ in range(12):
        obj = {"x": obj}
    data = {"a": obj}
    try:
        JSONSchemaValidator.validate_json_response(data, "$.a", max_depth=5)
        raise AssertionError("nesting depth should be rejected")
    except JSONValidationError:
        pass


def test_json_field_mapper_transforms():
    record = {"title": " Hello ", "lat": "40.0", "lon": "-74.0", "n": "42"}
    mappings = [
        JSONFieldMapping(source_path="$.title", target_field="title",
                         transform="strip", required=True),
        JSONFieldMapping(source_path="$.lat", target_field="latitude",
                         transform="float"),
        JSONFieldMapping(source_path="$.lon", target_field="longitude",
                         transform="float"),
        JSONFieldMapping(source_path="$.n", target_field="count",
                         transform="int"),
    ]
    result = JSONFieldMapper.apply(record, mappings)
    assert result["title"] == "Hello"
    assert result["latitude"] == 40.0
    assert result["longitude"] == -74.0
    assert result["count"] == 42


def test_extract_records_variants():
    assert JSONSchemaValidator.validate_json_response(
        [{"a": 1}], "$", max_depth=10) == [{"a": 1}]
    assert JSONSchemaValidator.validate_json_response(
        {"records": [{"a": 1}]}, "$.records", max_depth=10) == [{"a": 1}]
    assert JSONSchemaValidator.validate_json_response(
        {"features": [{"id": 1}]}, "$.features[*]", max_depth=10) == [{"id": 1}]
    assert JSONSchemaValidator.validate_json_response(
        {"data": [1, 2, 3]}, "$", max_depth=10) == [{"data": [1, 2, 3]}]


# ── 2. News ingestion E2E ─────────────────────────────────────────────

@pytest.mark.asyncio
async def test_news_json_e2e_fetch_normalize_persist():
    async with AsyncSessionLocal() as session:
        source = await _create_json_source(
            session, f"news-src-{MARK}", JSONSourceCategory.NEWS.value,
            record_path="$.records",
            field_mappings=[
                JSONFieldMapping(source_path="$.title", target_field="title",
                                 required=True),
                JSONFieldMapping(source_path="$.url", target_field="url",
                                 required=True),
                JSONFieldMapping(source_path="$.published_at",
                                 target_field="published_at",
                                 transform="iso8601"),
                JSONFieldMapping(source_path="$.summary",
                                 target_field="summary"),
            ],
        )

    fake_page = _FakePage({
        "records": [
            {
                "id": f"ext-{MARK}-1",
                "title": "E2E News Headline",
                "url": f"https://example.test/article/{MARK}-1",
                "summary": "A summary about something.",
                "published_at": "2026-12-10T10:00:00Z",
            },
            {
                "id": f"ext-{MARK}-2",
                "title": "E2E Second Headline",
                "url": f"https://example.test/article/{MARK}-2",
                "summary": None,
                "published_at": "2026-12-10T11:00:00Z",
            },
        ],
    })

    connector = _build_connector_for(source)
    connector._fetch_page = fake_page  # type: ignore[method-assign]
    records = await connector.collect()

    assert len(records) == 2
    assert records[0]["kind"] == "article"
    assert records[0]["title"] == "E2E News Headline"
    assert records[0]["url"] == f"https://example.test/article/{MARK}-1"
    assert records[0]["_source_name"] == source.name
    assert records[0]["_source_endpoint"] == source.url
    assert "_raw_record" in records[0]
    assert "_fetched_at" in records[0]

    # Route each through the existing collector pipeline.
    inserted = 0
    for rec in records:
        kind, ok = await route_record_to_pipeline(session, rec, source)
        assert kind == "article"
        assert ok is True
        inserted += 1
    await session.commit()
    assert inserted == 2

    # Verify DB rows exist.
    row = (await session.execute(select(NewsArticle).where(
        NewsArticle.url == f"https://example.test/article/{MARK}-1"))).scalar_one_or_none()
    assert row is not None
    assert row.title == "E2E News Headline"


@pytest.mark.asyncio
async def test_news_json_e2e_repeat_ingestion_dedup():
    async with AsyncSessionLocal() as session:
        source = await _create_json_source(
            session, f"news-repeat-{MARK}", JSONSourceCategory.NEWS.value,
            record_path="$.records",
            field_mappings=[
                JSONFieldMapping(source_path="$.title", target_field="title",
                                 required=True),
                JSONFieldMapping(source_path="$.url", target_field="url",
                                 required=True),
            ],
        )

    fake_page = _FakePage({
        "records": [
            {
                "id": f"ext-{MARK}-rep",
                "title": "Repeat News",
                "url": f"https://example.test/article/{MARK}-rep",
                "published_at": "2026-12-10T10:00:00Z",
            },
        ],
    })

    connector = _build_connector_for(source)
    connector._fetch_page = fake_page  # type: ignore[method-assign]

    # First ingest.
    records = await connector.collect()
    for rec in records:
        await route_record_to_pipeline(session, rec, source)
    await session.commit()

    # Second ingest of identical records -> dedup (no new rows).
    records2 = await connector.collect()
    count_before = len(records2)
    for rec in records2:
        await route_record_to_pipeline(session, rec, source)
    await session.commit()

    rows = (await session.execute(select(NewsArticle).where(
        NewsArticle.url == f"https://example.test/article/{MARK}-rep"))).scalars().all()
    assert len(rows) == 1  # no duplicate


# ── 3. Camera metadata ingestion E2E ──────────────────────────────────

@pytest.mark.asyncio
async def test_camera_json_e2e_persist_links_camera_source():
    async with AsyncSessionLocal() as session:
        source = await _create_json_source(
            session, f"cam-src-{MARK}", JSONSourceCategory.CAMERAS.value,
            field_mappings=[
                JSONFieldMapping(source_path="$.camera_id",
                                 target_field="provider_camera_id",
                                 required=True),
                JSONFieldMapping(source_path="$.name", target_field="name",
                                 required=True),
                JSONFieldMapping(source_path="$.latitude",
                                 target_field="latitude", transform="float"),
                JSONFieldMapping(source_path="$.longitude",
                                 target_field="longitude", transform="float"),
            ],
        )

    fake_page = _FakePage({
        "records": [
            {
                "camera_id": f"cam-{MARK}-1",
                "name": "Main Street Camera",
                "stream_url": f"https://example.test/stream/{MARK}-1.m3u8",
                "latitude": 15.3694,
                "longitude": 44.1910,
                "country_code": "YE",
                "status": "active",
            },
        ],
    })

    connector = _build_connector_for(source)
    connector._fetch_page = fake_page  # type: ignore[method-assign]
    records = await connector.collect()

    assert len(records) == 1
    assert records[0]["kind"] == "camera"
    assert records[0]["provider_camera_id"] == f"cam-{MARK}-1"
    assert records[0]["latitude"] == 15.3694
    assert records[0]["longitude"] == 44.1910

    inserted = 0
    for rec in records:
        kind, ok = await route_record_to_pipeline(session, rec, source)
        assert kind == "camera"
        assert ok is True
        inserted += 1
    await session.commit()
    assert inserted == 1

    # Camera row must exist and source_id must reference camera_sources.id
    # (not news_sources.id).
    cam = (await session.execute(select(Camera).where(
        Camera.provider_camera_id == f"cam-{MARK}-1"))).scalar_one_or_none()
    assert cam is not None
    assert cam.name == "Main Street Camera"
    assert cam.source_id is not None

    cam_source = (await session.execute(select(CameraSource).where(
        CameraSource.id == cam.source_id))).scalar_one_or_none()
    assert cam_source is not None
    assert cam_source.name == source.name

    # Verify source_id is a camera_sources id, not a news_sources id.
    news_row = (await session.execute(select(NewsSource).where(
        NewsSource.id == cam.source_id))).scalar_one_or_none()
    assert news_row is None  # cam.source_id should NOT point at news_sources


@pytest.mark.asyncio
async def test_camera_json_e2e_repeat_no_duplicate_source_or_camera():
    async with AsyncSessionLocal() as session:
        source = await _create_json_source(
            session, f"cam-repeat-{MARK}", JSONSourceCategory.CAMERAS.value,
            field_mappings=[
                JSONFieldMapping(source_path="$.camera_id",
                                 target_field="provider_camera_id",
                                 required=True),
                JSONFieldMapping(source_path="$.name", target_field="name",
                                 required=True),
            ],
        )

    fake_page = _FakePage({
        "records": [
            {
                "camera_id": f"cam-{MARK}-rep",
                "name": "Repeat Cam",
                "stream_url": f"https://example.test/stream/{MARK}-rep.m3u8",
                "status": "active",
            },
        ],
    })

    connector = _build_connector_for(source)
    connector._fetch_page = fake_page  # type: ignore[method-assign]

    await connector.collect()
    for rec in (await connector.collect()):
        await route_record_to_pipeline(session, rec, source)
    await session.commit()

    await connector.collect()
    for rec in (await connector.collect()):
        await route_record_to_pipeline(session, rec, source)
    await session.commit()

    cameras = (await session.execute(select(Camera).where(
        Camera.provider_camera_id == f"cam-{MARK}-rep"))).scalars().all()
    assert len(cameras) == 1  # no duplicate camera

    sources = (await session.execute(select(CameraSource).where(
        CameraSource.name == source.name))).scalars().all()
    assert len(sources) == 1  # no duplicate CameraSource


# ── 4. Satellite metadata ingestion E2E ───────────────────────────────

@pytest.mark.asyncio
async def test_satellite_json_e2e_persist():
    async with AsyncSessionLocal() as session:
        source = await _create_json_source(
            session, f"sat-src-{MARK}", JSONSourceCategory.SATELLITES.value,
            field_mappings=[
                JSONFieldMapping(source_path="$.scene_id",
                                 target_field="provider_scene_id",
                                 required=True),
                JSONFieldMapping(source_path="$.satellite_name",
                                 target_field="satellite_name"),
                JSONFieldMapping(source_path="$.cloud_cover",
                                 target_field="cloud_cover_percentage",
                                 transform="float"),
                JSONFieldMapping(source_path="$.acquisition_time",
                                 target_field="acquisition_time",
                                 transform="iso8601"),
            ],
        )

    fake_page = _FakePage({
        "records": [
            {
                "scene_id": f"scene-{MARK}-1",
                "provider_id": "esa-copernicus",
                "satellite_name": "Sentinel-2A",
                "sensor_name": "MSI",
                "product_type": "S2MSI1C",
                "source_url": f"https://example.test/assets/{MARK}-1.tif",
                "bounding_box": {"west": -10.0, "south": 50.0,
                                 "east": 5.0, "north": 55.0},
                "cloud_cover": 15.0,
                "acquisition_time": "2026-12-10T10:00:00Z",
                "availability_status": "available",
            },
        ],
    })

    connector = _build_connector_for(source)
    connector._fetch_page = fake_page  # type: ignore[method-assign]
    records = await connector.collect()

    assert len(records) == 1
    assert records[0]["kind"] == "satellite"
    assert records[0]["provider_scene_id"] == f"scene-{MARK}-1"
    assert records[0]["satellite_name"] == "Sentinel-2A"
    assert records[0]["cloud_cover_percentage"] == 15.0

    inserted = 0
    for rec in records:
        kind, ok = await route_record_to_pipeline(session, rec, source)
        assert kind == "satellite"
        assert ok is True
        inserted += 1
    await session.commit()
    assert inserted == 1

    row = (await session.execute(select(SatelliteScene).where(
        SatelliteScene.provider_scene_id == f"scene-{MARK}-1"))).scalar_one_or_none()
    assert row is not None
    assert row.satellite_name == "Sentinel-2A"
    assert row.cloud_cover_percentage == 15.0
    # Acquisition time distinct from fetch (both present, not conflated).
    assert row.acquisition_time is not None


@pytest.mark.asyncio
async def test_satellite_json_e2e_repeat_upsert():
    async with AsyncSessionLocal() as session:
        source = await _create_json_source(
            session, f"sat-repeat-{MARK}", JSONSourceCategory.SATELLITES.value,
            field_mappings=[
                JSONFieldMapping(source_path="$.scene_id",
                                 target_field="provider_scene_id",
                                 required=True),
                JSONFieldMapping(source_path="$.cloud_cover",
                                 target_field="cloud_cover_percentage",
                                 transform="float"),
            ],
        )

    payload = {
        "records": [
            {
                "scene_id": f"scene-{MARK}-up",
                "satellite_name": "Sentinel-2A",
                "cloud_cover": 10.0,
                "acquisition_time": "2026-12-10T10:00:00Z",
            },
        ],
    }
    connector = _build_connector_for(source)

    # First pass.
    connector._fetch_page = _FakePage(payload)  # type: ignore[method-assign]
    records = await connector.collect()
    for rec in records:
        await route_record_to_pipeline(session, rec, source)
    await session.commit()

    # Second pass with changed cloud_cover -> upsert (same row updated).
    payload["records"][0]["cloud_cover"] = 90.0
    connector._fetch_page = _FakePage(payload)  # type: ignore[method-assign]
    records = await connector.collect()
    for rec in records:
        await route_record_to_pipeline(session, rec, source)
    await session.commit()

    rows = (await session.execute(select(SatelliteScene).where(
        SatelliteScene.provider_scene_id == f"scene-{MARK}-up"))).scalars().all()
    assert len(rows) == 1  # upsert, not duplicate
    assert rows[0].cloud_cover_percentage == 90.0  # updated field


# ── 5. Geolocation edge cases ─────────────────────────────────────────

@pytest.mark.asyncio
async def test_geolocation_valid_and_missing_coords():
    async with AsyncSessionLocal() as session:
        source = await _create_json_source(
            session, f"geo-{MARK}", JSONSourceCategory.GEOLOCATION.value,
            field_mappings=[
                JSONFieldMapping(source_path="$.latitude",
                                 target_field="latitude", transform="float"),
                JSONFieldMapping(source_path="$.longitude",
                                 target_field="longitude", transform="float"),
            ],
        )

    fake_page = _FakePage({
        "records": [
            {"title": "Valid Geo", "latitude": 15.0, "longitude": 44.0,
             "location_name": "Sanaa"},
            {"title": "Missing Coords", "location_name": "Nowhere"},
        ],
    })

    connector = _build_connector_for(source)
    connector._fetch_page = fake_page  # type: ignore[method-assign]
    records = await connector.collect()

    assert len(records) == 2
    assert records[0]["latitude"] == 15.0
    assert records[0]["longitude"] == 44.0
    assert records[1]["latitude"] is None
    assert records[1]["longitude"] is None
    # Nothing is invented: missing coordinates stay None.


# ── 6. Security: SSRF blocked at connector fetch layer ────────────────

@pytest.mark.asyncio
async def test_connector_fetch_blocks_ssrf_urls():
    async with AsyncSessionLocal() as session:
        source = await _create_json_source(
            session, f"ssrf-{MARK}", JSONSourceCategory.NEWS.value,
            endpoint="http://169.254.169.254/latest/meta-data",
        )
    connector = _build_connector_for(source)
    with pytest.raises(Exception):
        await connector.collect()


@pytest.mark.asyncio
async def test_connector_fetch_blocks_localhost():
    async with AsyncSessionLocal() as session:
        source = await _create_json_source(
            session, f"localhost-{MARK}", JSONSourceCategory.NEWS.value,
            endpoint="http://localhost:5432/admin",
        )
    connector = _build_connector_for(source)
    with pytest.raises(Exception):
        await connector.collect()


# ── 7. Deduplication helper ───────────────────────────────────────────

@pytest.mark.asyncio
async def test_deduplicate_json_records():
    records = [
        {"url": "https://example.test/a", "title": "A"},
        {"url": "https://example.test/a", "title": "A dup"},
        {"external_id": "ext-1", "title": "B"},
        {"external_id": "ext-1", "title": "B dup"},
        {"title": "C no key"},
    ]
    deduped, skipped = await deduplicate_json_records(records, set())
    assert len(deduped) == 3
    assert skipped == 2
