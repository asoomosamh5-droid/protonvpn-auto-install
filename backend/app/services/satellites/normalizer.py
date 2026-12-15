"""Part 35 Phase D Batch 3 — Satellite Normalizer.

Converts raw provider payloads (list[dict]) into unified SatelliteScene
models, with validation:
  - Source URLs must pass SSRF validation
  - Bounding box CRS must be WGS84 / EPSG:4326 (or equivalent)
  - Cloud cover percentage must be 0..100 when present
  - Acquisition timestamps: fetched_at and acquisition_time must be
    distinguishable; fetched_at must never be before acquisition_time
  - Acquisition type is derived from provider signals + explicit evidence
  - A metadata-only result never upgrades to LIVE without explicit
    provider evidence flag
  - Unknown fields are preserved in ``extra``
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any, List, Optional

from app.core.url_security import validate_public_fetch_url
from app.services.satellites.models import (
    BoundingBox,
    SatelliteAcquisitionType,
    SatelliteAvailabilityStatus,
    SatelliteScene,
    SatelliteSourceStatus,
    SatelliteVerificationStatus,
)

_MAX_TEXT = 1000
_CLOUD_MIN = 0.0
_CLOUD_MAX = 100.0


def _clean_str(v: Any, max_len: int = _MAX_TEXT) -> Optional[str]:
    if v is None:
        return None
    s = str(v).strip()
    if not s:
        return None
    return s[:max_len]


def _parse_float(v: Any) -> Optional[float]:
    if v is None or v == "":
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _parse_dt(v: Any) -> Optional[datetime]:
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


def _match_enum(enum_cls, value):
    if value is None:
        return None
    s = str(value).strip().lower()
    for member in enum_cls:
        if member.value == s or member.name.lower() == s:
            return member
    return None


async def _validate_url(url: Optional[str]) -> Optional[str]:
    """Validate a URL via SSRF protection. Returns URL or None if unsafe."""
    if not url:
        return None
    try:
        return await validate_public_fetch_url(url)
    except ValueError:
        return None


def _validate_cloud_cover(value: Any) -> Optional[float]:
    """Validate cloud_cover_percentage is numeric in [0, 100]."""
    cv = _parse_float(value)
    if cv is None:
        return None
    if not (_CLOUD_MIN <= cv <= _CLOUD_MAX):
        return None
    return round(cv, 2)


def _validate_crs(crs: Optional[str]) -> Optional[str]:
    """Normalise CRS to a known value; return None when unavailable."""
    if not crs:
        return None
    c = crs.strip().upper()
    # Accept common WGS84 designations
    if c in ("EPSG:4326", "4326", "WGS84", "WGS-84"):
        return "EPSG:4326"
    return None


def _classify_acquisition_type(
    provider_signals: dict[str, Any],
    explicit_type: Optional[str] = None,
) -> tuple[SatelliteAcquisitionType, Optional[str]]:
    """Derive SatelliteAcquisitionType from provider signals + optional
    explicit type flag + evidence string.

    Rules (priority order, documented in the provider contract):
      1. If ``explicit_type`` is supplied and the provider confirms
         LIVE evidence → LIVE + evidence string.
      2. If provider declares ``near_real_time`` → NEAR_REAL_TIME.
      3. If acquisition_time is within recent window (configurable)
         and not NRT/LIVE → RECENT.
      4. If acquisition_time is older or unavailable → ARCHIVE.
      5. If no imagery, only metadata → METADATA_ONLY.
      6. Otherwise → UNKNOWN.
    """
    from app.services.satellites.models import (
        SatelliteAcquisitionType as _SatAcq,
        SatelliteAvailabilityStatus as _SatAvail,
    )

    exp = explicit_type
    if exp:
        # Map lowercase/exact match to enum
        for _t in _SatAcq:
            if _t.value == exp.lower() or _t.name == exp.upper():
                # Provider must also confirm LIVE has explicit evidence
                if _t == _SatAcq.LIVE and not provider_signals.get("live_evidence"):
                    # Not live without evidence → fall through
                    pass
                else:
                    return _t, provider_signals.get("live_evidence")
        # Explicit type not recognised or not viable → continue

    # No explicit viable type; derive from signals
    acquisition_time = provider_signals.get("acquisition_time")
    published_time = provider_signals.get("published_time")

    # Check if provider explicitly marked LIVE with evidence
    live_evidence = provider_signals.get("live_evidence")
    if live_evidence and not exp:
        return _SatAcq.LIVE, str(live_evidence)

    # If acquisition_time is present and relatively recent (default 30d)
    if acquisition_time is not None:
        now = __import__("datetime").datetime.now(__import__("datetime").timezone.utc)
        delta = (now - acquisition_time).days
        if delta < 0:
            delta = abs(delta)
        if delta <= 30 and live_evidence is None:
            return _SatAcq.RECENT, None
        if delta > 30:
            return _SatAcq.ARCHIVE, None

    # No acquisition_time → metadata only
    if published_time is not None and acquisition_time is None:
        return _SatAcq.METADATA_ONLY, None

    return _SatAcq.UNKNOWN, None


class SatelliteNormalizer:
    """Normalization with SSRF validation, CRS checks, and acquisition
    type classification. Never invents coordinates or promotes metadata
    to LIVE without explicit provider evidence."""

    async def normalize(self, raw_list: List[dict[str, Any]]) -> List[SatelliteScene]:
        """Normalize a list of raw dicts into SatelliteScene list.

        Each item is validated independently; invalid fields are dropped
        (nulled / defaulted) rather than failing the whole batch.
        """
        results: List[SatelliteScene] = []
        for raw_item in raw_list or []:
            if not isinstance(raw_item, dict):
                continue
            results.append(await self.normalize_one(raw_item))
        return results

    async def normalize_one(self, raw: dict[str, Any]) -> SatelliteScene:
        """Normalize a single raw record into a SatelliteScene."""
        # --- identity fields (None when unavailable) ---
        scene_id = _clean_str(raw.get("scene_id"))
        product_id = _clean_str(raw.get("product_id"))
        collection_id = _clean_str(raw.get("collection_id"))
        satellite_name = _clean_str(raw.get("satellite_name"))
        sensor_name = _clean_str(raw.get("sensor_name"))

        # --- URLs: SSRF validated ---
        source_url = await _validate_url(_clean_str(raw.get("source_url")))
        metadata_url = await _validate_url(_clean_str(raw.get("metadata_url")))

        # --- Bounding box ---
        bb_raw = raw.get("bounding_box")
        bounding_box: Optional[BoundingBox] = None
        if isinstance(bb_raw, dict):
            west = _parse_float(bb_raw.get("west"))
            south = _parse_float(bb_raw.get("south"))
            east = _parse_float(bb_raw.get("east"))
            north = _parse_float(bb_raw.get("north"))
            if west is not None and south is not None and east is not None and north is not None:
                bounding_box = BoundingBox(west=west, south=south, east=east, north=north)
                # Validate CRS if present; drop bounding_box if CRS is not WGS84
                crs = _validate_crs(_clean_str(bb_raw.get("coordinate_reference_system")))
                if crs is None and _clean_str(bb_raw.get("coordinate_reference_system")):
                    # CRS not recognised → drop bbox to None
                    bounding_box = None

        # --- geometry centre (geometry only, not event location) ---
        center_coords: Optional[tuple[float, float]] = None
        if bounding_box is not None:
            center_coords = bounding_box.center()

        # --- geometry dict from provider ---
        geometry_raw = raw.get("geometry")
        geometry: Optional[dict] = None
        if isinstance(geometry_raw, dict):
            geometry = geometry_raw

        # --- coordinate reference system ---
        crs_raw = _clean_str(raw.get("coordinate_reference_system"))
        coordinate_reference_system = _validate_crs(crs_raw)

        # --- spatial resolution ---
        spatial_resolution_meters = _parse_float(raw.get("spatial_resolution_meters"))

        # --- cloud cover validation ---
        cloud_cover_pct = _validate_cloud_cover(raw.get("cloud_cover_percentage"))

        # --- acquisition time / published time / fetched_at distinction ---
        acquisition_time = _parse_dt(raw.get("acquisition_time"))
        published_time = _parse_dt(raw.get("published_time"))
        fetched_at = _parse_dt(raw.get("fetched_at"))

        # --- ensure fetched_at >= acquisition_time when both present ---
        if acquisition_time is not None and fetched_at is not None:
            if fetched_at < acquisition_time:
                # Swap labels to maintain semantic invariant:
                # fetched_at is "when we fetched it" — it must be >= acquisition_time
                # We document the inversion rather than silently swap
                fetched_at = None  # invalidate one to avoid confusion

        # --- processing time ---
        processing_time = _parse_float(raw.get("processing_time"))

        # --- quality indicators ---
        quality_indicators_raw = raw.get("quality_indicators")
        quality_indicators: Optional[dict] = None
        if isinstance(quality_indicators_raw, dict):
            quality_indicators = quality_indicators_raw

        # --- licence ---
        license_raw = _clean_str(raw.get("license"))

        # --- usage constraints ---
        usage_constraints_raw = _clean_str(raw.get("usage_constraints"))

        # --- metadata verified at ---
        metadata_verified_at = _parse_dt(raw.get("metadata_verified_at"))

        # --- last checked at ---
        last_checked_at = _parse_dt(raw.get("last_checked_at"))

        # --- status ---
        status_raw = raw.get("status")
        from app.services.satellites.models import SatelliteSourceStatus
        status = _match_enum(SatelliteSourceStatus, status_raw)

        # --- acquisition type classification ---
        provider_signals = {
            "acquisition_time": acquisition_time,
            "published_time": published_time,
            "live_evidence": raw.get("acquisition_evidence"),
        }
        acquisition_type, acquisition_evidence = _classify_acquisition_type(
            provider_signals, explicit_type=_clean_str(raw.get("acquisition_type"))
        )

        # --- availability status ---
        avail_raw = raw.get("availability_status")
        from app.services.satellites.models import SatelliteAvailabilityStatus
        availability_status = _match_enum(SatelliteAvailabilityStatus, avail_raw)
        if availability_status is None:
            availability_status = SatelliteAvailabilityStatus.UNKNOWN

        # --- verification status ---
        verification_status_raw = raw.get("verification_status")
        from app.services.satellites.models import SatelliteVerificationStatus
        verification_status = _match_enum(SatelliteVerificationStatus, verification_status_raw)
        if verification_status is None:
            verification_status = SatelliteVerificationStatus.UNVERIFIED

        # --- extra: preserve any unknown keys ---
        extra = {k: v for k, v in raw.items()
                 if k not in _KNOWN_KEYS}

        return SatelliteScene(
            scene_id=scene_id,
            provider_id=_clean_str(raw.get("provider_id")),
            product_id=product_id,
            collection_id=collection_id,
            satellite_name=satellite_name,
            sensor_name=sensor_name,
            product_type=_clean_str(raw.get("product_type")),
            source_url=source_url,
            metadata_url=metadata_url,
            bounding_box=bounding_box,
            geometry=geometry,
            center_coordinates=center_coords,
            coordinate_reference_system=coordinate_reference_system,
            spatial_resolution_meters=spatial_resolution_meters,
            acquisition_time=acquisition_time,
            published_time=published_time,
            fetched_at=fetched_at,
            processing_time=processing_time,
            cloud_cover_percentage=cloud_cover_pct,
            band_information=_clean_str(raw.get("band_information")),
            processing_level=_clean_str(raw.get("processing_level")),
            quality_indicators=quality_indicators,
            availability_status=availability_status,
            acquisition_type=acquisition_type,
            acquisition_evidence=acquisition_evidence,
            verification_status=verification_status,
            license=license_raw,
            usage_constraints=usage_constraints_raw,
            metadata_verified_at=metadata_verified_at,
            last_checked_at=last_checked_at,
            status=status,
            extra=extra,
        )


_KNOWN_KEYS = {
    "scene_id",
    "provider_id",
    "product_id",
    "collection_id",
    "satellite_name",
    "sensor_name",
    "product_type",
    "source_url",
    "metadata_url",
    "bounding_box",
    "west",
    "south",
    "east",
    "north",
    "coordinate_reference_system",
    "geometry",
    "acquisition_time",
    "published_time",
    "fetched_at",
    "processing_time",
    "cloud_cover_percentage",
    "band_information",
    "processing_level",
    "quality_indicators",
    "license",
    "usage_constraints",
    "availability_status",
    "acquisition_type",
    "acquisition_evidence",
    "verification_status",
    "status",
    "extra",
}
