"""JSON Intelligence Source Admin API (Phase 2.3, 3.1, 3.2, 3.3).

Provides administrator endpoints for:
- Adding/editing JSON intelligence sources.
- Testing/previewing endpoints (SSRF-protected).
- Managing field mappings and source configuration.
- Source health checks and error history.
"""

from datetime import datetime
from typing import Any, List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, UploadFile, File
from pydantic import BaseModel, ConfigDict, Field, model_validator, validator
from sqlalchemy import select

from app.api.deps import get_current_user, require_permission
from app.core.config import settings
from app.core.url_security import validate_public_fetch_url
from app.core.database import AsyncSessionLocal
from app.connectors import ConnectorRegistry
from app.connectors.json import (
    JSONConnector,
    JSONSourceCategory,
    JSONSourceConfig,
    JSONFieldMapping,
    JSONValidationError,
    JSONSchemaValidator,
    JSONFieldMapper,
    normalize_api_key_auth,
)
from app.db.models import NewsSource, User
from app.services.audit import log_action

router = APIRouter(prefix="/json-sources", tags=["json-sources"],
                   dependencies=[Depends(require_permission("json-sources:read"))])


# ── Data models ────────────────────────────────────────────────────────────

class JSONSourceCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    category: JSONSourceCategory
    endpoint: str = Field(..., max_length=2000, description="HTTPS endpoint URL")
    method: Literal["GET", "POST"] = "GET"
    headers: dict[str, str] = Field(default_factory=dict)
    auth_type: Optional[Literal["bearer", "basic", "api_key"]] = None
    auth_config: dict[str, str] = Field(default_factory=dict)
    record_path: str = "$"
    field_mappings: List[JSONFieldMapping] = Field(default_factory=list)
    pagination: Optional[dict] = None
    refresh_interval_seconds: int = Field(3600, ge=60, le=86400)
    max_records_per_fetch: int = Field(1000, ge=1, le=10_000)
    max_nesting_depth: int = Field(10, ge=1, le=20)
    max_response_bytes: int = Field(5_000_000, ge=1_000, le=50_000_000)
    enabled: bool = True

    @validator("endpoint")
    def validate_endpoint_scheme(cls, v: str) -> str:
        parsed = v.strip()
        if parsed and parsed.split(":")[0].lower() not in ("http", "https"):
            raise ValueError("Endpoint must use http or https scheme")
        return parsed

    @model_validator(mode="before")
    @classmethod
    def _normalize_legacy_api_key_auth(cls, data):
        # Critical fix 6: accept the legacy frontend contract
        # auth_type="apikey" + {<header-name>: <value>} and store only
        # the canonical auth_type="api_key" + {header, value} form.
        if isinstance(data, dict) and data.get("auth_type") is not None:
            auth_type, auth_config = normalize_api_key_auth(
                data.get("auth_type"), data.get("auth_config") or {})
            data = {**data, "auth_type": auth_type, "auth_config": auth_config}
        return data


class JSONSourceUpdate(BaseModel):
    name: Optional[str] = None
    category: Optional[JSONSourceCategory] = None
    endpoint: Optional[str] = Field(None, max_length=2000)
    method: Optional[Literal["GET", "POST"]] = None
    headers: Optional[dict[str, str]] = None
    auth_type: Optional[Literal["bearer", "basic", "api_key"]] = None
    auth_config: Optional[dict[str, str]] = None
    record_path: Optional[str] = None
    field_mappings: Optional[List[JSONFieldMapping]] = None
    pagination: Optional[dict] = None
    refresh_interval_seconds: Optional[int] = Field(None, ge=60, le=86400)
    max_records_per_fetch: Optional[int] = Field(None, ge=1, le=10_000)
    max_nesting_depth: Optional[int] = Field(None, ge=1, le=20)
    max_response_bytes: Optional[int] = Field(None, ge=1_000, le=50_000_000)
    enabled: Optional[bool] = None

    @model_validator(mode="before")
    @classmethod
    def _normalize_legacy_api_key_auth(cls, data):
        # Critical fix 6: same legacy "apikey" acceptance as Create.
        if isinstance(data, dict) and data.get("auth_type") is not None:
            auth_type, auth_config = normalize_api_key_auth(
                data.get("auth_type"), data.get("auth_config") or {})
            data = {**data, "auth_type": auth_type, "auth_config": auth_config}
        return data


class JSONSourceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    category: str
    endpoint: str
    method: str
    auth_type: Optional[str]
    # Header NAME only (never the secret value) so the edit form can
    # prefill the header-name field without exposing the credential.
    auth_header_name: Optional[str] = None
    auth_configured: bool = False
    record_path: str
    field_mappings: List[JSONFieldMapping]
    refresh_interval_seconds: int
    max_records_per_fetch: int
    max_nesting_depth: int
    max_response_bytes: int
    enabled: bool
    last_sync_at: Optional[datetime]
    sync_status: Optional[str]
    error_count: int
    last_error: Optional[str]
    last_checked_at: Optional[datetime]
    collect_interval_seconds: Optional[int]

    @staticmethod
    def _from_source(s: NewsSource) -> "JSONSourceRead":
        # Transform NewsSource to JSONSourceRead
        cfg = s.config or {}
        # Always present the canonical auth contract on read, even for
        # rows stored by legacy clients ("apikey"/dynamic-key config).
        auth_type, auth_cfg = normalize_api_key_auth(
            cfg.get("auth_type"), cfg.get("auth_config", {}))
        return JSONSourceRead(
            id=s.id,
            name=s.name,
            # Category lives in config; NewsSource.type stays "json" (it
            # selects the connector), so it must never be read back here.
            category=cfg.get("category") or JSONSourceCategory.OTHER.value,
            endpoint=cfg.get("endpoint", ""),
            method=cfg.get("method", "GET"),
            auth_type=auth_type,
            auth_header_name=auth_cfg.get("header") if auth_type == "api_key" else None,
            auth_configured=(bool(auth_cfg.get("value"))
                             if auth_type == "api_key" else bool(auth_cfg)),
            record_path=cfg.get("record_path", "$"),
            field_mappings=[JSONFieldMapping(**m) for m in cfg.get("field_mappings", [])],
            refresh_interval_seconds=cfg.get("refresh_interval_seconds", 3600),
            max_records_per_fetch=cfg.get("max_records_per_fetch", 1000),
            max_nesting_depth=cfg.get("max_nesting_depth", 10),
            max_response_bytes=cfg.get("max_response_bytes", 5_000_000),
            enabled=cfg.get("enabled", True),
            last_sync_at=s.last_sync_at,
            sync_status=s.sync_status,
            error_count=s.error_count,
            last_error=s.last_error,
            last_checked_at=s.last_checked_at,
            collect_interval_seconds=s.collect_interval_seconds,
        )


# ── Router endpoints ───────────────────────────────────────────────────────

@router.get("", response_model=List[JSONSourceRead])
async def list_json_sources(
    active_only: bool = False,
    user: User = Depends(require_permission("json-sources:read")),
):
    """List all registered JSON intelligence sources."""
    async with AsyncSessionLocal() as session:
        stmt = select(NewsSource).where(NewsSource.type == "json").order_by(NewsSource.name)
        if active_only:
            stmt = stmt.where(NewsSource.is_active.is_(True))
        result = await session.execute(stmt)
        sources = result.scalars().all()
        return [JSONSourceRead._from_source(s) for s in sources]


@router.get("/connectors")
async def list_json_connector_configs():
    """List available connector registration and template schema."""
    available = ConnectorRegistry.list_available()
    return {
        "available_connectors": available,
        "json_connector": "json",
        "supported_categories": [c.value for c in JSONSourceCategory],
        "default_config": {
            "method": "GET",
            "headers": {},
            "auth_type": None,
            "record_path": "$",
            "field_mappings": [],
            "pagination": None,
        },
        "security": {
            "ssrf_protected": True,
            "auth_secrets_not_returned": True,
            "max_response_bytes": settings.max_request_body_bytes,
        },
    }


