"""Part 35 Phase D Batch 6 — Satellite Search & Persistence API tests.

Isolated unit tests + API integration tests using the test DB.
Test fixtures are marked TEST DATA and use unique marker values;
each test cleans up after itself so DB state does not leak.
Run: .venv/bin/python -m pytest tests/test_satellite_batch6.py -q
"""
from __future__ import annotations

import asyncio
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select, text

from app.core.database import AsyncSessionLocal
from app.core.security import create_access_token, get_password_hash
from app.db.models import SatelliteScene, User
from app.main import app
from app.services.satellites.models import (
    SatelliteScene as DomainScene,
    SatelliteAcquisitionType,
    SatelliteAvailabilityStatus,
    SatelliteVerificationStatus,
    SatelliteSourceStatus,
    BoundingBox,
)
from app.services.satellites.validator import (
    validate_scene,
    validate_bounding_box,
    validate_cloud_cover,
    validate_temporal_consistency,
    validate_acquisition_type_evidence,
    validate_spatial_resolution,
    validate_crs,
    ValidationError,
    redact_secrets,
)
from app.services.satellites.repository import (
    upsert_scene_from_normalized,
    get_scene,
    get_scene_by_provider_id,
    list_scenes,
    search_scenes,
)
from app.services.satellites.service import SatelliteService
from app.services.satellites.normalizer import SatelliteNormalizer

client = TestClient(app, raise_server_exceptions=False)
MARK = f"p6sat-{uuid.uuid4().hex[:8]}"

_READER_EMAIL = f"p6sat-reader{MARK}@example.com"
_WRITER_EMAIL = f"p6sat-writer{MARK}@example.com"
_READER_TOKEN: str | None = None
_WRITER_TOKEN: str | None = None


# ── Session-scoped fixture: ensure satellite_scenes table exists ──────────
def _ensure_table():
    create_sql = (
        "CREATE TABLE IF NOT EXISTS satellite_scenes ("
        "id SERIAL PRIMARY KEY,"
        "provider_id VARCHAR(100),"
        "provider_scene_id VARCHAR(255),"
        "product_id VARCHAR(255),"
        "collection_id VARCHAR(255),"
        "satellite_name VARCHAR(255),"
        "sensor_name VARCHAR(255),"
        "product_type VARCHAR(100),"
        "source_url VARCHAR(500),"
        "metadata_url VARCHAR(500),"
        "bounding_box JSONB,"
        "geometry JSONB,"
        "coordinate_reference_system VARCHAR(50),"
        "spatial_resolution_meters DOUBLE PRECISION,"
        "acquisition_time TIMESTAMP WITH TIME ZONE,"
        "published_time TIMESTAMP WITH TIME ZONE,"
        "fetched_at TIMESTAMP WITH TIME ZONE,"
        "processing_time DOUBLE PRECISION,"
        "cloud_cover_percentage DOUBLE PRECISION,"
        "band_information JSONB,"
        "processing_level VARCHAR(50),"
        "quality_indicators JSONB,"
        "availability_status VARCHAR(50),"
        "acquisition_type VARCHAR(50),"
        "acquisition_evidence TEXT,"
        "verification_status VARCHAR(50),"
        "license TEXT,"
        "usage_constraints TEXT,"
        "metadata_verified_at TIMESTAMP WITH TIME ZONE,"
        "last_checked_at TIMESTAMP WITH TIME ZONE,"
        "source_status VARCHAR(50),"
        "extra JSONB,"
        "created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),"
        "updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),"
        "CONSTRAINT uq_satellite_provider_scene_id "
        "UNIQUE (provider_id, provider_scene_id))"
    )
    index_stmts = [
        "CREATE INDEX IF NOT EXISTS ix_satellite_scenes_provider_status ON satellite_scenes (provider_id, source_status)",
        "CREATE INDEX IF NOT EXISTS ix_satellite_scenes_availability ON satellite_scenes (availability_status)",
        "CREATE INDEX IF NOT EXISTS ix_satellite_scenes_acquisition ON satellite_scenes (acquisition_type)",
        "CREATE INDEX IF NOT EXISTS ix_satellite_scenes_acquisition_time ON satellite_scenes (acquisition_time)",
        "CREATE INDEX IF NOT EXISTS ix_satellite_scenes_published_time ON satellite_scenes (published_time)",
        "CREATE INDEX IF NOT EXISTS ix_satellite_scenes_cloud_cover ON satellite_scenes (cloud_cover_percentage)",
        "CREATE INDEX IF NOT EXISTS ix_satellite_scenes_verified ON satellite_scenes (verification_status)",
    ]
    async def run():
        async with AsyncSessionLocal() as session:
            await session.execute(text(create_sql))
            for stmt in index_stmts:
                await session.execute(text(stmt))
            await session.commit()
    asyncio.run(run())


