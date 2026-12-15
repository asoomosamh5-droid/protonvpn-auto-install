"""Part 35 Phase D Batch 3 - Satellite domain models.

Pure Python data models (no DB persistence in this batch: the production
schema must not be modified until a separate migration proposal is
approved).

Conventions follow the project:
- Enums instead of magic strings.
- No coordinate, accuracy, cloud cover, or acquisition timestamp is ever
  invented: fields that are unavailable remain None.
- The centre of a bounding box is *coverage geometry*, never treated as
  an event location or a verified point location.
- Acquisition classification never upgrades ARCHIVE/recency to LIVE
  without an explicit provider evidence flag.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Optional


# ---------------------------------------------------------------------------
# Acquisition types (how current the imagery is) - never LIVE by default.
# ---------------------------------------------------------------------------
# The classification is derived from provider signals + explicit evidence:
#   LIVE           - provider explicitly declares a real-time/live feed
#                    AND the caller recorded the evidence string. Without
#                    evidence this is NEVER used.
#   NEAR_REAL_TIME - provider labels the product NRT (e.g. Sentinel-2 NRT,
#                    NASA CMR near-real-time) via its own product metadata.
#   RECENT         - acquisition_time is within a configurable recent
#                    window (default 30 days) but not NRT/LIVE.
#   ARCHIVE        - older, historical, or undated catalogue material.
#   METADATA_ONLY  - no imagery available, only metadata present.
#   UNKNOWN        - insufficient data to classify.
# fetched_at / published_time are NOT acquisition evidence.

class SatelliteAcquisitionType(str, Enum):
    LIVE = "live"
    NEAR_REAL_TIME = "near_real_time"
    RECENT = "recent"
    ARCHIVE = "archive"
    METADATA_ONLY = "metadata_only"
    UNKNOWN = "unknown"


# Product availability as reported by the provider.
class SatelliteAvailabilityStatus(str, Enum):
    AVAILABLE = "available"
    OFFLINE = "offline"
    UNAVAILABLE = "unavailable"
    UNKNOWN = "unknown"


# Verification state of the metadata (mirrors the spirit of the camera
# UNVERIFIED state: never VERIFIED without an explicit check).
class SatelliteVerificationStatus(str, Enum):
    UNVERIFIED = "unverified"
    VERIFIED = "verified"
    FAILED = "failed"
    UNKNOWN = "unknown"


# Source status (unified SatelliteSourceStatus enum). Mirrors camera
# semantics so downstream alerting can reuse one mental model:
#   ACTIVE    - provider reachable and recently responding
#   DEGRADED  - provider reachable but partially failing
#   OFFLINE   - verification of availability failed
#   BLOCKED   - access denied by policy (SSRF, auth wall, licence)
#   UNVERIFIED - no verification performed yet
#   NOT_CONFIGURED - provider settings/keys not available

class SatelliteSourceStatus(str, Enum):
    ACTIVE = "active"
    DEGRADED = "degraded"
    OFFLINE = "offline"
    BLOCKED = "blocked"
    UNVERIFIED = "unverified"
    NOT_CONFIGURED = "not_configured"


# Bounding box (WGS84, [west, south, east, north]).
@dataclass
class BoundingBox:
    west: float
    south: float
    east: float
    north: float

    def is_valid(self) -> bool:
        """London-style: west<east (no antimeridian wrap), south<north,
        latitudes in [-90, 90], longitudes in [-180, 180]."""
        try:
            if not (-90.0 <= self.south < self.north <= 90.0):
                return False
            if not (-180.0 <= self.west < self.east <= 180.0):
                return False
        except (TypeError, ValueError):
            return False
        return True

    def center(self) -> tuple[float, float]:
        """Coverage centre (lat, lng) — GEOMETRY ONLY, never an event
        location. Callers must not promote this to a verified point."""
        return ((self.south + self.north) / 2.0, (self.west + self.east) / 2.0)

    def to_list(self) -> list[float]:
        return [self.west, self.south, self.east, self.north]


@dataclass
class SatelliteScene:
    """Unified satellite scene model.

    Fields:
      scene_id: unique scene identifier as reported by the provider.
      provider_id: id of the provider that supplied this record.
      product_id: provider product identifier (may differ from scene_id).
      collection_id: collection name/identifier (e.g. "sentinel-2-l2a").
      satellite_name: e.g. "Sentinel-2A".
      sensor_name: e.g. "MSI".
      product_type: e.g. "L2A", "L1C".
      source_url: validated public product URL (SSRF-checked).
      metadata_url: validated public metadata URL (SSRF-checked).
      bounding_box: coverage bounding box (WGS84) or None.
      geometry: GeoJSON geometry dict as reported (if any) or None.
      center_coordinates: coverage centre derived geometrically from
          bounding_box (geometry only - NOT an event location) or None.
      coordinate_reference_system: EPSG code string e.g. "EPSG:4326".
      spatial_resolution_meters: provider-reported ground resolution.
      acquisition_time: when the sensor captured the scene (provider
          reported; None when unavailable - never guessed).
      published_time: when the product was published (distinct from
          acquisition_time).
      fetched_at: when WE fetched this metadata (set by the search layer,
          never from provider metadata).
      processing_time: processing duration reported by provider, if any.
      cloud_cover_percentage: 0..100 provider-reported value or None.
      band_information: list of band descriptors as reported, or None.
      processing_level: e.g. "L1C", "L2A" or None.
      quality_indicators: provider quality flags/markings as reported.
      availability_status: SatelliteAvailabilityStatus.
      acquisition_type: SatelliteAcquisitionType (see enum docstring).
      acquisition_evidence: short string explaining how acquisition_type
          was derived (never None when type is LIVE).
      verification_status: SatelliteVerificationStatus.
      license: licence string as reported by provider.
      usage_constraints: usage constraints string as reported.
      metadata_verified_at: last metadata verification time.
      last_checked_at: time of last availability check.
      status: SatelliteSourceStatus of the last known provider state.
      extra: unknown provider fields preserved verbatim.
    """

    scene_id: Optional[str] = None
    provider_id: Optional[str] = None
    product_id: Optional[str] = None
    collection_id: Optional[str] = None
    satellite_name: Optional[str] = None
    sensor_name: Optional[str] = None
    product_type: Optional[str] = None
    source_url: Optional[str] = None
    metadata_url: Optional[str] = None
    bounding_box: Optional[BoundingBox] = None
    geometry: Optional[dict] = None
    center_coordinates: Optional[tuple[float, float]] = None
    coordinate_reference_system: Optional[str] = None
    spatial_resolution_meters: Optional[float] = None
    acquisition_time: Optional[datetime] = None
    published_time: Optional[datetime] = None
    fetched_at: Optional[datetime] = None
    processing_time: Optional[float] = None
    cloud_cover_percentage: Optional[float] = None
    band_information: Optional[list] = None
    processing_level: Optional[str] = None
    quality_indicators: Optional[dict] = None
    availability_status: SatelliteAvailabilityStatus = SatelliteAvailabilityStatus.UNKNOWN
    acquisition_type: SatelliteAcquisitionType = SatelliteAcquisitionType.UNKNOWN
    acquisition_evidence: Optional[str] = None
    verification_status: SatelliteVerificationStatus = SatelliteVerificationStatus.UNVERIFIED
    license: Optional[str] = None
    usage_constraints: Optional[str] = None
    metadata_verified_at: Optional[datetime] = None
    last_checked_at: Optional[datetime] = None
    status: Optional[SatelliteSourceStatus] = None
    extra: dict = field(default_factory=dict)


@dataclass
class SatelliteSearchQuery:
    """Unified search query.

    Every filter is optional. Unsupported filters for a given provider
    are ignored by that provider and must be surfaced via its capability
    metadata — the search layer never silently pretends a filter was
    applied. Unsupported/unknown filter values are dropped by the
    normaliser (logged via ``dropped_filters`` in the result).
    """

    bounding_box: Optional[BoundingBox] = None
    datetime_from: Optional[datetime] = None
    datetime_to: Optional[datetime] = None
    collection: Optional[str] = None
    satellites: Optional[list[str]] = None
    sensors: Optional[list[str]] = None
    max_cloud_cover: Optional[float] = None
    spatial_resolution_max_meters: Optional[float] = None
    product_types: Optional[list[str]] = None
    acquisition_type: Optional[SatelliteAcquisitionType] = None
    limit: int = 20
    offset: int = 0
    sort_by: Optional[str] = None          # e.g. "acquisition_time_desc"
    sort_order: Optional[str] = None        # "asc" | "desc"


@dataclass
class SatelliteSearchResult:
    """One page of search results from a provider."""

    scenes: list[SatelliteScene] = field(default_factory=list)
    total: Optional[int] = None
    limit: int = 20
    offset: int = 0
    provider_name: Optional[str] = None
    dropped_filters: list[str] = field(default_factory=list)
    fetched_at: Optional[datetime] = None
    extra: dict = field(default_factory=dict)

    def __len__(self) -> int:
        return len(self.scenes)


def now_utc() -> datetime:
    """Project-consistent UTC timestamp helper."""
    return datetime.now(timezone.utc)
