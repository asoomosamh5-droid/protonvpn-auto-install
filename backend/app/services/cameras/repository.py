"""Part 35 Phase D Batch 4 — Camera repository layer.

Persists CameraRecord / CameraSource data to the database. All coordinate
and URL validation reuses the existing Batch 2 Normalizer and SSRF guards;
nothing is invented and nothing is silently fixed-up.

The repository is a thin async data-access layer: the API routers own
authentication/permission decisions and call these functions with an
already-open session.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import List, Optional

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.db.models import Camera, CameraSource
from app.services.cameras.models import CameraRecord


def _now() -> datetime:
    return datetime.now(timezone.utc)


# ---------------------------------------------------------------------------
# CameraSource repository
# ---------------------------------------------------------------------------

async def get_source(session, source_id: int) -> Optional[CameraSource]:
    """Return a CameraSource by primary key, or None."""
    stmt = select(CameraSource).where(CameraSource.id == source_id)
    result = await session.execute(stmt)
    return result.scalar_one_or_none()


async def list_sources(
    session,
    *,
    enabled_only: bool = False,
    provider: Optional[str] = None,
) -> List[CameraSource]:
    """List CameraSources, optionally filtered by provider / enabled."""
    stmt = select(CameraSource).order_by(CameraSource.id)
    if enabled_only:
        stmt = stmt.where(CameraSource.is_enabled.is_(True))
    if provider:
        stmt = stmt.where(CameraSource.provider == provider)
    result = await session.execute(stmt)
    return list(result.scalars().all())


async def count_cameras_for_source(session, source_id: int) -> int:
    """Count cameras registered under a source."""
    stmt = select(Camera).where(Camera.source_id == source_id)
    result = await session.execute(stmt)
    return len(result.scalars().all())


# ---------------------------------------------------------------------------
# Camera repository
# ---------------------------------------------------------------------------

async def get_camera(session, camera_id: int) -> Optional[Camera]:
    """Return a Camera by primary key (source eagerly loaded), or None."""
    stmt = (
        select(Camera)
        .options(selectinload(Camera.source))
        .where(Camera.id == camera_id)
    )
    result = await session.execute(stmt)
    return result.scalar_one_or_none()


async def get_camera_by_provider_id(
    session, source_id: int, provider_camera_id: str
) -> Optional[Camera]:
    """Return a Camera by (source_id, provider_camera_id), or None."""
    stmt = (
        select(Camera)
        .options(selectinload(Camera.source))
        .where(
            Camera.source_id == source_id,
            Camera.provider_camera_id == provider_camera_id,
        )
    )
    result = await session.execute(stmt)
    return result.scalar_one_or_none()


async def list_cameras(
    session,
    *,
    source_id: Optional[int] = None,
    provider: Optional[str] = None,
    content_type: Optional[str] = None,
    status: Optional[str] = None,
    enabled_only: bool = True,
    with_coordinates: bool = False,
    country_code: Optional[str] = None,
    region: Optional[str] = None,
    camera_type: Optional[str] = None,
    page: int = 1,
    size: int = 20,
):
    """List cameras with filters and pagination.

    Returns (items, total, pages). Coordinate filters only match rows with
    both latitude and longitude populated — no coordinate is ever invented.
    """
    stmt = select(Camera).options(selectinload(Camera.source))
    count_stmt = select(Camera)

    filters = []
    if source_id is not None:
        filters.append(Camera.source_id == source_id)
    if content_type:
        filters.append(Camera.content_type == content_type)
    if status:
        filters.append(Camera.status == status)
    if enabled_only:
        filters.append(Camera.is_enabled.is_(True))
    if with_coordinates:
        filters.append(Camera.latitude.isnot(None))
        filters.append(Camera.longitude.isnot(None))
    if country_code:
        filters.append(Camera.country_code == country_code)
    if region:
        filters.append(Camera.region == region)
    if camera_type:
        filters.append(Camera.camera_type == camera_type)

    for f in filters:
        stmt = stmt.where(f)
        count_stmt = count_stmt.where(f)

    if provider:
        stmt = stmt.join(CameraSource, Camera.source_id == CameraSource.id).where(
            CameraSource.provider == provider)
        count_stmt = count_stmt.join(CameraSource, Camera.source_id == CameraSource.id).where(
            CameraSource.provider == provider)

    total = len((await session.execute(count_stmt)).scalars().all())

    pages = (total + size - 1) // size if size > 0 else 1
    offset = (page - 1) * size if page >= 1 else 0
    stmt = stmt.order_by(Camera.id).offset(offset).limit(size)
    result = await session.execute(stmt)
    items = list(result.scalars().all())
    return items, total, pages


async def upsert_camera_from_record(
    session, source_id: int, record: CameraRecord
) -> Camera:
    """Persist a normalized CameraRecord as a Camera row.

    Uses the (source_id, provider_camera_id) unique constraint as the upsert
    key. New rows start unverified; existing rows keep their id and update
    the mutable fields. Coordinates/URLs are taken verbatim from the
    normalized record (already SSRF + coordinate validated upstream).
    """
    provider_camera_id = str(record.camera_id) if record.camera_id is not None else record.id
    existing = await get_camera_by_provider_id(session, source_id, provider_camera_id)
    name = record.camera_name or ""
    content_type = record.content_type.value if record.content_type else "metadata_only"
    camera_type = record.category.value if record.category else "unknown"
    status = record.status.value if record.status else "unverified"

    if existing is None:
        cam = Camera(
            source_id=source_id,
            provider_camera_id=provider_camera_id,
            name=name,
            description=record.description,
            source_url=record.source_url,
            metadata_url=None,
            content_type=content_type,
            camera_type=camera_type,
            latitude=record.latitude,
            longitude=record.longitude,
            location_name=record.city or record.region,
            country_code=None,
            region=record.region,
            status=status,
            verification_status=record.verification,
            last_checked_at=record.last_checked_at,
            last_seen_at=record.last_updated_at,
            is_enabled=True,
            cam_metadata=dict(record.extra) if record.extra else {},
        )
        session.add(cam)
        await session.flush()
        return cam

    existing.name = name
    existing.description = record.description
    existing.source_url = record.source_url
    existing.content_type = content_type
    existing.camera_type = camera_type
    existing.latitude = record.latitude
    existing.longitude = record.longitude
    existing.location_name = record.city or record.region
    existing.region = record.region
    existing.status = status
    existing.verification_status = record.verification
    existing.last_checked_at = record.last_checked_at or _now()
    existing.last_seen_at = record.last_updated_at or _now()
    existing.cam_metadata = dict(record.extra) if record.extra else existing.cam_metadata
    await session.flush()
    return existing


async def upsert_cameras(session, source_id: int, records) -> int:
    """Upsert a batch of normalized records. Returns number persisted."""
    count = 0
    for rec in records or []:
        await upsert_camera_from_record(session, source_id, rec)
        count += 1
    return count


async def touch_camera_last_seen(session, camera_id: int, when: Optional[datetime] = None) -> None:
    """Update last_seen_at / last_checked_at for a camera (health tracking)."""
    cam = await session.execute(select(Camera).where(Camera.id == camera_id))
    row = cam.scalar_one_or_none()
    if row is None:
        return
    now = when or _now()
    row.last_checked_at = now
    row.last_seen_at = now
    await session.flush()
