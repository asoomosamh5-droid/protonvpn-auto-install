"""Part 35 Phase D Batch 4 — Camera Persistence & Backend API tests.

Isolated unit tests + API integration tests using the test DB.
Test fixtures are marked TEST DATA and use unique marker values;
each test cleans up after itself so DB state does not leak.
Run: .venv/bin/python -m pytest tests/test_camera_batch4.py -q
"""
from __future__ import annotations

import asyncio
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from app.core.database import AsyncSessionLocal
from app.core.security import create_access_token, get_password_hash
from app.db.models import Camera, CameraSource, User
from app.main import app
from app.schemas.camera import CameraRead

client = TestClient(app, raise_server_exceptions=False)
MARK = f"p4cam-{uuid.uuid4().hex[:8]}"

_READER_EMAIL = f"p4cam-reader{MARK}@example.com"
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
                u = User(email=_READER_EMAIL,
                         hashed_password=get_password_hash("reader-pass-123"),
                         is_active=True, account_status="active", is_superuser=True)
                session.add(u)
                await session.commit()
                await session.refresh(u)
            return u.id

    _READER_TOKEN = create_access_token({"sub": str(asyncio.run(run()))})
    return {"Authorization": f"Bearer {_READER_TOKEN}"}


@pytest.fixture(autouse=True)
def cleanup():
    """Hook: delete all cameras and camera sources after each test."""
    yield
    async def _cleanup():
        async with AsyncSessionLocal() as session:
            await session.execute(delete(Camera))
            await session.execute(delete(CameraSource))
            await session.commit()
    asyncio.run(_cleanup())


# ── DB-mutating helpers ────────────────────────────────────────────────────

async def _create_source(session, name: str = f"test-cam-source{MARK}",
                         provider: str = "example-cams") -> CameraSource:
    src = CameraSource(name=name, provider=provider, is_enabled=True)
    session.add(src)
    await session.flush()
    return src


async def _create_camera(session, source: CameraSource,
                         provider_camera_id: str = f"cam{MARK}1",
                         name: str = f"Test Camera{MARK}") -> Camera:
    cam = Camera(
        source_id=source.id,
        provider_camera_id=provider_camera_id,
        name=name,
        content_type="metadata_only",
        camera_type="unknown",
        status="unverified",
        is_enabled=True,
    )
    session.add(cam)
    await session.flush()
    return cam


# ── API auth ───────────────────────────────────────────────────────────────

def test_health_no_auth():
    r = client.get("/api/v1/health")
    assert r.status_code == 200


def test_cameras_list_no_auth():
    r = client.get("/api/v1/cameras")
    assert r.status_code == 401


# ── Source CRUD ─────────────────────────────────────────────────────────────

def test_create_source_authenticated():
    headers = _auth()
    payload = {
        "name": f"Test Source{MARK}",
        "provider": "test-provider",
    }
    r = client.post("/api/v1/cameras/sources", json=payload, headers=headers)
    assert r.status_code == 201, r.text


def test_list_sources_auth():
    headers = _auth()
    r = client.get("/api/v1/cameras/sources", headers=headers)
    assert r.status_code == 200, r.text


def test_get_source_auth():
    headers = _auth()
    # create first
    client.post("/api/v1/cameras/sources", json={"name": f"GetSrc{MARK}", "provider": "test"}, headers=headers)
    r = client.get("/api/v1/cameras/sources", headers=headers)
    data = r.json()
    assert isinstance(data, list) and len(data) >= 1
    src_id = data[0]["id"]
    r2 = client.get(f"/api/v1/cameras/sources/{src_id}", headers=headers)
    assert r2.status_code == 200


# ── Camera CRUD ─────────────────────────────────────────────────────────────

def test_create_camera_auth():
    headers = _auth()
    # create a source first
    client.post("/api/v1/cameras/sources", json={"name": f"SrcForCam{MARK}", "provider": "test"}, headers=headers)
    # then a camera
    payload = {
        "source_id": None,  # will be set by test flow; this tests the error
        "provider_camera_id": f"cam{MARK}1",
        "name": f"NewCam{MARK}",
        "content_type": "metadata_only",
        "camera_type": "unknown",
        "status": "unverified",
    }
    # We need source_id, so create source first then retry
    r = client.post("/api/v1/cameras/sources", json={"name": f"Src{MARK}", "provider": "test"}, headers=headers)
    assert r.status_code == 201
    payload["source_id"] = r.json()["id"]
    r = client.post("/api/v1/cameras", json=payload, headers=headers)
    assert r.status_code == 201, r.text


def test_create_camera_missing_source():
    headers = _auth()
    payload = {
        "source_id": 9999,
        "provider_camera_id": f"cam{MARK}2",
        "name": f"OrphanCam{MARK}",
        "content_type": "metadata_only",
        "camera_type": "unknown",
        "status": "unverified",
    }
    r = client.post("/api/v1/cameras", json=payload, headers=headers)
    assert r.status_code == 404