@router.post("", response_model=JSONSourceRead, status_code=201)
async def create_json_source(
    payload: JSONSourceCreate, request: Request,
    user: User = Depends(require_permission("json-sources:mutate"))
):
    """Create a new JSON intelligence source."""
    from app.services.json_ingest import test_json_endpoint

    # Validate endpoint with SSRF protection
    try:
        await validate_public_fetch_url(payload.endpoint)
    except ValueError as e:
        raise HTTPException(422, f"SSRF validation failed: {e}")

    async with AsyncSessionLocal() as session:
        # Check name uniqueness
        existing = (await session.execute(
            select(NewsSource).where(NewsSource.name == payload.name, NewsSource.type == "json")
        )).scalar_one_or_none()
        if existing:
            raise HTTPException(409, f"Source name '{payload.name}' already exists")

        # Build config for NewsSource
        cfg = {
            "endpoint": payload.endpoint,
            "method": payload.method,
            "headers": payload.headers,
            "auth_type": payload.auth_type,
            "auth_config": payload.auth_config,
            "record_path": payload.record_path,
            "field_mappings": [m.model_dump() for m in payload.field_mappings],
            "pagination": payload.pagination,
            "refresh_interval_seconds": payload.refresh_interval_seconds,
            "max_records_per_fetch": payload.max_records_per_fetch,
            "max_nesting_depth": payload.max_nesting_depth,
            "max_response_bytes": payload.max_response_bytes,
            "enabled": payload.enabled,
        }

        source = NewsSource(
            name=payload.name,
            type="json",
            url=payload.endpoint,  # Store endpoint in url field
            config=cfg,
            is_active=True,
            language=None,
        )

        session.add(source)
        await session.flush()
        await log_action(session, user_id=user.id, action="json_source.create",
                         resource_type="json_source", resource_id=source.id,
                         details={"name": payload.name, "endpoint": payload.endpoint},
                         user_agent=request.headers.get("user-agent"))
        await session.commit()
        await session.refresh(source)

        return JSONSourceRead._from_source(source)


@router.get("/{source_id}", response_model=JSONSourceRead)
async def get_json_source(
    source_id: int,
    user: User = Depends(require_permission("json-sources:read")),
):
    """Get a single JSON intelligence source configuration."""
    async with AsyncSessionLocal() as session:
        source = (await session.execute(
            select(NewsSource).where(NewsSource.id == source_id, NewsSource.type == "json"))
        ).scalar_one_or_none()
        if not source:
            raise HTTPException(404, "JSON source not found")
        return JSONSourceRead._from_source(source)


