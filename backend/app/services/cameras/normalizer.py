"""Part 34 Phase D Batch 2 — Camera Normalizer.

Converts raw provider payloads (list[dict]) into unified CameraRecord
models, with validation:
  - Coordinates must be valid (lat -90..90, lng -180..180); invalid
    coordinates are dropped (never "fixed" by guessing).
  - Stream/snapshot/source URLs must pass SSRF validation
    (validate_public_fetch_url); unsafe URLs are rejected.
  - content_type is DERIVED from which URLs are present:
        stream_url      -> LIVE_STREAM
        snapshot_url    -> SNAPSHOT
        neither         -> METADATA_ONLY
    A snapshot is never upgraded to LIVE_STREAM.
  - Unknown fields are preserved in ``extra``.
"""

from __future__ import annotations

import re
from typing import Any, List, Optional

from app.core.url_security import validate_public_fetch_url
from app.services.cameras.models import (
    CameraRecord,
    CameraContentType,
    CameraCategory,
)
from app.services.geo import validate_coordinates


_MAX_TEXT = 1000


def _clean_str(v: Any, max_len: int = _MAX_TEXT) -> Optional[str]:
    if v is None:
        return None
    s = str(v).strip()
    if not s:
        return None
    return s[:max_len]


def _parse_category(raw: Any) -> Optional[CameraCategory]:
    if raw is None:
        return None
    s = str(raw).strip().lower()
    if not s:
        return None
    for cat in CameraCategory:
        if cat.value == s or cat.name.lower() == s:
            return cat
    # Aliases from common provider vocabularies
    aliases = {
        "traffic_camera": CameraCategory.TRAFFIC,
        "traffic": CameraCategory.TRAFFIC,
        "city": CameraCategory.CITY_INFRASTRUCTURE,
        "infrastructure": CameraCategory.CITY_INFRASTRUCTURE,
        "cctv": CameraCategory.CITY_INFRASTRUCTURE,
        "weather_station": CameraCategory.WEATHER,
        "transport": CameraCategory.PUBLIC_TRANSPORT,
        "transit": CameraCategory.PUBLIC_TRANSPORT,
        "environment": CameraCategory.ENVIRONMENTAL,
        "monitoring": CameraCategory.ENVIRONMENTAL,
    }
    return aliases.get(s)


def _parse_float(v: Any) -> Optional[float]:
    if v is None or v == "":
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


async def _validate_url(url: Optional[str]) -> Optional[str]:
    """Validate a URL via SSRF protection. Returns URL or None if unsafe."""
    if not url:
        return None
    try:
        return await validate_public_fetch_url(url)
    except ValueError:
        return None


async def _derive_content_type(
    stream_url: Optional[str],
    snapshot_url: Optional[str],
) -> CameraContentType:
    """Derive content type. Stream wins; snapshot never upgrades to LIVE."""
    if stream_url:
        return CameraContentType.LIVE_STREAM
    if snapshot_url:
        return CameraContentType.SNAPSHOT
    return CameraContentType.METADATA_ONLY


