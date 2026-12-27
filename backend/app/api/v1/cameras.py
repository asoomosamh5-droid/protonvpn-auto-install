"""Camera API endpoints (Part 35 Phase D Batch 4).

Provides CRUD for camera sources and individual cameras with SSRF-safe
URL handling, pagination, and RBAC-protected endpoints. All endpoints
that accept URLs pass them through `validate_public_fetch_url` before
saving to DB — no private/internal addresses are persisted.

Endpoints follow the project conventions from `backend/app/api/v1/sources.py`
and enforce RBAC via `require_permission("cameras:mutate")` / `require_permission("cameras:read")`.
"""

from __future__ import annotations

import uuid

import httpx
from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from app.api.deps import get_current_user, require_permission
from app.core.database import AsyncSessionLocal
from app.core.url_security import validate_public_fetch_url
from app.db.models import Camera, CameraSource, User
from app.schemas.camera import (
    CameraCreate,
    CameraRead,
    CameraUpdate,
    CameraSourceCreate,
)
from app.services.cameras.models import CameraRecord
from app.services.cameras.repository import (
    get_camera,
    get_camera_by_provider_id,
    get_source,
    list_cameras,
    list_sources,
    touch_camera_last_seen,
    upsert_camera_from_record,
    upsert_cameras,
)


router = APIRouter(prefix="/cameras", tags=["cameras"])


# ── Helper: SSRF-validate a URL (same pattern as sources.py) ────────────────


async def _validate_cam_url(url: Optional[str]) -> Optional[str]:
    if not url:
        return None
    try:
        return await validate_public_fetch_url(url)
    except ValueError:
        raise HTTPException(422, "Invalid or non-public camera URL")


def _source_read(source: CameraSource) -> BaseModel:
    """Project-private DTO for camera source responses."""
    return SourceRead(
        id=source.id,
        name=source.name,
        provider=source.provider,
        base_url=source.base_url,
        is_enabled=source.is_enabled,
        sync_status=source.sync_status,
        error_count=source.error_count,
        last_error=source.last_error,
        last_success_at=source.last_success_at,
        consecutive_failures=source.consecutive_failures,
        last_checked_at=source.last_checked_at,
    )


def _camera_read(camera: Camera) -> CameraRead:
    """Convert a Camera model instance to a CameraRead schema."""
    return CameraRead(
        id=camera.id,
        source_id=camera.source_id,
        provider_camera_id=camera.provider_camera_id,
        name=camera.name,
        description=camera.description,
        source_url=camera.source_url,
        metadata_url=camera.metadata_url,
        content_type=camera.content_type,
        camera_type=camera.camera_type,
        latitude=camera.latitude,
        longitude=camera.longitude,
        location_name=camera.location_name,
        country_code=camera.country_code,
        region=camera.region,
        status=camera.status,
        verification_status=camera.verification_status,
        last_checked_at=camera.last_checked_at,
        last_seen_at=camera.last_seen_at,
        metadata=camera.cam_metadata,
        stream_url=(camera.cam_metadata or {}).get("stream_url") if isinstance(camera.cam_metadata, dict) else None,
    )


class SourceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    provider: str
    base_url: Optional[str] = None
    is_enabled: bool
    sync_status: Optional[str] = None
    error_count: int
    last_error: Optional[str] = None
    last_success_at: Optional[object] = None
    consecutive_failures: int
    last_checked_at: Optional[object] = None


# ── Camera Source endpoints ────────────────────────────────────────────────

@router.get("/sources", response_model=List[SourceRead])
async def list_camera_sources(active_only: bool = False,
                              user: User = Depends(require_permission("cameras:read"))):
    async with AsyncSessionLocal() as session:
        sources = await list_sources(session, enabled_only=active_only)
        return [_source_read(s) for s in sources]


@router.post("/sources", response_model=SourceRead, status_code=201)
async def create_camera_source(
    payload: CameraSourceCreate,
    request: Request,
    user: User = Depends(require_permission("cameras:mutate")),
):
    async with AsyncSessionLocal() as session:
        base_url = None
        if payload.base_url:
            base_url = await _validate_cam_url(payload.base_url)

        source = CameraSource(
            name=payload.name,
            provider=payload.provider,
            base_url=base_url,
            config=payload.config,
            is_enabled=payload.is_enabled,
        )
        session.add(source)
        await session.flush()
        await session.commit()
        await session.refresh(source)

        return _source_read(source)