@router.patch("/{source_id}", response_model=JSONSourceRead)
async def update_json_source(
    source_id: int, payload: JSONSourceUpdate, request: Request,
    user: User = Depends(require_permission("json-sources:mutate"))
):
    """Update a JSON intelligence source configuration."""
    async with AsyncSessionLocal() as session:
        source = (await session.execute(
            select(NewsSource).where(NewsSource.id == source_id, NewsSource.type == "json"))
        ).scalar_one_or_none()
        if not source:
            raise HTTPException(404, "JSON source not found")

        update_data = payload.model_dump(exclude_unset=True)

        # Validate the new endpoint *before* mutating the ORM object, so
        # a rejected SSRF target leaves the stored source untouched.
        if "endpoint" in update_data and update_data["endpoint"]:
            try:
                await validate_public_fetch_url(update_data["endpoint"])
            except ValueError as e:
                raise HTTPException(422, f"SSRF validation failed: {e}")

        # Model columns updated directly on NewsSource
        if "name" in update_data:
            source.name = update_data["name"]
        if "collect_interval_seconds" in update_data:
            source.collect_interval_seconds = update_data["collect_interval_seconds"]

        # NOTE: "category" must NOT overwrite source.type — type == "json"
        # is the connector selector used by list/get queries and by the
        # collector registry. The category is stored in config below.

        # Enabled maps to is_active column
        if "enabled" in update_data:
            source.is_active = bool(update_data["enabled"])

        # Endpoint maps to NewsSource.url column
        if "endpoint" in update_data:
            source.url = update_data["endpoint"]

        # Everything else lives in NewsSource.config
        cfg = dict(source.config or {})
        for field in (
            "endpoint", "method", "headers", "auth_type", "auth_config",
            "record_path", "field_mappings", "pagination",
            "refresh_interval_seconds", "max_records_per_fetch",
            "max_nesting_depth", "max_response_bytes", "enabled",
            "category",
        ):
            if field in update_data:
                value = update_data[field]
                if field == "field_mappings" and value is not None:
                    value = [m.model_dump() if not isinstance(m, dict) else m for m in value]
                elif field == "category" and value is not None:
                    value = value.value
                cfg[field] = value
        # Persist the canonical auth contract even when only one of
        # auth_type/auth_config was sent (or the stored row is legacy).
        cfg["auth_type"], cfg["auth_config"] = normalize_api_key_auth(
            cfg.get("auth_type"), cfg.get("auth_config") or {})
        source.config = cfg

        await log_action(session, user_id=user.id, action="json_source.update",
                         resource_type="json_source", resource_id=source.id,
                         details={"name": source.name,
                                  "endpoint": cfg.get("endpoint") or source.url},
                         user_agent=request.headers.get("user-agent"))
        await session.commit()
        await session.refresh(source)

        return JSONSourceRead._from_source(source)


@router.delete("/{source_id}", responses={200: {"description": "Source deactivated"}})
async def delete_json_source(source_id: int, request: Request,
                              user: User = Depends(require_permission("json-sources:mutate"))):
    """Soft-delete: deactivates the JSON source."""
    async with AsyncSessionLocal() as session:
        source = (await session.execute(
            select(NewsSource).where(NewsSource.id == source_id, NewsSource.type == "json"))
        ).scalar_one_or_none()
        if not source:
            raise HTTPException(404, "JSON source not found")
        source.is_active = False
        await log_action(session, user_id=user.id, action="json_source.delete",
                         resource_type="json_source", resource_id=source.id,
                         details={"name": source.name,
                                  "endpoint": (source.config or {}).get("endpoint") or source.url},
                         user_agent=request.headers.get("user-agent"))
        await session.commit()
        return {"id": source_id, "is_active": False, "detail": "Source deactivated"}


@router.post("/{source_id}/test")
async def test_json_source(source_id: int, request: Request, user: User = Depends(require_permission("json-sources:test"))):
    """Test a JSON source endpoint and return connectivity info."""
    async with AsyncSessionLocal() as session:
        source = (await session.execute(
            select(NewsSource).where(NewsSource.id == source_id, NewsSource.type == "json"))
        ).scalar_one_or_none()
        if not source:
            raise HTTPException(404, "JSON source not found")

        from app.services.json_ingest import test_json_endpoint
        result = await test_json_endpoint(source)
        await log_action(session, user_id=user.id, action="json_source.test",
                         resource_type="json_source", resource_id=source.id,
                         details={"result": result},
                         user_agent=request.headers.get("user-agent"))

        return result


@router.post("/{source_id}/preview")
async def preview_json_source(source_id: int, limit: int = 10, user: User = Depends(require_permission("json-sources:preview"))):
    """Preview a small number of parsed records from a JSON source."""
    from app.services.json_ingest import test_json_endpoint

    async with AsyncSessionLocal() as session:
        source = (await session.execute(
            select(NewsSource).where(NewsSource.id == source_id, NewsSource.type == "json"))
        ).scalar_one_or_none()
        if not source:
            raise HTTPException(404, "JSON source not found")

        result = await test_json_endpoint(source, limit=limit)
        return result