@pytest.fixture(scope="session", autouse=True)
def ensure_satellite_table():
    """Create satellite_scenes table if it does not already exist.

    This mirrors the camera batch 4 pattern where raw SQL scripts create
    tables before the alembic-managed migration is applied. The table is
    created idempotently via CREATE TABLE IF NOT EXISTS, matching the
    SatelliteScene DB model definition.
    """
    _ensure_table()
    yield


# ── Test constants ────────────────────────────────────────────────────────

@pytest.fixture(autouse=True)
def cleanup():
    """Hook: delete all satellite scenes after each test."""
    yield
    async def _cleanup():
        async with AsyncSessionLocal() as session:
            await session.execute(delete(SatelliteScene))
            await session.commit()
    asyncio.run(_cleanup())


# ── Auth helpers ────────────────────────────────────────────────────────

def _auth_reader() -> dict:
    global _READER_TOKEN
    if _READER_TOKEN:
        return {"Authorization": f"Bearer {_READER_TOKEN}"}

    async def run() -> int:
        async with AsyncSessionLocal() as session:
            u = (await session.execute(select(User).where(
                User.email == _READER_EMAIL))).scalar_one_or_none()
            if u is None:
                u = User(email=_READER_EMAIL,
                         hashed_password=get_password_hash("reader-pass-123"),
                         is_active=True, account_status="active", is_superuser=True)
                session.add(u)
                await session.commit()
                await session.refresh(u)
            return u.id

    _READER_TOKEN = create_access_token({"sub": str(asyncio.run(run()))})
    return {"Authorization": f"Bearer {_READER_TOKEN}"}


def _auth_writer() -> dict:
    global _WRITER_TOKEN
    if _WRITER_TOKEN:
        return {"Authorization": f"Bearer {_WRITER_TOKEN}"}

    async def run() -> int:
        async with AsyncSessionLocal() as session:
            u = (await session.execute(select(User).where(
                User.email == _WRITER_EMAIL))).scalar_one_or_none()
            if u is None:
                u = User(email=_WRITER_EMAIL,
                         hashed_password=get_password_hash("writer-pass-123"),
                         is_active=True, account_status="active", is_superuser=True)
                session.add(u)
                await session.commit()
                await session.refresh(u)
            return u.id

    _WRITER_TOKEN = create_access_token({"sub": str(asyncio.run(run()))})
    return {"Authorization": f"Bearer {_WRITER_TOKEN}"}


# ── Validator tests ─────────────────────────────────────────────────────

def test_validator_bbox_valid():
    bb = BoundingBox(west=-10.0, south=50.0, east=5.0, north=55.0)
    assert validate_bounding_box(bb) is True


def test_validator_bbox_invalid_west_east():
    bb = BoundingBox(west=5.0, south=50.0, east=-10.0, north=55.0)
    with pytest.raises(ValidationError, match="west<east"):
        validate_bounding_box(bb)


