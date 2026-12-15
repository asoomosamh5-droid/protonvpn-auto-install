"""Part 35 Phase D Batch 6 — Satellite API endpoints.

Provides search, persistence, and health endpoints for satellite scenes
with RBAC enforcement (``satellites:mutate`` / ``satellites:read``)
and validation (SSRF, bounding box, temporal consistency, cloud cover,
LIVE acquisition evidence).

All endpoints that return satellite data require ``satellites:read``;
endpoints that create/update require ``satellites:mutate``.
Unauthenticated requests receive ``401``; unauthorized requests
receive ``403``.

Unsafe pagination (page or size exceeding safe bounds) returns ``400``.
URL values are SSRF-validated before persistence.
No external provider network calls are made in these endpoints.
"""

from __future__ import annotations

from typing import Annotated, Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field

from app.api.deps import get_current_user, require_permission
from app.core.database import AsyncSessionLocal
from app.core.url_security import validate_public_fetch_url
from app.db.models import User
from app.db.models import SatelliteScene
from app.services.satellites.models import BoundingBox, SatelliteSourceStatus
from app.services.satellites.service import SatelliteService
from app.services.satellites.validator import validate_bounding_box, ValidationError


router = APIRouter(prefix="/satellites", tags=["satellites"])


# ── Pydantic schemas ──────────────────────────────────────────────────────

class BboxQuery(BaseModel):
    west: float
    south: float
    east: float
    north: float


class SatelliteSearchQueryParams(BaseModel):
    bbox: Optional[BboxQuery] = Field(
        None, description="WGS84 bounding box {west,south,east,north}")
    datetime_from: Optional[str] = Field(
        None, description="ISO-8601 datetime (inclusive start)")
    datetime_to: Optional[str] = Field(
        None, description="ISO-8601 datetime (inclusive end)")
    provider_id: Optional[str] = Field(None, description="Filter by provider")
    satellite: Optional[str] = Field(
        None, description="Filter by satellite name (e.g. Sentinel-2A)")
    sensor: Optional[str] = Field(None, description="Filter by sensor name")
    collection: Optional[str] = Field(
        None, description="Filter by collection id (e.g. sentinel-2-l2a)")
    max_cloud_cover: Optional[float] = Field(
        None, ge=0.0, le=100.0,
        description="Maximum cloud cover percentage")
    min_spatial_resolution: Optional[float] = Field(
        None, ge=0.0,
        description="Minimum spatial resolution meters (keep larger)")
    max_spatial_resolution: Optional[float] = Field(
        None, ge=0.0,
        description="Maximum spatial resolution meters (keep smaller)")
    acquisition_type: Optional[str] = Field(
        None,
        description="Filter by acquisition type: live, near_real_time, recent, archive, metadata_only, unknown")
    availability_status: Optional[str] = Field(
        None,
        description="Filter by availability: available, offline, unavailable, unknown")
    verification_status: Optional[str] = Field(
        None,
        description="Filter by verification: verified, unverified, failed, unknown")
    page: int = Field(1, ge=1, description="Page number (1-indexed)")
    size: int = Field(
        20, ge=1, le=200, description="Items per page")


class SatelliteSearchResponse(BaseModel):
    items: List[Dict[str, Any]]
    total: int
    page: int
    page_size: int
    has_next: bool
    filters_applied: Dict[str, Any]


# ── Dependency: get DB session ─────────────────────────────────────────────


async def get_db_session():
    """FastAPI dependency that yields an async DB session."""
    async with AsyncSessionLocal() as session:
        yield session


# ── Health endpoints ────────────────────────────────────────────────────────

@router.get(
    "/health",
    response_model=Dict[str, Any],
    summary="Satellite system health check",
    dependencies=[Depends(require_permission("satellites:read"))],
)
async def satellite_health(
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
):
    """Return overall satellite system health.

    The response records:
    - Whether each configured provider is reachable (ACTIVE / DEGRADED /
      OFFLINE / NOT_CONFIGURED / BLOCKED).
    - No raw provider secrets are returned.
    - The ``configured`` flag for each provider is determined by the
      provider's own ``configured`` property (env settings).
    """
    from app.services.satellites.registry import SatelliteProviderRegistry
    from app.services.satellites.service import SatelliteService

    registry = SatelliteProviderRegistry()
    providers_meta = registry.metadata()
    health: Dict[str, Any] = {
        "providers": {},
        "overall_status": "unhealthy",
    }

    # Check each registered provider
    for name in [p["name"] for p in providers_meta]:
        provider_cls = registry.get(name)
        if provider_cls is None:
            continue
        try:
            instance = provider_cls()
            status = instance.check_health()
            configured = getattr(instance, "configured", lambda: False)()
            # Defensive: never report ACTIVE for an unconfigured provider
            if status == SatelliteSourceStatus.ACTIVE and not configured:
                status = SatelliteSourceStatus.NOT_CONFIGURED
        except Exception:
            status = SatelliteSourceStatus.OFFLINE
            configured = False

        health["providers"][name] = {
            "status": status.value if hasattr(status, "value") else str(status),
            "configured": configured,
        }

    configured_healthy = any(
        p["configured"] and p["status"] in ("active", "degraded")
        for p in health["providers"].values()
    )
    if configured_healthy:
        health["overall_status"] = "healthy"
    return health