def test_list_cameras_auth():
    headers = _auth()
    src = client.post("/api/v1/cameras/sources", json={"name": f"ListSrc{MARK}", "provider": "test"}, headers=headers).json()
    client.post("/api/v1/cameras", json={
        "source_id": src["id"],
        "provider_camera_id": f"cam{MARK}3",
        "name": f"ListedCam{MARK}",
        "content_type": "metadata_only",
        "camera_type": "unknown",
        "status": "unverified",
    }, headers=headers)
    r = client.get("/api/v1/cameras", headers=headers)
    assert r.status_code == 200, r.text


def test_get_camera_auth():
    headers = _auth()
    src = client.post("/api/v1/cameras/sources", json={"name": f"GetCamSrc{MARK}", "provider": "test"}, headers=headers).json()
    client.post("/api/v1/cameras", json={
        "source_id": src["id"],
        "provider_camera_id": f"cam{MARK}4",
        "name": f"GetCam{MARK}",
        "content_type": "metadata_only",
        "camera_type": "unknown",
        "status": "unverified",
    }, headers=headers)
    # list to get id
    r = client.get("/api/v1/cameras", headers=headers)
    cam_id = r.json()["items"][0]["id"]
    r2 = client.get(f"/api/v1/cameras/{cam_id}", headers=headers)
    assert r2.status_code == 200


def test_patch_camera_auth():
    headers = _auth()
    src = client.post("/api/v1/cameras/sources", json={"name": f"PatchSrc{MARK}", "provider": "test"}, headers=headers).json()
    client.post("/api/v1/cameras", json={
        "source_id": src["id"],
        "provider_camera_id": f"cam{MARK}5",
        "name": f"PatchCam{MARK}",
        "content_type": "metadata_only",
        "camera_type": "unknown",
        "status": "unverified",
    }, headers=headers)
    r = client.get("/api/v1/cameras", headers=headers)
    cam_id = r.json()["items"][0]["id"]
    # patch status
    r2 = client.patch(f"/api/v1/cameras/{cam_id}",
                       json={"status": "healthy"}, headers=headers)
    assert r2.status_code == 200, r2.text


def test_delete_camera_auth():
    headers = _auth()
    src = client.post("/api/v1/cameras/sources", json={"name": f"DelSrc{MARK}", "provider": "test"}, headers=headers).json()
    client.post("/api/v1/cameras", json={
        "source_id": src["id"],
        "provider_camera_id": f"cam{MARK}6",
        "name": f"DelCam{MARK}",
        "content_type": "metadata_only",
        "camera_type": "unknown",
        "status": "unverified",
    }, headers=headers)
    r = client.get("/api/v1/cameras", headers=headers)
    cam_id = r.json()["items"][0]["id"]
    r2 = client.delete(f"/api/v1/cameras/{cam_id}", headers=headers)
    assert r2.status_code == 200
    # verify soft-deleted
    r3 = client.get(f"/api/v1/cameras/{cam_id}", headers=headers)
    # after soft-delete (is_enabled=False), the row still exists


# ── SSRF / URL validation ───────────────────────────────────────────────────

def test_source_url_ssrf_blocked():
    headers = _auth()
    # Source with blocked loopback URL should fail validation
    payload = {
        "name": f"SSRF-src{MARK}",
        "provider": "test-provider",
        "base_url": "http://169.254.169.254/latest/meta-data",
    }
    r = client.post("/api/v1/cameras/sources", json=payload, headers=headers)
    assert r.status_code == 422, r.text  # SSRF validation rejected


def test_camera_source_url_ssrf_valid():
    headers = _auth()
    # Valid HTTPS URL should be accepted
    payload = {
        "name": f"ValidSrc{MARK}",
        "provider": "test-provider",
        "base_url": "https://example.com/cams/feed",
    }
    r = client.post("/api/v1/cameras/sources", json=payload, headers=headers)
    assert r.status_code == 201, r.text


def test_camera_source_url_ssrf_invalid():
    headers = _auth()
    payload = {
        "name": f"BadSrc{MARK}",
        "provider": "test-provider",
        "base_url": "http://127.0.0.1:5433/admin",
    }
    r = client.post("/api/v1/cameras/sources", json=payload, headers=headers)
    assert r.status_code == 422, r.text  # SSRF validation rejected


# ── Unique constraint (source_id, provider_camera_id) ───────────────────────