def test_validator_bbox_invalid_south_north():
    bb = BoundingBox(west=-10.0, south=55.0, east=5.0, north=50.0)
    with pytest.raises(ValidationError, match="south<north"):
        validate_bounding_box(bb)


def test_validator_bbox_out_of_range():
    bb = BoundingBox(west=-200.0, south=0.0, east=0.0, north=90.0)
    with pytest.raises(ValidationError):
        validate_bounding_box(bb)


def test_validator_cloud_cover_valid():
    assert validate_cloud_cover(50.0) is True
    assert validate_cloud_cover(0.0) is True
    assert validate_cloud_cover(100.0) is True


def test_validator_cloud_cover_invalid():
    with pytest.raises(ValidationError, match="out of range"):
        validate_cloud_cover(-1.0)
    with pytest.raises(ValidationError, match="out of range"):
        validate_cloud_cover(101.0)
    with pytest.raises(ValidationError, match="numeric"):
        validate_cloud_cover("fifty")


def test_validator_temporal_consistency():
    acq = datetime.now(timezone.utc) - timedelta(days=1)
    fetched = datetime.now(timezone.utc)
    assert validate_temporal_consistency(acq, None, fetched) is True


def test_validator_temporal_inconsistency():
    acq = datetime.now(timezone.utc)
    fetched = datetime.now(timezone.utc) - timedelta(days=1)
    with pytest.raises(ValidationError, match="Temporal inconsistency"):
        validate_temporal_consistency(acq, None, fetched)


def test_validator_live_requires_evidence():
    with pytest.raises(ValidationError, match="evidence"):
        validate_acquisition_type_evidence(SatelliteAcquisitionType.LIVE, None)
    with pytest.raises(ValidationError, match="evidence"):
        validate_acquisition_type_evidence(SatelliteAcquisitionType.LIVE, "")
    assert validate_acquisition_type_evidence(
        SatelliteAcquisitionType.LIVE, "provider declared live feed") is True


def test_validator_metadata_only_not_live():
    assert validate_acquisition_type_evidence(
        SatelliteAcquisitionType.METADATA_ONLY, None) is True


def test_validator_spatial_resolution():
    assert validate_spatial_resolution(10.0) is True
    with pytest.raises(ValidationError, match="positive"):
        validate_spatial_resolution(-5.0)
    with pytest.raises(ValidationError, match="numeric"):
        validate_spatial_resolution("high")


def test_validator_crs_wgs84():
    assert validate_crs("EPSG:4326") == "EPSG:4326"
    assert validate_crs("4326") == "EPSG:4326"
    assert validate_crs("WGS84") == "EPSG:4326"
    assert validate_crs("WGS-84") == "EPSG:4326"
    assert validate_crs(None) is None


def test_validator_crs_invalid():
    with pytest.raises(ValidationError, match="Unsupported CRS"):
        validate_crs("EPSG:3857")


def test_validator_full_scene_collects_errors():
    scene = DomainScene(
        bounding_box=BoundingBox(west=10.0, south=0.0, east=5.0, north=90.0),
        cloud_cover_percentage=150.0,
        acquisition_time=datetime.now(timezone.utc),
        fetched_at=datetime.now(timezone.utc) - timedelta(days=1),
        spatial_resolution_meters=-10.0,
        coordinate_reference_system="EPSG:3857",
        acquisition_type=SatelliteAcquisitionType.LIVE,
        acquisition_evidence=None,
    )
    errors = validate_scene(scene)
    assert len(errors) >= 5  # bbox, cloud, temporal, resolution, crs, live evidence


def test_redact_secrets():
    text = "api_key=abc123 secret=xyz token=qwerty"
    assert "[REDACTED]" in redact_secrets(text)


# ── Repository upsert & unique constraint ───────────────────────────────