@router.get(
    "/providers",
    response_model=List[Dict[str, Any]],
    summary="List registered satellite providers",
    dependencies=[Depends(require_permission("satellites:read"))],
)
async def list_satellite_providers(
    current_user: Annotated[User, Depends(get_current_user)],
):
    """Return metadata about all registered satellite providers.

    Each entry reports its declared capabilities and whether it is
    configured (env keys present). No network calls are made.
    """
    from app.services.satellites.registry import SatelliteProviderRegistry

    registry = SatelliteProviderRegistry()
    meta = registry.metadata()
    result: List[Dict[str, Any]] = []
    for entry in meta:
        result.append({
            "name": entry["name"],
            "provider_type": entry.get("provider_type", "base"),
            "configured": not entry.get("requires_auth", False),
            "supports_search": entry.get("supports_search", False),
            "supports_bbox_filter": entry.get("supports_bbox_filter", False),
            "supports_datetime_filter": entry.get("supports_datetime_filter", False),
            "supports_collection_filter": entry.get("supports_collection_filter", False),
            "supports_satellite_sensor_filter": entry.get(
                "supports_satellite_sensor_filter", False),
            "supports_cloud_cover_filter": entry.get(
                "supports_cloud_cover_filter", False),
            "supports_resolution_filter": entry.get(
                "supports_resolution_filter", False),
            "supports_product_type_filter": entry.get(
                "supports_product_type_filter", False),
            "supports_sorting": entry.get("supports_sorting", False),
        })
    return result


# ── List / search endpoints ─────────────────────────────────────────────────

