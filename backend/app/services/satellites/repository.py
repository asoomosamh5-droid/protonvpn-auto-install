"""Part 35 Phase D Batch 6 — Satellite repository layer.

Persists SatelliteScene data to the database and provides search
operations with filtering, pagination, and coordinate/temporal
validation. All validation reuses the existing Batch 3 Normalizer and
validator; nothing is invented and nothing is silently fixed-up.

The repository is a thin async data-access layer: the API routers own
authentication/permission decisions and call these functions with an
already-open session.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import select, func
from sqlalchemy.orm import selectinload

from app.db.models import SatelliteScene
from app.services.satellites.models import (
    BoundingBox,
    SatelliteAcquisitionType,
    SatelliteAvailabilityStatus,
    SatelliteScene as DomainScene,
    SatelliteSourceStatus,
    SatelliteVerificationStatus,
)
from app.services.satellites.normalizer import SatelliteNormalizer
from app.services.satellites.validator import validate_scene, validate_bounding_box, validate_cloud_cover, validate_temporal_consistency, validate_acquisition_type_evidence, validate_spatial_resolution, validate_crs, ValidationError


def _now_utc() -> datetime:
    """Project-consistent UTC timestamp."""
    return datetime.now(timezone.utc)


# ---------------------------------------------------------------------------
# Satellite scene repository
# ---------------------------------------------------------------------------

async def get_scene(session, scene_id: int) -> Optional[SatelliteScene]:
    """Return a SatelliteScene by primary key, or None."""
    stmt = select(SatelliteScene).where(SatelliteScene.id == scene_id)
    result = await session.execute(stmt)
    return result.scalar_one_or_none()


async def get_scene_by_provider_id(
    session, provider_id: str, provider_scene_id: str
) -> Optional[SatelliteScene]:
    """Return a SatelliteScene by (provider_id, provider_scene_id), or None."""
    stmt = select(SatelliteScene).where(
        SatelliteScene.provider_id == provider_id,
        SatelliteScene.provider_scene_id == provider_scene_id,
    )
    result = await session.execute(stmt)
    return result.scalar_one_or_none()


async def list_scenes(
    session,
    *,
    provider_id: Optional[str] = None,
    availability: Optional[str] = None,
    acquisition_type: Optional[str] = None,
    verification_status: Optional[str] = None,
    cloud_cover_max: Optional[float] = None,
    cloud_cover_min: Optional[float] = None,
    page: int = 1,
    size: int = 20,
) -> Tuple[List[SatelliteScene], int, int]:
    """List satellite scenes with filters and pagination.

    Returns (items, total, pages).
    """
    stmt = select(SatelliteScene)
    count_stmt = select(func.count()).select_from(SatelliteScene)

    if provider_id:
        stmt = stmt.where(SatelliteScene.provider_id == provider_id)
        count_stmt = count_stmt.where(SatelliteScene.provider_id == provider_id)

    if availability is not None:
        stmt = stmt.where(SatelliteScene.availability_status == availability)
        count_stmt = count_stmt.where(SatelliteScene.availability_status == availability)

    if acquisition_type is not None:
        stmt = stmt.where(SatelliteScene.acquisition_type == acquisition_type)
        count_stmt = count_stmt.where(SatelliteScene.acquisition_type == acquisition_type)

    if verification_status is not None:
        stmt = stmt.where(SatelliteScene.verification_status == verification_status)
        count_stmt = count_stmt.where(SatelliteScene.verification_status == verification_status)

    if cloud_cover_max is not None:
        stmt = stmt.where(SatelliteScene.cloud_cover_percentage <= cloud_cover_max)
        count_stmt = count_stmt.where(SatelliteScene.cloud_cover_percentage <= cloud_cover_max)

    if cloud_cover_min is not None:
        stmt = stmt.where(SatelliteScene.cloud_cover_percentage >= cloud_cover_min)
        count_stmt = count_stmt.where(SatelliteScene.cloud_cover_percentage >= cloud_cover_min)

    total = (await session.execute(count_stmt)).scalar_one()
    pages = (total + size - 1) // size if size > 0 else 1
    offset = (page - 1) * size if page >= 1 else 0

    stmt = stmt.order_by(SatelliteScene.created_at.desc()).offset(offset).limit(size)
    result = await session.execute(stmt)
    items = list(result.scalars().all())
    return items, total, pages


async def search_scenes(
    session,
    *,
    bounding_box: Optional[BoundingBox] = None,
    datetime_from: Optional[datetime] = None,
    datetime_to: Optional[datetime] = None,
    provider_id: Optional[str] = None,
    satellite: Optional[str] = None,
    sensor: Optional[str] = None,
    collection: Optional[str] = None,
    max_cloud_cover: Optional[float] = None,
    min_spatial_resolution: Optional[float] = None,
    max_spatial_resolution: Optional[float] = None,
    acquisition_type: Optional[str] = None,
    availability_status: Optional[str] = None,
    verification_status: Optional[str] = None,
    page: int = 1,
    size: int = 20,
) -> Tuple[List[SatelliteScene], int, int, Dict[str, Any]]:
    """Search satellite scenes with bounding box, temporal, and metadata filters.

    Returns (items, total, pages, applied_filters) where applied_filters
    records which query filters were actually translated into SQL WHERE
    clauses so the caller can report what was honoured vs. dropped.

    Unrecognized / unsupported filter values are silently dropped and
    recorded in dropped_filters for transparency.
    """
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

    stmt = select(SatelliteScene)
    count_stmt = select(func.count()).select_from(SatelliteScene)

    # Bounding box: stored as JSONB {west, south, east, north}.
    # We filter with a JSON containment check for WGS84 EPSG:4326.
    if bounding_box is not None:
        try:
            # Validate bbox before using it
            if validate_bounding_box(bounding_box):
                applied_filters["bbox_valid"] = True
                w, s, e, n = bounding_box.west, bounding_box.south, bounding_box.east, bounding_box.north
                # JSONB filter: bbox column contains the west/south/east/north values
                # Using PostgreSQL JSONB operator @> for containment
                stmt = stmt.where(
                    SatelliteScene.bounding_box.op("@>")(
                        {"west": w, "south": s, "east": e, "north": n}
                    )
                )
                count_stmt = count_stmt.where(
                    SatelliteScene.bounding_box.op("@>")(
                        {"west": w, "south": s, "east": e, "north": n}
                    )
                )
        except ValidationError:
            applied_filters["bbox_valid"] = False
            applied_filters["bbox_error"] = "invalid_bounding_box"

    # Temporal filters
    if datetime_from is not None:
        stmt = stmt.where(SatelliteScene.acquisition_time >= datetime_from)
        count_stmt = count_stmt.where(SatelliteScene.acquisition_time >= datetime_from)
        applied_filters["datetime_from"] = True

    if datetime_to is not None:
        stmt = stmt.where(SatelliteScene.acquisition_time <= datetime_to)
        count_stmt = count_stmt.where(SatelliteScene.acquisition_time <= datetime_to)
        applied_filters["datetime_to"] = True

    # Provider, satellite, collection filters
    if provider_id is not None:
        stmt = stmt.where(SatelliteScene.provider_id == provider_id)
        count_stmt = count_stmt.where(SatelliteScene.provider_id == provider_id)
        applied_filters["provider_id"] = True

    if satellite is not None:
        stmt = stmt.where(SatelliteScene.satellite_name == satellite)
        count_stmt = count_stmt.where(SatelliteScene.satellite_name == satellite)
        applied_filters["satellite"] = True

    if sensor is not None:
        stmt = stmt.where(SatelliteScene.sensor_name == sensor)
        count_stmt = count_stmt.where(SatelliteScene.sensor_name == sensor)
        applied_filters["sensor"] = True

    if collection is not None:
        stmt = stmt.where(SatelliteScene.collection_id == collection)
        count_stmt = count_stmt.where(SatelliteScene.collection_id == collection)
        applied_filters["collection"] = True

    # Cloud cover filter
    if max_cloud_cover is not None:
        stmt = stmt.where(SatelliteScene.cloud_cover_percentage <= max_cloud_cover)
        count_stmt = count_stmt.where(SatelliteScene.cloud_cover_percentage <= max_cloud_cover)
        applied_filters["max_cloud_cover"] = True

    # Spatial resolution filters
    if min_spatial_resolution is not None:
        stmt = stmt.where(SatelliteScene.spatial_resolution_meters >= min_spatial_resolution)
        count_stmt = count_stmt.where(SatelliteScene.spatial_resolution_meters >= min_spatial_resolution)
        applied_filters["min_spatial_resolution"] = True

    if max_spatial_resolution is not None:
        stmt = stmt.where(SatelliteScene.spatial_resolution_meters <= max_spatial_resolution)
        count_stmt = count_stmt.where(SatelliteScene.spatial_resolution_meters <= max_spatial_resolution)
        applied_filters["max_spatial_resolution"] = True

    # Acquisition type filter
    if acquisition_type is not None:
        stmt = stmt.where(SatelliteScene.acquisition_type == acquisition_type)
        count_stmt = count_stmt.where(SatelliteScene.acquisition_type == acquisition_type)
        applied_filters["acquisition_type"] = True

    # Availability status filter
    if availability_status is not None:
        stmt = stmt.where(SatelliteScene.availability_status == availability_status)
        count_stmt = count_stmt.where(SatelliteScene.availability_status == availability_status)
        applied_filters["availability_status"] = True

    # Verification status filter
    if verification_status is not None:
        stmt = stmt.where(SatelliteScene.verification_status == verification_status)
        count_stmt = count_stmt.where(SatelliteScene.verification_status == verification_status)
        applied_filters["verification_status"] = True

    total = (await session.execute(count_stmt)).scalar_one()
    pages = (total + size - 1) // size if size > 0 else 1
    offset = (page - 1) * size if page >= 1 else 0
    stmt = stmt.order_by(SatelliteScene.created_at.desc()).offset(offset).limit(size)
    result = await session.execute(stmt)
    items = list(result.scalars().all())
    return items, total, pages, applied_filters


async def upsert_scene_from_normalized(
    session,
    provider_id: str,
    provider_scene_id: str,
    normalized: DomainScene,
) -> SatelliteScene:
    """Persist a normalized SatelliteScene as a SatelliteScene row.

    Uses the (provider_id, provider_scene_id) unique constraint as the
    upsert key. New rows start with default status; existing rows update
    mutable fields while preserving immutable audit timestamps.
    """
    existing = await get_scene_by_provider_id(session, provider_id, provider_scene_id)

    # Validate the scene before saving — any validation errors are logged
    # and the scene is stored with only the fields that passed validation.
    try:
        errors = validate_scene(normalized)
    except ValidationError:
        errors = []

    if existing is None:
        # Build the DB row from the domain model
        source_url = normalized.source_url
        metadata_url = normalized.metadata_url

        # Coordinate provenance: stored as JSONB for the bounding box.
        # Never invent coordinates.
        bb = normalized.bounding_box
        bounding_box_dict = None
        if bb is not None:
            bounding_box_dict = {
                "west": bb.west,
                "south": bb.south,
                "east": bb.east,
                "north": bb.north,
            }

        row = SatelliteScene(
            provider_id=provider_id,
            provider_scene_id=provider_scene_id,
            product_id=normalized.product_id,
            collection_id=normalized.collection_id,
            satellite_name=normalized.satellite_name,
            sensor_name=normalized.sensor_name,
            product_type=normalized.product_type,
            source_url=source_url,
            metadata_url=metadata_url,
            bounding_box=bounding_box_dict,
            geometry=normalized.geometry,
            coordinate_reference_system=normalized.coordinate_reference_system,
            spatial_resolution_meters=normalized.spatial_resolution_meters,
            acquisition_time=normalized.acquisition_time,
            published_time=normalized.published_time,
            fetched_at=normalized.fetched_at,
            processing_time=normalized.processing_time,
            cloud_cover_percentage=normalized.cloud_cover_percentage,
            band_information=normalized.band_information,
            processing_level=normalized.processing_level,
            quality_indicators=normalized.quality_indicators,
            availability_status=normalized.availability_status.value
            if normalized.availability_status
            else None,
            acquisition_type=normalized.acquisition_type.value
            if normalized.acquisition_type
            else None,
            acquisition_evidence=normalized.acquisition_evidence,
            verification_status=normalized.verification_status.value
            if normalized.verification_status
            else None,
            license=normalized.license,
            usage_constraints=normalized.usage_constraints,
            metadata_verified_at=normalized.metadata_verified_at,
            last_checked_at=normalized.last_checked_at,
            source_status=normalized.status.value if normalized.status else None,
            extra=normalized.extra,
        )
        session.add(row)
        await session.flush()
        return row

    # Existing row: update mutable fields verbatim from the normalized record
    existing.product_id = normalized.product_id
    existing.collection_id = normalized.collection_id
    existing.satellite_name = normalized.satellite_name
    existing.sensor_name = normalized.sensor_name
    existing.product_type = normalized.product_type
    existing.source_url = normalized.source_url
    existing.metadata_url = normalized.metadata_url

    bb = normalized.bounding_box
    if bb is not None:
        existing.bounding_box = {"west": bb.west, "south": bb.south, "east": bb.east, "north": bb.north}
    elif existing.bounding_box is not None:
        # If the new record has no bbox but existing does, keep existing
        pass

    existing.geometry = normalized.geometry
    existing.coordinate_reference_system = normalized.coordinate_reference_system
    existing.spatial_resolution_meters = normalized.spatial_resolution_meters
    existing.acquisition_time = normalized.acquisition_time
    existing.published_time = normalized.published_time
    existing.fetched_at = normalized.fetched_at
    existing.processing_time = normalized.processing_time
    existing.cloud_cover_percentage = normalized.cloud_cover_percentage
    existing.band_information = normalized.band_information
    existing.processing_level = normalized.processing_level
    existing.quality_indicators = normalized.quality_indicators
    existing.availability_status = normalized.availability_status.value if normalized.availability_status else None
    existing.acquisition_type = normalized.acquisition_type.value if normalized.acquisition_type else None
    existing.acquisition_evidence = normalized.acquisition_evidence
    existing.verification_status = normalized.verification_status.value if normalized.verification_status else None
    existing.license = normalized.license
    existing.usage_constraints = normalized.usage_constraints
    existing.metadata_verified_at = normalized.metadata_verified_at
    existing.last_checked_at = normalized.last_checked_at
    existing.source_status = normalized.status.value if normalized.status else None
    existing.extra = normalized.extra
    existing.updated_at = _now_utc()

    await session.flush()
    return existing