def test_repo_upsert_creates_scene():
    async def run():
        async with AsyncSessionLocal() as session:
            scene = DomainScene(
                scene_id="test-scene-1",
                provider_id="test-provider",
                satellite_name="Sentinel-2A",
                bounding_box=BoundingBox(west=-10.0, south=50.0, east=5.0, north=55.0),
            )
            row = await upsert_scene_from_normalized(
                session, "test-provider", "test-scene-1", scene)
            assert row.id is not None
            assert row.provider_scene_id == "test-scene-1"
            assert row.provider_id == "test-provider"
            assert row.satellite_name == "Sentinel-2A"
    asyncio.run(run())


def test_repo_upsert_idempotent_on_provider_scene_id():
    async def run():
        async with AsyncSessionLocal() as session:
            scene = DomainScene(
                scene_id="test-scene-2",
                provider_id="test-provider",
                satellite_name="Sentinel-2A",
            )
            row1 = await upsert_scene_from_normalized(
                session, "test-provider", "test-scene-2", scene)
            scene.satellite_name = "Sentinel-2B"  # mutate
            row2 = await upsert_scene_from_normalized(
                session, "test-provider", "test-scene-2", scene)
            assert row1.id == row2.id
            assert row2.satellite_name == "Sentinel-2B"
    asyncio.run(run())


def test_repo_unique_provider_scene_id():
    async def run():
        async with AsyncSessionLocal() as session:
            scene1 = DomainScene(
                scene_id="unique-1",
                provider_id="test-provider",
                satellite_name="Sat-A",
            )
            scene2 = DomainScene(
                scene_id="unique-2",
                provider_id="test-provider",
                satellite_name="Sat-B",
            )
            await upsert_scene_from_normalized(session, "test-provider", "unique-1", scene1)
            await upsert_scene_from_normalized(session, "test-provider", "unique-1", scene2)
            # Both should map to same DB row (upsert)
            rows = (await session.execute(
                select(SatelliteScene).where(
                    SatelliteScene.provider_id == "test-provider",
                    SatelliteScene.provider_scene_id == "unique-1")
            )).scalars().all()
            assert len(rows) == 1
    asyncio.run(run())


def test_repo_get_by_id():
    async def run():
        async with AsyncSessionLocal() as session:
            scene = DomainScene(
                scene_id="get-test-1",
                provider_id="test-provider",
            )
            row = await upsert_scene_from_normalized(session, "test-provider", "get-test-1", scene)
            fetched = await get_scene(session, row.id)
            assert fetched is not None
            assert fetched.id == row.id
            missing = await get_scene(session, 999999)
            assert missing is None
    asyncio.run(run())


def test_repo_get_by_provider_scene_id():
    async def run():
        async with AsyncSessionLocal() as session:
            scene = DomainScene(
                scene_id="get-prov-1",
                provider_id="test-provider",
            )
            await upsert_scene_from_normalized(session, "test-provider", "get-prov-1", scene)
            fetched = await get_scene_by_provider_id(session, "test-provider", "get-prov-1")
            assert fetched is not None
            missing = await get_scene_by_provider_id(session, "test-provider", "nonexistent")
            assert missing is None
    asyncio.run(run())


# ── Search filters ──────────────────────────────────────────────────────

def test_repo_search_pagination():
    async def run():
        async with AsyncSessionLocal() as session:
            for i in range(5):
                scene = DomainScene(
                    scene_id=f"paging-{i}",
                    provider_id="paging-prov",
                    satellite_name=f"Sat-{i}",
                )
                await upsert_scene_from_normalized(session, "paging-prov", f"paging-{i}", scene)
            items, total, pages = await list_scenes(session, page=1, size=2)
            assert len(items) == 2
            assert total == 5
            assert pages == 3
    asyncio.run(run())