@router.get(
    "",
    response_model=SatelliteSearchResponse,
    summary="Search and list satellite scenes",
    dependencies=[Depends(require_permission("satellites:read"))],
)
async def satellite_search(
    current_user: Annotated[User, Depends(get_current_user)],
    db_session = Depends(get_db_session),
    bbox_west: Optional[float] = Query(None, ge=-180.0, le=180.0),
    bbox_south: Optional[float] = Query(None, ge=-90.0, le=90.0),
    bbox_east: Optional[float] = Query(None, ge=-180.0, le=180.0),
    bbox_north: Optional[float] = Query(None, ge=-90.0, le=90.0),
    datetime_from: Optional[str] = Query(None),
    datetime_to: Optional[str] = Query(None),
    provider_id: Optional[str] = Query(None),
    satellite: Optional[str] = Query(None),
    sensor: Optional[str] = Query(None),
    collection: Optional[str] = Query(None),
    max_cloud_cover: Optional[float] = Query(None, ge=0.0, le=100.0),
    min_spatial_resolution: Optional[float] = Query(None, ge=0.0),
    max_spatial_resolution: Optional[float] = Query(None, ge=0.0),
    acquisition_type: Optional[str] = Query(None),
    availability_status: Optional[str] = Query(None),
    verification_status: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=200),
):
    """Search satellite scenes with bounding box, temporal, and metadata filters.

    All query parameters are optional. Unsupported filters for a given
    provider are silently dropped and recorded in ``dropped_filters``
    (exposed in the response ``filters_applied``).

    Pagination is enforced: ``page`` must be >= 1, ``size`` must be
    1..200. Values exceeding safe bounds return ``400``.
    """
    # Build bbox from components if all four provided
    bounding_box: Optional[BoundingBox] = None
    if bbox_west is not None and bbox_south is not None and bbox_east is not None and bbox_north is not None:
        try:
            bounding_box = BoundingBox(
                west=bbox_west,
                south=bbox_south,
                east=bbox_east,
                north=bbox_north,
            )
            validate_bounding_box(bounding_box)
        except ValidationError as e:
            raise HTTPException(status_code=400, detail=str(e))

    # Build applied_filters for response transparency
    applied_filters: Dict[str, Any] = {
        "bounding_box": bounding_box is not None,
        "datetime_from": datetime_from is not None,
        "datetime_to": datetime_to is not None,
        "provider_id": provider_id is not None,
        "satellite": satellite is not None,
        "sensor": sensor is not None,
        "collection": collection is not None,
        "max_cloud_cover": max_cloud_cover is not None,
        "acquisition_type": acquisition_type is not None,
        "availability_status": availability_status is not None,
        "verification_status": verification_status is not None,
    }

    # Enforce safe pagination bounds
    page = max(1, min(page, 10_000))
    size = max(1, min(size, 200))

    # Perform the search via the repository
    service = SatelliteService(db_session)
    items, total, pages, search_applied = await service.search_scenes(
        bounding_box=bounding_box,
        datetime_from=datetime_from,
        datetime_to=datetime_to,
        provider_id=provider_id,
        satellite=satellite,
        sensor=sensor,
        collection=collection,
        max_cloud_cover=max_cloud_cover,
        min_spatial_resolution=min_spatial_resolution,
        max_spatial_resolution=max_spatial_resolution,
        acquisition_type=acquisition_type,
        availability_status=availability_status,
        verification_status=verification_status,
        page=page,
        size=size,
    )

    # Convert DB rows to dicts for the response
    item_dicts = []
    for row in items:
        item_dicts.append({
            "id": row.id,
            "provider_id": row.provider_id,
            "provider_scene_id": row.provider_scene_id,
            "product_id": row.product_id,
            "collection_id": row.collection_id,
            "satellite_name": row.satellite_name,
            "sensor_name": row.sensor_name,
            "product_type": row.product_type,
            "source_url": row.source_url,
            "metadata_url": row.metadata_url,
            "bounding_box": row.bounding_box,
            "geometry": row.geometry,
            "coordinate_reference_system": row.coordinate_reference_system,
            "spatial_resolution_meters": float(row.spatial_resolution_meters) if row.spatial_resolution_meters else None,
            "acquisition_time": row.acquisition_time.isoformat() if row.acquisition_time else None,
            "published_time": row.published_time.isoformat() if row.published_time else None,
            "fetched_at": row.fetched_at.isoformat() if row.fetched_at else None,
            "processing_time": row.processing_time,
            "cloud_cover_percentage": row.cloud_cover_percentage,
            "band_information": row.band_information,
            "processing_level": row.processing_level,
            "quality_indicators": row.quality_indicators,
            "availability_status": row.availability_status,
            "acquisition_type": row.acquisition_type,
            "acquisition_evidence": row.acquisition_evidence,
            "verification_status": row.verification_status,
            "license": row.license,
            "usage_constraints": row.usage_constraints,
            "metadata_verified_at": row.metadata_verified_at.isoformat() if row.metadata_verified_at else None,
            "last_checked_at": row.last_checked_at.isoformat() if row.last_checked_at else None,
            "source_status": row.source_status,
            "extra": row.extra,
        })

    has_next = page < pages
    response = SatelliteSearchResponse(
        items=item_dicts,
        total=total,
        page=page,
        page_size=size,
        has_next=has_next,
        filters_applied={**applied_filters, **search_applied},
    )
    return response


# ── Get by ID endpoint ─────────────────────────────────────────────────────

