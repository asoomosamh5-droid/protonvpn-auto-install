from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

import app.connectors  # noqa: F401  registers connectors
from app.api.deps import get_current_user, require_permission
from app.connectors import ConnectorRegistry
from app.core.database import AsyncSessionLocal
from app.db.models import NewsSource, User
from app.services.collector import collect_source
from app.services.audit import log_action

router = APIRouter(prefix="/sources", tags=["sources"],
                   dependencies=[Depends(require_permission("sources:read"))])


async def _validate_rss_url(config: Optional[dict], fallback_url: Optional[str]) -> None:
    """Reject SSRF targets at configuration time (Phase 7, Task 5)."""
    url = (config or {}).get("url") or fallback_url
    if not url:
        return
    from app.core.url_security import validate_public_fetch_url
    try:
        await validate_public_fetch_url(url)
    except ValueError:
        raise HTTPException(422, "Invalid or non-public RSS feed URL")


def derive_status(s: NewsSource) -> str:
    """Part 22 derived health: disabled | auth_required | rate_limited |
    failed | degraded | connected | healthy | untested. Pure function of
    the stored health fields (no probing, no invented state)."""
    if not s.is_active:
        return "disabled"
    err = (getattr(s, "last_error", None) or "").lower()
    if err:
        if any(k in err for k in ("401", "403", "unauthorized", "forbidden",
                                  "api key", "api_key", "apikey",
                                  "invalid key", "authentication failed")):
            return "auth_required"
        if "429" in err or "rate limit" in err or "too many requests" in err \
                or "ratelimit" in err:
            return "rate_limited"
    failures = getattr(s, "consecutive_failures", 0) or 0
    sync = (s.sync_status or "").lower()
    if failures >= 3 or sync in ("failed", "error"):
        return "failed"
    if s.last_success_at is not None:
        if failures > 0:
            return "degraded"
        return "healthy" if sync in ("ok", "success", "healthy", "synced") \
            else "connected"
    if failures > 0:
        return "degraded"
    return "untested"


class SourceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    type: str
    url: str
    language: Optional[str] = None
    country_id: Optional[int] = None
    is_active: bool
    config: Optional[dict] = None
    sync_status: Optional[str] = None
    last_sync_at: Optional[datetime] = None
    error_count: int
    # Part 22 health fields.
    status: str = "untested"
    last_error: Optional[str] = None
    last_success_at: Optional[datetime] = None
    consecutive_failures: int = 0
    last_checked_at: Optional[datetime] = None
    collect_interval_seconds: Optional[int] = None


# Config keys whose values are credentials and must never be returned by
# the generic /sources read endpoints. JSON sources store provider secrets
# (bearer tokens, basic-auth passwords, API keys) inside NewsSource.config
# under "auth_config"; before this redaction those secrets leaked to any
# authenticated user via SourceRead.config. The sanitized copy replaces
# them with an "auth_configured" boolean hint, mirroring JSONSourceRead.
_SECRET_CONFIG_MARKERS = (
    "authconfig",
    "credential",
    "password",
    "passwd",
    "secret",
    "token",
    "apikey",
    "authorization",
    "privatekey",
)


def _is_secret_config_key(key: object) -> bool:
    normalized = str(key).lower().replace("-", "").replace("_", "")
    return any(marker in normalized for marker in _SECRET_CONFIG_MARKERS)


def _sanitize_config_value(value):
    if isinstance(value, dict):
        return {
            k: _sanitize_config_value(v)
            for k, v in value.items()
            if not _is_secret_config_key(k)
        }
    if isinstance(value, list):
        return [_sanitize_config_value(v) for v in value]
    return value


def sanitize_config_for_read(config: Optional[dict]) -> Optional[dict]:
    """Return a copy of a stored source config with secrets removed.

    The original dict (bound to the ORM object) is never mutated, so a
    read cannot strip credentials needed by the collector.
    """
    if config is None:
        return None
    sanitized = _sanitize_config_value(dict(config))
    if isinstance(sanitized, dict) and config.get("auth_config"):
        sanitized["auth_configured"] = True
    return sanitized


def _preserve_existing_secrets(old_config, new_config):
    """Restore secret entries a redacted read round-trip would drop.

    The generic sources edit form round-trips the (now redacted) GET
    config back on PATCH; without this, saving would silently wipe the
    stored credentials. Secrets explicitly sent in the new config win;
    removing a secret entirely stays possible via the dedicated
    /json-sources endpoints.
    """
    if not isinstance(old_config, dict) or not isinstance(new_config, dict):
        return new_config
    merged = dict(new_config)
    for key, old_value in old_config.items():
        if _is_secret_config_key(key):
            # Absent secret container: restore it whole. Present secret
            # container: the caller sent a replacement — it wins as-is.
            if key not in merged:
                merged[key] = old_value
        elif key in merged and isinstance(old_value, dict) and isinstance(merged[key], dict):
            merged[key] = _preserve_existing_secrets(old_value, merged[key])
    return merged