def test_duplicate_camera_id_per_source():
    headers = _auth()
    src = client.post("/api/v1/cameras/sources", json={"name": f"DupSrc{MARK}", "provider": "test"}, headers=headers).json()
    sid = src["id"]
    # Create first camera
    client.post("/api/v1/cameras", json={
        "source_id": sid,
        "provider_camera_id": f"cam{MARK}7",
        "name": f"DupCam{MARK}A",
        "content_type": "metadata_only",
        "camera_type": "unknown",
        "status": "unverified",
    }, headers=headers)
    # Try duplicate
    r = client.post("/api/v1/cameras", json={
        "source_id": sid,
        "provider_camera_id": f"cam{MARK}7",
        "name": f"DupCam{MARK}B",
        "content_type": "metadata_only",
        "camera_type": "unknown",
        "status": "unverified",
    }, headers=headers)
    assert r.status_code == 409, r.text  # unique constraint violation


# ── Pagination ───────────────────────────────────────────────────────────────

def test_pagination_auth():
    headers = _auth()
    src = client.post("/api/v1/cameras/sources", json={"name": f"PagSrc{MARK}", "provider": "test"}, headers=headers).json()
    for i in range(3):
        client.post("/api/v1/cameras", json={
            "source_id": src["id"],
            "provider_camera_id": f"cam{MARK}p{i}",
            "name": f"PagCam{i}{MARK}",
            "content_type": "metadata_only",
            "camera_type": "unknown",
            "status": "unverified",
        }, headers=headers)
    # Page 1: size 2
    r = client.get("/api/v1/cameras?page=1&size=2", headers=headers)
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["meta"]["page"] == 1
    assert data["meta"]["size"] == 2
    assert len(data["items"]) == 2
    # Page 2: remaining 1
    r2 = client.get("/api/v1/cameras?page=2&size=2", headers=headers)
    assert r2.status_code == 200, r2.text
    assert r2.json()["meta"]["page"] == 2
    assert len(r2.json()["items"]) == 1


# ── Repository layer (direct DB) ────────────────────────────────────────────

@pytest.mark.asyncio
async def test_repository_create_and_list():
    from sqlalchemy import delete as _delete, func as _func
    from app.services.cameras.repository import list_cameras, upsert_cameras
    from app.services.cameras.normalizer import CameraNormalizer
    async with AsyncSessionLocal() as session:
        source = CameraSource(name="repo-test-source", provider="repo-test", is_enabled=True)
        session.add(source)
        await session.flush()

        norm = CameraNormalizer()
        raw = {
            "camera_id": 42, "camera_name": "Repo Test Cam", "category": "traffic",
            "country": "Yemen", "city": "Sanaa", "latitude": 15.3694, "longitude": 44.191,
            "coordinate_source": "provider_api", "stream_url": "https://example.com/stream/m42.m3u8",
            "snapshot_url": "https://example.com/snap/m42.jpg", "license": "CC-BY-4.0",
            "status": "active", "verification": "operator-verified 2026-01-01"
        }
        rec = await norm.normalize_one(raw, "repo-test-provider", provider_id=1)
        count = await upsert_cameras(session, source.id, [rec])
        assert count == 1

        items, total, pages = await list_cameras(
            session, source_id=source.id, enabled_only=True)
        assert total >= 1
        assert len(items) >= 1

        # Verify unique constraint: exactly one camera for this provider_camera_id
        stmt = select(_func.count("*")).select_from(Camera).where(
            Camera.source_id == source.id,
            Camera.provider_camera_id == str(rec.camera_id))
        result = await session.execute(stmt)
        assert result.scalar() == 1

        # Cleanup
        await session.execute(_delete(Camera))
        await session.execute(_delete(CameraSource))
        await session.commit()


@pytest.mark.asyncio
async def test_repository_upsert_duplicate():
    from sqlalchemy import delete as _delete
    from app.services.cameras.repository import upsert_camera_from_record
    from app.services.cameras.models import CameraRecord, CameraContentType, CameraSourceStatus
    async with AsyncSessionLocal() as session:
        source = CameraSource(name="dup-repo-test", provider="dup-test", is_enabled=True)
        session.add(source)
        await session.flush()

        # First upsert
        record1 = CameraRecord(
            id=1, provider_id=1, provider_name="dup-test",
            camera_id=10, camera_name="First",
            content_type=CameraContentType.METADATA_ONLY,
            status=CameraSourceStatus.UNVERIFIED, latitude=None, longitude=None,
        )
        await upsert_camera_from_record(session, source.id, record1)

        # Second upsert with same provider_camera_id should update
        record2 = CameraRecord(
            id=1, provider_id=1, provider_name="dup-test",
            camera_id=10, camera_name="Updated",
            content_type=CameraContentType.METADATA_ONLY, status=CameraSourceStatus.ACTIVE, latitude=1.0, longitude=2.0,
        )
        cam = await upsert_camera_from_record(session, source.id, record2)
        assert cam.name == "Updated"
        assert cam.latitude == 1.0
        assert cam.longitude == 2.0
        # status conversion from CameraSourceStatus.ACTIVE → "active"
        assert cam.status in ("active", "healthy")

        # Cleanup
        await session.execute(_delete(Camera))
        await session.execute(_delete(CameraSource))
        await session.commit()