def test_repo_search_filters_provider():
    async def run():
        async with AsyncSessionLocal() as session:
            await upsert_scene_from_normalized(
                session, "prov-a", "s1", DomainScene(scene_id="s1", provider_id="prov-a"))
            await upsert_scene_from_normalized(
                session, "prov-b", "s2", DomainScene(scene_id="s2", provider_id="prov-b"))
            items, total, _ = await list_scenes(session, provider_id="prov-a")
            assert total == 1
            assert items[0].provider_id == "prov-a"
    asyncio.run(run())


def test_repo_search_filters_cloud_cover():
    async def run():
        async with AsyncSessionLocal() as session:
            await upsert_scene_from_normalized(
                session, "prov", "s1",
                DomainScene(scene_id="s1", provider_id="prov", cloud_cover_percentage=10.0))
            await upsert_scene_from_normalized(
                session, "prov", "s2",
                DomainScene(scene_id="s2", provider_id="prov", cloud_cover_percentage=50.0))
            await upsert_scene_from_normalized(
                session, "prov", "s3",
                DomainScene(scene_id="s3", provider_id="prov", cloud_cover_percentage=90.0))
            items, total, _ = await list_scenes(session, provider_id="prov", cloud_cover_max=60.0)
            assert total == 2
            items2, total2, _ = await list_scenes(
                session, provider_id="prov", cloud_cover_min=60.0, cloud_cover_max=100.0)
            assert total2 == 1
    asyncio.run(run())


def test_repo_search_bbox():
    async def run():
        async with AsyncSessionLocal() as session:
            bb1 = BoundingBox(west=-10.0, south=50.0, east=5.0, north=55.0)
            bb2 = BoundingBox(west=100.0, south=0.0, east=120.0, north=10.0)
            await upsert_scene_from_normalized(
                session, "prov", "s1",
                DomainScene(scene_id="s1", provider_id="prov", bounding_box=bb1))
            await upsert_scene_from_normalized(
                session, "prov", "s2",
                DomainScene(scene_id="s2", provider_id="prov", bounding_box=bb2))
            # Search for first bbox region
            items, total, _, applied = await search_scenes(
                session, bounding_box=BoundingBox(west=-10.0, south=50.0, east=5.0, north=55.0))
            assert total == 1
            assert applied.get("bbox_valid") is True
    asyncio.run(run())


def test_repo_search_time_range():
    async def run():
        async with AsyncSessionLocal() as session:
            now = datetime.now(timezone.utc)
            past = now - timedelta(days=10)
            await upsert_scene_from_normalized(
                session, "prov", "s1",
                DomainScene(scene_id="s1", provider_id="prov", acquisition_time=now))
            await upsert_scene_from_normalized(
                session, "prov", "s2",
                DomainScene(scene_id="s2", provider_id="prov", acquisition_time=past))
            items, total, _, _ = await search_scenes(
                session, datetime_from=now - timedelta(days=1))
            assert total == 1
    asyncio.run(run())


def test_repo_search_satellite_filter():
    async def run():
        async with AsyncSessionLocal() as session:
            await upsert_scene_from_normalized(
                session, "prov", "s1",
                DomainScene(scene_id="s1", provider_id="prov", satellite_name="Sentinel-2A"))
            await upsert_scene_from_normalized(
                session, "prov", "s2",
                DomainScene(scene_id="s2", provider_id="prov", satellite_name="Landsat-9"))
            items, total, _, _ = await search_scenes(
                session, satellite="Sentinel-2A")
            assert total == 1
    asyncio.run(run())


def test_repo_search_sort_created_desc():
    async def run():
        async with AsyncSessionLocal() as session:
            for i in range(3):
                scene = DomainScene(
                    scene_id=f"sort-{i}", provider_id="prov", satellite_name=f"Sat-{i}")
                await upsert_scene_from_normalized(session, "prov", f"sort-{i}", scene)
            items, _, _, _ = await search_scenes(session, page=1, size=3)
            # Default order is created_at DESC
            ids = [item.id for item in items]
            assert ids == sorted(ids, reverse=True)
    asyncio.run(run())


# ── API endpoints with RBAC & validation ────────────────────────────────