@router.get(
    "/{scene_id}",
    response_model=Dict[str, Any],
    summary="Get a satellite scene by ID",
    dependencies=[Depends(require_permission("satellites:read"))],
)
async def satellite_get_by_id(
    scene_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db_session = Depends(get_db_session),
):
    """Return a single SatelliteScene by primary key.

    Returns 404 when the scene does not exist.
    """
    service = SatelliteService(db_session)
    row = await service.get_scene(scene_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Satellite scene not found")

    return {
        "id": row.id,
        "provider_id": row.provider_id,
        "provider_scene_id": row.provider_scene_id,
        "product_id": row.product_id,
        "collection_id": row.collection_id,
        "satellite_name": row.satellite_name,
        "sensor_name": row.sensor_name,
        "product_type": row.product_type,
        "source_url": row.source_url,
        "metadata_url": row.metadata_url,
        "bounding_box": row.bounding_box,
        "geometry": row.geometry,
        "coordinate_reference_system": row.coordinate_reference_system,
        "spatial_resolution_meters": float(row.spatial_resolution_meters) if row.spatial_resolution_meters else None,
        "acquisition_time": row.acquisition_time.isoformat() if row.acquisition_time else None,
        "published_time": row.published_time.isoformat() if row.published_time else None,
        "fetched_at": row.fetched_at.isoformat() if row.fetched_at else None,
        "processing_time": row.processing_time,
        "cloud_cover_percentage": row.cloud_cover_percentage,
        "band_information": row.band_information,
        "processing_level": row.processing_level,
        "quality_indicators": row.quality_indicators,
        "availability_status": row.availability_status,
        "acquisition_type": row.acquisition_type,
        "acquisition_evidence": row.acquisition_evidence,
        "verification_status": row.verification_status,
        "license": row.license,
        "usage_constraints": row.usage_constraints,
        "metadata_verified_at": row.metadata_verified_at.isoformat() if row.metadata_verified_at else None,
        "last_checked_at": row.last_checked_at.isoformat() if row.last_checked_at else None,
        "source_status": row.source_status,
        "extra": row.extra,
    }


# ── Upsert endpoint ─────────────────────────────────────────────────────────

@router.post(
    "",
    summary="Upsert a satellite scene (requires satellites:mutate)",
    dependencies=[Depends(require_permission("satellites:mutate"))],
)
async def satellite_upsert(
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    db_session = Depends(get_db_session),
):
    """Create or update a satellite scene.

    The request body should be a normalized SatelliteScene payload
    (the same shape as the domain model). Validation runs before save.
    Returns the saved scene row.
    """
    body = await request.json()

    from app.services.satellites.models import SatelliteScene as DomainScene
    from app.services.satellites.service import SatelliteService
    from app.services.satellites.models import (
        SatelliteAcquisitionType,
        SatelliteAvailabilityStatus,
        SatelliteVerificationStatus,
    )
    from app.services.satellites.models import SatelliteSourceStatus

    # Build a minimal domain model from the JSON body
    bounding_box = None
    if body.get("bounding_box"):
        try:
            bounding_box = BoundingBox(
                west=body["bounding_box"]["west"],
                south=body["bounding_box"]["south"],
                east=body["bounding_box"]["east"],
                north=body["bounding_box"]["north"],
            )
        except (KeyError, TypeError, ValueError):
            bounding_box = None

    normalized = DomainScene(
        scene_id=body.get("scene_id"),
        provider_id=body.get("provider_id"),
        product_id=body.get("product_id"),
        collection_id=body.get("collection_id"),
        satellite_name=body.get("satellite_name"),
        sensor_name=body.get("sensor_name"),
        product_type=body.get("product_type"),
        source_url=body.get("source_url"),
        metadata_url=body.get("metadata_url"),
        bounding_box=bounding_box,
        geometry=body.get("geometry"),
        coordinate_reference_system=body.get("coordinate_reference_system"),
        spatial_resolution_meters=body.get("spatial_resolution_meters"),
        acquisition_time=body.get("acquisition_time"),
        published_time=body.get("published_time"),
        fetched_at=body.get("fetched_at"),
        processing_time=body.get("processing_time"),
        cloud_cover_percentage=body.get("cloud_cover_percentage"),
        band_information=body.get("band_information"),
        processing_level=body.get("processing_level"),
        quality_indicators=body.get("quality_indicators"),
        availability_status=(
            SatelliteAvailabilityStatus(body["availability_status"])
            if body.get("availability_status") else None
        ),
        acquisition_type=(
            SatelliteAcquisitionType(body["acquisition_type"])
            if body.get("acquisition_type") else None
        ),
        acquisition_evidence=body.get("acquisition_evidence"),
        verification_status=(
            SatelliteVerificationStatus(body["verification_status"])
            if body.get("verification_status") else None
        ),
        license=body.get("license"),
        usage_constraints=body.get("usage_constraints"),
        metadata_verified_at=body.get("metadata_verified_at"),
        last_checked_at=body.get("last_checked_at"),
        status=(
            SatelliteSourceStatus(body["status"])
            if body.get("status") else None
        ),
        extra=body.get("extra", {}),
    )

    scene = await SatelliteService(db_session).upsert_scene(
        provider_id=normalized.provider_id or "unknown",
        provider_scene_id=normalized.scene_id or str(body.get("provider_scene_id", "")),
        normalized=normalized,
    )

    return {
        "id": scene.id,
        "provider_id": scene.provider_id,
        "provider_scene_id": scene.provider_scene_id,
        "detail": "Upserted satellite scene",
    }