@router.get("/sources/{source_id}", response_model=SourceRead)
async def get_camera_source(source_id: int,
                            user: User = Depends(require_permission("cameras:read"))):
    async with AsyncSessionLocal() as session:
        source = await get_source(session, source_id)
        if not source:
            raise HTTPException(404, "camera source not found")
        return _source_read(source)


# ── Camera endpoints ───────────────────────────────────────────────────────

class CameraQuery(BaseModel):
    page: int = Field(1, ge=1)
    size: int = Field(20, ge=1, le=100)
    source_id: Optional[int] = Field(None, ge=1)
    status: Optional[str] = None
    content_type: Optional[str] = Field(None, max_length=50)
    enabled_only: bool = True
    country_code: Optional[str] = Field(None, max_length=3)
    region: Optional[str] = Field(None, max_length=100)
    camera_type: Optional[str] = Field(None, max_length=50)


@router.get("", response_model=object)
async def list_cameras_endpoint(q: CameraQuery = Depends(),
                                user: User = Depends(require_permission("cameras:read"))):
    async with AsyncSessionLocal() as session:
        items, total, pages = await list_cameras(
            session,
            source_id=q.source_id,
            content_type=q.content_type,
            status=q.status,
            enabled_only=q.enabled_only,
            country_code=q.country_code,
            region=q.region,
            camera_type=q.camera_type,
            page=q.page,
            size=q.size,
        )
        from app.schemas.common import Page, PaginationMeta

        return Page(
            items=[_camera_read(c) for c in items],
            meta=PaginationMeta(
                page=q.page,
                size=q.size,
                total=total,
                pages=pages,
            ),
        )


@router.post("", response_model=CameraRead, status_code=201)
async def create_camera(
    payload: CameraCreate,
    request: Request,
    user: User = Depends(require_permission("cameras:mutate")),
):
    async with AsyncSessionLocal() as session:
        source_url = None
        if payload.source_url:
            source_url = await _validate_cam_url(payload.source_url)

        metadata_url = None
        if payload.metadata_url:
            metadata_url = await _validate_cam_url(payload.metadata_url)

        source = await get_source(session, payload.source_id)
        if not source:
            raise HTTPException(404, "camera source not found")

        camera = Camera(
            source_id=payload.source_id,
            provider_camera_id=payload.provider_camera_id or str(uuid.uuid4())[:12],
            name=payload.name,
            description=payload.description,
            source_url=source_url,
            metadata_url=metadata_url,
            content_type=payload.content_type,
            camera_type=payload.camera_type or "unknown",
            latitude=payload.latitude,
            longitude=payload.longitude,
            location_name=payload.location_name,
            country_code=payload.country_code,
            region=payload.region,
            status=payload.status or "unverified",
            verification_status=payload.verification_status,
            is_enabled=payload.is_enabled if payload.is_enabled is not None else True,
            cam_metadata={} if payload.metadata is None else payload.metadata,
        )

        session.add(camera)
        try:
            await session.commit()
        except Exception as exc:
            await session.rollback()
            if "unique" in str(exc).lower() or "duplicate" in str(exc).lower():
                raise HTTPException(409, "camera with this provider_camera_id already exists for source")
            raise
        await session.refresh(camera)

        return _camera_read(camera)


@router.get("/{camera_id}", response_model=CameraRead)
async def get_camera_endpoint(camera_id: int,
                              user: User = Depends(require_permission("cameras:read"))):
    async with AsyncSessionLocal() as session:
        camera = await get_camera(session, camera_id)
        if not camera:
            raise HTTPException(404, "camera not found")
        return _camera_read(camera)


# ── Snapshot proxy (Batch 41) ─────────────────────────────────────────────
# Browser-direct snapshot fetches to the upstream origin stall/blank in
# end-user networks (hotlink throttling, lazy-in-hidden-panel stalls).
# The API fetches server-side (DB-stored URL only, SSRF-validated) and
# streams the bytes back; the frontend renders via an authed blob URL.