class CameraNormalizer:
    """Normalization with SSRF validation and coordinate checks."""

    async def normalize(self, raw_list: List[dict[str, Any]],
                        provider_name: str,
                        provider_id: Optional[int] = None) -> List[CameraRecord]:
        """Normalize a list of raw dicts into CameraRecord list.

        Each item is validated independently; invalid URLs are dropped
        (field nulled) rather than failing the whole batch. Invalid
        coordinates are dropped to None; the camera is kept with
        METADATA_ONLY content if appropriate.
        """
        results: List[CameraRecord] = []
        for raw_item in raw_list or []:
            if not isinstance(raw_item, dict):
                continue
            results.append(await self.normalize_one(raw_item, provider_name, provider_id))
        return results

    async def normalize_one(self, raw: dict[str, Any],
                            provider_name: str,
                            provider_id: Optional[int] = None) -> CameraRecord:
        """Normalize a single raw record."""
        # --- identity ---
        camera_id = _parse_float(raw.get("camera_id") or raw.get("id"))
        cam_id_int = int(camera_id) if camera_id is not None else None

        # --- urls (SSRF validated) ---
        stream_url = await _validate_url(_clean_str(raw.get("stream_url")))
        snapshot_url = await _validate_url(_clean_str(raw.get("snapshot_url")))
        source_url = await _validate_url(_clean_str(raw.get("source_url") or raw.get("url")))

        # --- coordinates: valid or None (never guessed) ---
        lat = _parse_float(raw.get("latitude") or raw.get("lat"))
        lng = _parse_float(raw.get("longitude") or raw.get("lng") or raw.get("lon"))
        coord_source = _clean_str(raw.get("coordinate_source"))
        coordinate_valid = validate_coordinates(lat, lng) if lat is not None and lng is not None else False
        if not coordinate_valid:
            lat, lng = None, None
            coord_source = None  # cannot verify source when coordinates dropped
            # Precision/confidence become UNKNOWN when coordinates are null
            from app.services.geocoding.providers import ConfidenceTier, PrecisionTier
            coord_precision = PrecisionTier.UNKNOWN
            coord_confidence = ConfidenceTier.UNKNOWN
        else:
            from app.services.geocoding.providers import ConfidenceTier, PrecisionTier
            # Provider-reported coordinates: MEDIUM confidence unless the
            # provider marked it differently.
            raw_precision = raw.get("coordinate_precision")
            raw_confidence = raw.get("coordinate_confidence")
            coord_precision = _match_enum(PrecisionTier, raw_precision) or PrecisionTier.CITY
            coord_confidence = _match_enum(ConfidenceTier, raw_confidence) or ConfidenceTier.MEDIUM
            if coord_source is None:
                coord_source = "provider_api"

        # --- content type derived from present URLs ---
        content_type = await _derive_content_type(stream_url, snapshot_url)

        # --- timestamps: only accept valid ISO-ish strings (leave None otherwise) ---
        last_checked = _parse_dt(raw.get("last_checked_at"))
        last_updated = _parse_dt(raw.get("last_updated_at"))

        # --- status (lowercase member lookup) ---
        status_raw = raw.get("status")
        status = None
        if status_raw is not None:
            from app.services.cameras.models import CameraSourceStatus
            status = _match_enum(CameraSourceStatus, status_raw)

        extra = {k: v for k, v in raw.items()
                 if k not in _KNOWN_KEYS}

        return CameraRecord(
            id=cam_id_int,
            provider_id=provider_id,
            provider_name=provider_name,
            camera_id=cam_id_int,
            camera_name=_clean_str(raw.get("camera_name") or raw.get("name")),
            description=_clean_str(raw.get("description")),
            category=_parse_category(raw.get("category")),
            country=_clean_str(raw.get("country")),
            region=_clean_str(raw.get("region")),
            city=_clean_str(raw.get("city")),
            latitude=lat,
            longitude=lng,
            coordinate_source=coord_source,
            coordinate_precision=coord_precision if coordinate_valid else coord_precision,
            coordinate_confidence=coord_confidence if coordinate_valid else coord_confidence,
            stream_url=stream_url,
            snapshot_url=snapshot_url,
            content_type=content_type,
            usage_terms=_clean_str(raw.get("usage_terms")),
            license=_clean_str(raw.get("license")),
            status=status,
            last_checked_at=last_checked,
            last_updated_at=last_updated,
            source_url=source_url,
            verification=_clean_str(raw.get("verification")),
            extra=extra,
        )


_KNOWN_KEYS = {
    "id", "camera_id", "provider_id", "provider_name", "camera_name", "name",
    "description", "category", "country", "region", "city",
    "latitude", "lat", "longitude", "lng", "lon",
    "coordinate_source", "coordinate_precision", "coordinate_confidence",
    "stream_url", "snapshot_url", "url", "source_url",
    "usage_terms", "license", "status",
    "last_checked_at", "last_updated_at", "verification",
}


def _match_enum(enum_cls, value):
    if value is None:
        return None
    s = str(value).strip().lower()
    for member in enum_cls:
        if member.value == s or member.name.lower() == s:
            return member
    return None


def _parse_dt(v):
    from datetime import datetime
    if v is None:
        return None
    if isinstance(v, datetime):
        return v
    s = str(v).strip()
    if not s:
        return None
    # ISO 8601 with Z
    try:
        if s.endswith("Z"):
            s = s[:-1] + "+00:00"
        return datetime.fromisoformat(s)
    except ValueError:
        return None


def redact_secrets(text: Optional[str]) -> Optional[str]:
    """Remove common secret patterns (API keys, tokens) from logs/reports."""
    if not text:
        return text
    patterns = [
        r'(?i)(api[_-]?key|token|secret|password)\s*=\s*[^\s,;]+',
        r'(?i)(api[_-]?key|token|secret|password)\s*:\s*[^\s,;]+',
        r'[A-Za-z0-9_-]{32,}',
    ]
    out = text
    for pat in patterns:
        out = re.sub(pat, "[REDACTED]", out)
    return out