def _to_read(s: NewsSource) -> SourceRead:
    out = SourceRead.model_validate(s)
    out.config = sanitize_config_for_read(s.config)
    out.status = derive_status(s)
    return out


class SourceCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    type: str = Field(..., description="gdelt | newsapi | rss | x | reddit | youtube")
    url: str = Field(..., max_length=500)
    language: Optional[str] = None
    country_id: Optional[int] = None
    is_active: bool = True
    config: Optional[dict] = None
    collect_interval_seconds: Optional[int] = Field(None, ge=30)


class SourceUpdate(BaseModel):
    name: Optional[str] = None
    url: Optional[str] = None
    language: Optional[str] = None
    country_id: Optional[int] = None
    is_active: Optional[bool] = None
    config: Optional[dict] = None
    collect_interval_seconds: Optional[int] = Field(None, ge=30)


@router.get("", response_model=List[SourceRead])
async def list_sources(active_only: bool = False):
    async with AsyncSessionLocal() as session:
        stmt = select(NewsSource).order_by(NewsSource.name)
        if active_only:
            stmt = stmt.where(NewsSource.is_active.is_(True))
        result = await session.execute(stmt)
        return [_to_read(s) for s in result.scalars().all()]


@router.get("/connectors")
async def list_connectors():
    return {"connectors": ConnectorRegistry.list_available()}


@router.post("", response_model=SourceRead, status_code=201)
async def create_source(payload: SourceCreate, request: Request, user: User = Depends(require_permission("sources:mutate"))):
    if payload.type not in ConnectorRegistry.list_available():
        raise HTTPException(422, f"Unknown connector type '{payload.type}'. "
                                 f"Available: {ConnectorRegistry.list_available()}")
    if payload.type == "rss":
        await _validate_rss_url(payload.config, payload.url)
    async with AsyncSessionLocal() as session:
        source = NewsSource(**payload.model_dump())
        session.add(source)
        await session.flush()
        await log_action(session, user_id=user.id, action="source.create",
                         resource_type="news_source", resource_id=source.id,
                         details={"type": payload.type, "name": payload.name},
                         user_agent=request.headers.get("user-agent"))
        await session.commit()
        await session.refresh(source)
        return _to_read(source)


@router.get("/{source_id}", response_model=SourceRead)
async def get_source(source_id: int):
    async with AsyncSessionLocal() as session:
        source = (await session.execute(
            select(NewsSource).where(NewsSource.id == source_id))).scalar_one_or_none()
        if not source:
            raise HTTPException(404, "source not found")
        return _to_read(source)


@router.patch("/{source_id}", response_model=SourceRead)
async def update_source(source_id: int, payload: SourceUpdate, request: Request,
                        user: User = Depends(require_permission("sources:mutate"))):
    async with AsyncSessionLocal() as session:
        source = (await session.execute(
            select(NewsSource).where(NewsSource.id == source_id))).scalar_one_or_none()
        if not source:
            raise HTTPException(404, "source not found")
        if payload.config is not None and source.type == "rss":
            await _validate_rss_url(payload.config, source.url)
        update_data = payload.model_dump(exclude_unset=True)
        if update_data.get("config") is not None and source.config:
            update_data["config"] = _preserve_existing_secrets(
                source.config, update_data["config"])
        for field, value in update_data.items():
            setattr(source, field, value)
        await log_action(session, user_id=user.id, action="source.update",
                         resource_type="news_source", resource_id=source.id,
                         user_agent=request.headers.get("user-agent"))
        await session.commit()
        await session.refresh(source)
        return _to_read(source)


@router.delete("/{source_id}")
async def delete_source(source_id: int, request: Request, user: User = Depends(require_permission("sources:mutate"))):
    """Soft-delete: deactivates the source (articles are kept)."""
    async with AsyncSessionLocal() as session:
        source = (await session.execute(
            select(NewsSource).where(NewsSource.id == source_id))).scalar_one_or_none()
        if not source:
            raise HTTPException(404, "source not found")
        source.is_active = False
        await log_action(session, user_id=user.id, action="source.delete",
                         resource_type="news_source", resource_id=source.id,
                         user_agent=request.headers.get("user-agent"))
        await session.commit()
        return {"id": source_id, "is_active": False}


@router.post("/{source_id}/collect")
async def collect_one(source_id: int, user: User = Depends(require_permission("collect:trigger"))):
    summary = await collect_source(source_id, job_type="manual", actor_user_id=user.id)
    if summary["status"] == "failed" and summary["error"] == "source not found":
        raise HTTPException(404, "source not found")
    return summary