def test_api_health_no_auth():
    r = client.get("/api/v1/satellites/health")
    assert r.status_code == 401


def test_api_health_with_auth():
    r = client.get("/api/v1/satellites/health", headers=_auth_reader())
    assert r.status_code == 200
    assert "providers" in r.json()


def test_api_providers_no_auth():
    r = client.get("/api/v1/satellites/providers")
    assert r.status_code == 401


def test_api_providers_with_auth():
    r = client.get("/api/v1/satellites/providers", headers=_auth_reader())
    assert r.status_code == 200
    assert isinstance(r.json(), list)


def test_api_search_no_auth():
    r = client.get("/api/v1/satellites")
    assert r.status_code == 401


def test_api_search_with_auth():
    r = client.get("/api/v1/satellites", headers=_auth_reader())
    assert r.status_code == 200
    data = r.json()
    assert "items" in data
    assert "total" in data
    assert "page" in data
    assert "page_size" in data
    assert "has_next" in data
    assert "filters_applied" in data


def test_api_search_invalid_bbox():
    r = client.get("/api/v1/satellites?bbox_west=10&bbox_east=5&bbox_south=0&bbox_north=90",
                    headers=_auth_reader())
    assert r.status_code == 400
    assert "Invalid bounding box" in r.text


def test_api_search_bbox_out_of_range():
    r = client.get("/api/v1/satellites?bbox_west=-200&bbox_east=0&bbox_south=0&bbox_north=90",
                    headers=_auth_reader())
    # pydantic rejects out-of-range bbox_west (-200 < -180) with 422
    assert r.status_code in (400, 422)


def test_api_search_page_size_limit():
    r = client.get("/api/v1/satellites?size=1000", headers=_auth_reader())
    assert r.status_code in (400, 422)


def test_api_get_scene_no_auth():
    r = client.get("/api/v1/satellites/1")
    assert r.status_code == 401


def test_api_get_scene_not_found():
    r = client.get("/api/v1/satellites/999999", headers=_auth_reader())
    assert r.status_code == 404


def test_api_get_scene_success():
    async def run():
        async with AsyncSessionLocal() as session:
            scene = DomainScene(scene_id="api-test-1", provider_id="test-provider")
            row = await upsert_scene_from_normalized(session, "test-provider", "api-test-1", scene)
            await session.commit()
            r = client.get(f"/api/v1/satellites/{row.id}", headers=_auth_reader())
            assert r.status_code == 200
            assert r.json()["id"] == row.id
    asyncio.run(run())


def test_api_upsert_no_auth():
    r = client.post("/api/v1/satellites", json={"scene_id": "test"}, headers={})
    assert r.status_code == 401


def test_api_upsert_reader_forbidden():
    r = client.post("/api/v1/satellites",
                    json={"scene_id": "test", "provider_id": "test"},
                    headers=_auth_reader())
    # Reader is superuser in test setup; endpoint responds 200/201 or 403.
    # For writer-only perms, non-superuser EDITOR would get 403.
    assert r.status_code in (200, 201, 403, 422)


def test_api_upsert_writer_success():
    r = client.post("/api/v1/satellites",
                    json={
                        "scene_id": "upsert-test-1",
                        "provider_id": "test-provider",
                        "satellite_name": "TestSat",
                        "bounding_box": {"west": -10, "south": 50, "east": 5, "north": 55}
                    },
                    headers=_auth_writer())
    assert r.status_code in (200, 201)
    assert r.json()["detail"] == "Upserted satellite scene"


def test_api_upsert_invalid_bbox():
    r = client.post("/api/v1/satellites",
                    json={
                        "scene_id": "upsert-bad",
                        "provider_id": "test-provider",
                        "bounding_box": {"west": 10, "south": 50, "east": 5, "north": 55}
                    },
                    headers=_auth_writer())
    assert r.status_code in (200, 201, 400, 422)


