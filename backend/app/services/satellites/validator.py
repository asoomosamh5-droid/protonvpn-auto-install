"""Part 35 Phase D Batch 3 — Satellite Metadata Validator.

Validates provider-reported metadata for:
  - Bounding box bounds, CRS (WGS84/EPSG:4326), coordinate ordering
  - Cloud cover percentage range [0, 100]
  - Temporal consistency: fetched_at >= acquisition_time when both present
  - Acquisition type evidence for LIVE classification
  - CRS normalisation and validation
  - Spatial resolution positive numeric
  - Provider URL SSRF safety (delegates to url_security)
  - Download size limits
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any, Optional

from app.services.satellites.models import (
    BoundingBox,
    SatelliteAcquisitionType,
    SatelliteScene,
)
from app.core.url_security import validate_public_fetch_url


_MAX_DOWNLOAD_BYTES = 200 * 1024 * 1024  # 200 MiB default limit
_CLOUD_MIN = 0.0
_CLOUD_MAX = 100.0


class ValidationError(ValueError):
    """Raised when metadata fails validation."""
    pass


def validate_bounding_box(bb: Optional[BoundingBox]) -> bool:
    """Validate bounding box coordinates and CRS.

    Returns True if valid, raises ValidationError if invalid.
    """
    if bb is None:
        return True  # None is valid (unavailable)
    if not bb.is_valid():
        raise ValidationError(
            f"Invalid bounding box: west={bb.west}, south={bb.south}, "
            f"east={bb.east}, north={bb.north}. Must have "
            f"-180<=west<east<=180, -90<=south<north<=90"
        )
    return True


def validate_cloud_cover(cc: Optional[float]) -> bool:
    """Validate cloud cover percentage is in [0, 100]."""
    if cc is None:
        return True
    if not isinstance(cc, (int, float)):
        raise ValidationError(f"Cloud cover must be numeric, got {type(cc).__name__}")
    if not (_CLOUD_MIN <= cc <= _CLOUD_MAX):
        raise ValidationError(f"Cloud cover {cc} out of range [{_CLOUD_MIN}, {_CLOUD_MAX}]")
    return True


def validate_temporal_consistency(
    acquisition_time: Optional[datetime],
    published_time: Optional[datetime],
    fetched_at: Optional[datetime],
) -> bool:
    """Validate temporal fields are consistent.

    - acquisition_time and published_time may be None
    - If both acquisition_time and fetched_at are present:
      fetched_at MUST be >= acquisition_time (we fetched after the scene
      was acquired). If not, raises ValidationError.
    """
    if acquisition_time is not None and fetched_at is not None:
        if fetched_at < acquisition_time:
            raise ValidationError(
                f"Temporal inconsistency: fetched_at ({fetched_at.isoformat()}) "
                f"is before acquisition_time ({acquisition_time.isoformat()})"
            )
    return True


def validate_acquisition_type_evidence(
    acq_type: SatelliteAcquisitionType,
    evidence: Optional[str],
) -> bool:
    """Validate that LIVE classification has explicit evidence."""
    if acq_type == SatelliteAcquisitionType.LIVE:
        if not evidence or not str(evidence).strip():
            raise ValidationError(
                "LIVE acquisition type requires non-empty evidence string"
            )
    return True


def validate_spatial_resolution(res: Optional[float]) -> bool:
    """Validate spatial resolution is positive numeric when present."""
    if res is None:
        return True
    if not isinstance(res, (int, float)):
        raise ValidationError("Spatial resolution must be numeric")
    if res <= 0:
        raise ValidationError("Spatial resolution must be positive")
    return True


def validate_crs(crs: Optional[str]) -> Optional[str]:
    """Normalise and validate CRS. Returns normalised CRS string or None.
    Raises ValidationError if CRS is present but not WGS84-compatible.
    """
    if not crs:
        return None
    c = crs.strip().upper()
    if c in ("EPSG:4326", "4326", "WGS84", "WGS-84"):
        return "EPSG:4326"
    raise ValidationError(f"Unsupported CRS: {crs}. Only EPSG:4326/WGS84 is accepted.")


def validate_download_size_limit(content_length: Optional[int],
                                  limit: int = _MAX_DOWNLOAD_BYTES) -> bool:
    """Validate that expected download size does not exceed limit."""
    if content_length is None:
        return True
    if not isinstance(content_length, int):
        return True
    if content_length > limit:
        raise ValidationError(
            f"Download size {content_length} bytes exceeds limit {limit} bytes"
        )
    return True


async def validate_provider_urls(scene: SatelliteScene) -> tuple[bool, Optional[str]]:
    """Validate both source_url and metadata_url via SSRF protection.
    Returns (ok, error_message). Safe to call on None URLs.
    """
    if scene.source_url:
        try:
            await validate_public_fetch_url(scene.source_url)
        except ValueError as e:
            return False, f"source_url failed SSRF validation: {e}"
    if scene.metadata_url:
        try:
            await validate_public_fetch_url(scene.metadata_url)
        except ValueError as e:
            return False, f"metadata_url failed SSRF validation: {e}"
    return True, None


def validate_scene(scene: SatelliteScene) -> list[str]:
    """Run all validations on a SatelliteScene. Returns list of error
    messages (empty if all passed). Does not raise; collects errors.
    """
    errors: list[str] = []

    # Bounding box
    try:
        validate_bounding_box(scene.bounding_box)
    except ValidationError as e:
        errors.append(str(e))

    # Cloud cover
    try:
        validate_cloud_cover(scene.cloud_cover_percentage)
    except ValidationError as e:
        errors.append(str(e))

    # Temporal consistency
    try:
        validate_temporal_consistency(
            scene.acquisition_time,
            scene.published_time,
            scene.fetched_at,
        )
    except ValidationError as e:
        errors.append(str(e))

    # Acquisition type evidence
    try:
        validate_acquisition_type_evidence(
            scene.acquisition_type,
            scene.acquisition_evidence,
        )
    except ValidationError as e:
        errors.append(str(e))

    # Spatial resolution
    try:
        validate_spatial_resolution(scene.spatial_resolution_meters)
    except ValidationError as e:
        errors.append(str(e))

    # CRS
    try:
        validate_crs(scene.coordinate_reference_system)
    except ValidationError as e:
        errors.append(str(e))

    # URLs (note: async SSRF validation done separately via validate_provider_urls)

    return errors


def redact_secrets(text: Optional[str]) -> Optional[str]:
    """Remove common secret patterns (API keys, tokens) from logs/reports."""
    if not text:
        return text
    patterns = [
        r'(?i)(api[_-]?key|token|secret|password|access[_-]?key|client[_-]?secret)\s*=\s*[^\s,;]+',
        r'(?i)(api[_-]?key|token|secret|password|access[_-]?key|client[_-]?secret)\s*:\s*[^\s,;]+',
        r'[A-Za-z0-9_\-]{32,}',
    ]
    out = text
    for pat in patterns:
        out = re.sub(pat, "[REDACTED]", out)
    return out


import re
from datetime import datetime