_SNAPSHOT_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)


@router.get("/{camera_id}/snapshot")
async def camera_snapshot(camera_id: int,
                          user: User = Depends(require_permission("cameras:read"))):
    async with AsyncSessionLocal() as session:
        camera = await get_camera(session, camera_id)
        if not camera or not camera.source_url:
            raise HTTPException(404, "camera snapshot unavailable")
        url = await _validate_cam_url(camera.source_url)
    try:
        async with httpx.AsyncClient(
            timeout=12.0,
            follow_redirects=True,
            headers={"User-Agent": _SNAPSHOT_UA},
        ) as client:
            resp = await client.get(url)
    except Exception:
        raise HTTPException(502, "snapshot fetch failed")
    ctype = (resp.headers.get("content-type") or "").split(";")[0].strip()
    if resp.status_code != 200 or not ctype.startswith("image/"):
        raise HTTPException(502, "snapshot fetch failed")
    return Response(
        content=resp.content,
        media_type=ctype,
        headers={"Cache-Control": "private, max-age=55"},
    )


@router.patch("/{camera_id}", response_model=CameraRead)
async def update_camera(
    camera_id: int,
    payload: CameraUpdate,
    request: Request,
    user: User = Depends(require_permission("cameras:mutate")),
):
    async with AsyncSessionLocal() as session:
        camera = await get_camera(session, camera_id)
        if not camera:
            raise HTTPException(404, "camera not found")

        if payload.source_url is not None:
            camera.source_url = (
                await _validate_cam_url(payload.source_url)
                if payload.source_url else None
            )

        if payload.metadata_url is not None:
            camera.metadata_url = (
                await _validate_cam_url(payload.metadata_url)
                if payload.metadata_url else None
            )

        if payload.name is not None:
            camera.name = payload.name
        if payload.description is not None:
            camera.description = payload.description
        if payload.content_type is not None:
            camera.content_type = payload.content_type
        if payload.camera_type is not None:
            camera.camera_type = payload.camera_type
        if payload.latitude is not None:
            camera.latitude = payload.latitude
        if payload.longitude is not None:
            camera.longitude = payload.longitude
        if payload.location_name is not None:
            camera.location_name = payload.location_name
        if payload.country_code is not None:
            camera.country_code = payload.country_code
        if payload.region is not None:
            camera.region = payload.region
        if payload.status is not None:
            camera.status = payload.status
        if payload.verification_status is not None:
            camera.verification_status = payload.verification_status
        if payload.is_enabled is not None:
            camera.is_enabled = payload.is_enabled
        if payload.metadata is not None:
            camera.cam_metadata = payload.metadata

        await session.commit()
        await session.refresh(camera)

        return _camera_read(camera)


@router.delete("/{camera_id}")
async def delete_camera(
    camera_id: int,
    request: Request,
    user: User = Depends(require_permission("cameras:mutate")),
):
    """Soft-delete: deactivate the camera (set is_enabled=False)."""
    async with AsyncSessionLocal() as session:
        camera = (
            await session.execute(select(Camera).where(Camera.id == camera_id))
        ).scalar_one_or_none()
        if not camera:
            raise HTTPException(404, "camera not found")
        camera.is_enabled = False
        await session.commit()
        return {"id": camera_id, "is_enabled": False}


# ── Health tracking ────────────────────────────────────────────────────────

@router.post("/{camera_id}/touch")
async def camera_touch_last_seen(camera_id: int, when: Optional[str] = None,
                                 user: User = Depends(require_permission("cameras:mutate"))):
    """Update last_seen_at / last_checked_at (internal health tracking).

    Was: no permission check and no commit — the repository only flushes,
    so every touch was silently rolled back on session close and any
    authenticated user could call it. Now gated by cameras:mutate and
    committed."""
    when_dt = None
    if when:
        try:
            when_dt = datetime.fromisoformat(when)
        except ValueError:
            pass
    async with AsyncSessionLocal() as session:
        await touch_camera_last_seen(session, camera_id, when_dt)
        await session.commit()
    return {"id": camera_id, "touched": True}