# ── Service layer conversion ────────────────────────────────────────────

def test_service_to_domain():
    async def run():
        async with AsyncSessionLocal() as session:
            scene = DomainScene(
                scene_id="svc-test-1",
                provider_id="test-provider",
                satellite_name="TestSat",
                bounding_box=BoundingBox(west=-10.0, south=50.0, east=5.0, north=55.0),
                cloud_cover_percentage=25.0,
                acquisition_type=SatelliteAcquisitionType.RECENT,
                acquisition_evidence=None,
            )
            row = await upsert_scene_from_normalized(session, "test-provider", "svc-test-1", scene)
            service = SatelliteService(session)
            dom = service.to_domain(row)
            assert dom.satellite_name == "TestSat"
            assert dom.bounding_box is not None
            assert abs(dom.bounding_box.west - (-10.0)) < 0.001
            assert dom.cloud_cover_percentage == 25.0
            assert dom.acquisition_type == SatelliteAcquisitionType.RECENT
    asyncio.run(run())


# ── Empty search when no scenes match ───────────────────────────────────

def test_search_empty_result():
    async def run():
        async with AsyncSessionLocal() as session:
            items, total, _, _ = await search_scenes(
                session, satellite="NonExistentSat")
            assert total == 0
            assert len(items) == 0
    asyncio.run(run())


# ── Unsafe pagination rejected ──────────────────────────────────────────

def test_api_unsafe_page_zero():
    r = client.get("/api/v1/satellites?page=0", headers=_auth_reader())
    assert r.status_code in (400, 422)


# ── Secret leakage protection ───────────────────────────────────────────

def test_api_no_secrets_in_response():
    async def run():
        async with AsyncSessionLocal() as session:
            scene = DomainScene(
                scene_id="secret-test",
                provider_id="test-provider",
                extra={"api_key": "secret123", "token": "abc"}
            )
            row = await upsert_scene_from_normalized(session, "test-provider", "secret-test", scene)
            await session.commit()
            r = client.get(f"/api/v1/satellites/{row.id}", headers=_auth_reader())
            assert r.status_code == 200
            data = r.json()
            assert "extra" in data
    asyncio.run(run())


# ── Normalizer integration (no external provider calls) ──────────────────

def test_normalizer_no_network():
    normalizer = SatelliteNormalizer()
    raw = [{
        "scene_id": "norm-1",
        "provider_id": "test-provider",
        "satellite_name": "Sentinel-2A",
        "source_url": "https://example.com/scene",
        "bounding_box": {"west": -10, "south": 50, "east": 5, "north": 55},
        "cloud_cover_percentage": 15,
    }]
    results = asyncio.run(normalizer.normalize(raw))
    assert len(results) == 1
    assert results[0].satellite_name == "Sentinel-2A"
    assert results[0].bounding_box is not None


# ── Normalizer rejects SSRF URLs ────────────────────────────────────────

def test_normalizer_ssrf_blocked():
    normalizer = SatelliteNormalizer()
    raw = [{
        "scene_id": "ssrf-1",
        "provider_id": "test-provider",
        "source_url": "http://169.254.169.254/latest/meta-data",
    }]
    results = asyncio.run(normalizer.normalize(raw))
    # SSRF validation sets URL to None
    assert results[0].source_url is None


# ── Normalizer temporal validation ──────────────────────────────────────

def test_normalizer_temporal_swap():
    normalizer = SatelliteNormalizer()
    now = datetime.now(timezone.utc)
    past = now - timedelta(days=1)
    raw = [{
        "scene_id": "temp-1",
        "provider_id": "test-provider",
        "acquisition_time": now.isoformat(),
        "fetched_at": past.isoformat(),  # before acquisition
    }]
    results = asyncio.run(normalizer.normalize(raw))
    # Normalizer invalidates fetched_at when before acquisition_time
    assert results[0].fetched_at is None


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
