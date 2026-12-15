"""Part 34 Phase D Batch 2 — Camera domain models.

Pure Python data models (no DB persistence in this batch: the production
schema must not be modified until a separate migration proposal is
approved).

Conventions follow the project:
- Enums instead of magic strings.
- No coordinate is ever invented: coordinate fields may be None when the
  source does not provide them.
- Snapshot vs LIVE_STREAM vs METADATA_ONLY are kept strictly separate
  (a snapshot URL must never be presented as a live stream).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Optional

from app.services.geocoding.providers import ConfidenceTier, PrecisionTier


# Content types (how the camera provides data).
class CameraContentType(str, Enum):
    LIVE_STREAM = "live_stream"
    SNAPSHOT = "snapshot"
    METADATA_ONLY = "metadata_only"


# Functional categories of public cameras.
class CameraCategory(str, Enum):
    TRAFFIC = "traffic"
    CITY_INFRASTRUCTURE = "city_infrastructure"
    WEATHER = "weather"
    ENVIRONMENTAL = "environmental"
    PUBLIC_TRANSPORT = "public_transport"


# Source status (unified CameraSourceStatus enum). States per spec:
#   ACTIVE    - verified source available
#   DEGRADED  - source partially working / degraded
#   OFFLINE   - verification of availability failed
#   BLOCKED   - access is denied/blocked by policy
#   UNVERIFIED - no verification performed
#   NOT_CONFIGURED - provider settings not available
class CameraSourceStatus(str, Enum):
    ACTIVE = "active"
    DEGRADED = "degraded"
    OFFLINE = "offline"
    BLOCKED = "blocked"
    UNVERIFIED = "unverified"
    NOT_CONFIGURED = "not_configured"


@dataclass
class CameraRecord:
    """Unified camera data model.

    Fields:
      id: unique camera identifier as reported by the provider.
      provider_id: id of the provider that supplied this record.
      provider_name: provider name (e.g. "example-cams").
      camera_id: provider's own camera id (may equal `id` when unique).
      camera_name: human-readable name.
      description: optional description.
      category: CameraCategory (functional category).
      country: country name (as reported by source; may be None).
      region: region/province name (optional).
      city: city name (optional).
      latitude: Optional[float]; None when the source did not provide one.
      longitude: Optional[float]; None when the source did not provide one.
      coordinate_source: where the coordinate came from
          (e.g. "provider_api", "gazetteer", None when unknown).
      coordinate_precision: PrecisionTier (or None).
      coordinate_confidence: ConfidenceTier (or None).
      stream_url: Optional[str] - direct live stream URL (validated public).
      snapshot_url: Optional[str] - static snapshot URL (validated public).
      content_type: CameraContentType - derived: LIVE_STREAM if
          stream_url present, else SNAPSHOT if snapshot_url present,
          else METADATA_ONLY.
      usage_terms: Optional[str] - usage terms/license when provided by source.
      license: Optional[str] - license when provided by source.
      status: CameraSourceStatus - status of the camera record as last known.
      last_checked_at: Optional[datetime] - time of last verification check.
      last_updated_at: Optional[datetime] - time of last data update.
      source_url: Optional[str] - original source URL (validated public).
      verification: Optional[str] - verification evidence description.
    """

    id: Optional[int] = None
    provider_id: Optional[int] = None
    provider_name: Optional[str] = None
    camera_id: Optional[int] = None
    camera_name: Optional[str] = None
    description: Optional[str] = None
    category: Optional[CameraCategory] = None
    country: Optional[str] = None
    region: Optional[str] = None
    city: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    coordinate_source: Optional[str] = None
    coordinate_precision: Optional[PrecisionTier] = None
    coordinate_confidence: Optional[ConfidenceTier] = None
    stream_url: Optional[str] = None
    snapshot_url: Optional[str] = None
    content_type: CameraContentType = CameraContentType.METADATA_ONLY
    usage_terms: Optional[str] = None
    license: Optional[str] = None
    status: Optional[CameraSourceStatus] = None
    last_checked_at: Optional[datetime] = None
    last_updated_at: Optional[datetime] = None
    source_url: Optional[str] = None
    verification: Optional[str] = None
    extra: dict = field(default_factory=dict)


def now_utc() -> datetime:
    """Project-consistent UTC timestamp helper."""
    return datetime.now(timezone.utc)
