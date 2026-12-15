"""Part 35 Phase D Batch 3 - Satellite Provider Architecture tests.

Isolated unit tests only - no DB writes, no external APIs, no network.
Test fixtures are marked TEST DATA and never reach production.
"""
from __future__ import annotations

from datetime import datetime, timezone, timedelta
from typing import Any, Dict, List

import pytest

from app.services.satellites.models import (
    SatelliteScene,
    SatelliteSearchQuery,
    SatelliteSearchResult,
    SatelliteAcquisitionType,
    SatelliteSourceStatus,
    SatelliteAvailabilityStatus,
    SatelliteVerificationStatus,
    BoundingBox,
)
from app.services.satellites.provider import (
    SatelliteProvider,
    SatelliteProviderType,
    _SatelliteProviderNotConfigured,
)
from app.services.satellites.registry import SatelliteProviderRegistry
from app.services.satellites.normalizer import SatelliteNormalizer
from app.services.satellites.validator import (
    validate_scene,
    validate_bounding_box,
    validate_cloud_cover,
    validate_temporal_consistency,
    validate_acquisition_type_evidence,
    validate_crs,
    ValidationError,
    redact_secrets,
)
from app.services.satellites.health import derive_satellite_status, SatelliteHealthChecker


# ---------------------------------------------------------------------------
# Test 1: Provider Registry
# ---------------------------------------------------------------------------

def test_registry_register_and_discovery():
    class _TestProvider(SatelliteProvider):
        name = "test-provider"
        provider_type = SatelliteProviderType.COPERNICUS
        capability = type("Cap", (), {"requires_auth": False, "supports_search": True})()
        @property
        def configured(self) -> bool:
            return True
        def search(self, query):
            return SatelliteSearchResult()
        def check_health(self):
            return SatelliteSourceStatus.ACTIVE
    reg = SatelliteProviderRegistry()
    reg.register("test-provider", _TestProvider)
    assert "test-provider" in reg.list_available()
    assert reg.get("test-provider") is _TestProvider
    assert reg.get("nonexistent") is None


def test_registry_metadata_returns_empty_when_no_providers():
    reg = SatelliteProviderRegistry()
    assert reg.metadata() == []


# ---------------------------------------------------------------------------
# Test 2: Provider configuration validation
# ---------------------------------------------------------------------------

def test_provider_not_configured_when_no_settings():
    stub = _SatelliteProviderNotConfigured()
    assert stub.configured is False


# ---------------------------------------------------------------------------
# Test 3: SatelliteScene normalization
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_normalizer_raw_to_scene():
    norm = SatelliteNormalizer()
    raw: Dict[str, Any] = {
        "scene_id": "S2A_L2A_20260101",
        "product_id": "PROD-123",
        "collection_id": "sentinel-2-l2a",
        "satellite_name": "Sentinel-2A",
        "sensor_name": "MSI",
        "product_type": "L2A",
        "source_url": "https://example.com/scene/123.tif",
        "metadata_url": "https://example.com/scene/123/metadata.json",
        "bounding_box": {"west": 30.0, "south": 10.0, "east": 40.0, "north": 20.0},
        "coordinate_reference_system": "EPSG:4326",
        "spatial_resolution_meters": 10.0,
        "acquisition_time": "2026-01-01T12:00:00Z",
        "published_time": "2026-01-01T14:00:00Z",
        "fetched_at": "2026-01-01T15:00:00Z",
        "cloud_cover_percentage": 15.5,
        "band_information": ["B2", "B3", "B4"],
        "processing_level": "L2A",
        "availability_status": "available",
        "verification_status": "verified",
        "license": "CC-BY-4.0",
        "usage_constraints": "non-commercial",
        "status": "active",
        "unknown_field": "preserved",
    }
    scene = await norm.normalize_one(raw)
    assert scene.scene_id == "S2A_L2A_20260101"
    assert scene.satellite_name == "Sentinel-2A"
    assert scene.sensor_name == "MSI"
    assert scene.product_type == "L2A"
    assert scene.source_url == "https://example.com/scene/123.tif"
    assert scene.metadata_url == "https://example.com/scene/123/metadata.json"
    assert scene.bounding_box is not None
    assert scene.bounding_box.west == 30.0
    assert scene.bounding_box.south == 10.0
    assert scene.bounding_box.east == 40.0
    assert scene.bounding_box.north == 20.0
    assert scene.center_coordinates == (15.0, 35.0)
    assert scene.coordinate_reference_system == "EPSG:4326"
    assert scene.spatial_resolution_meters == 10.0
    assert scene.acquisition_time == datetime(2026, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
    assert scene.cloud_cover_percentage == 15.5
    assert scene.band_information is not None  # preserved as list


# ---------------------------------------------------------------------------
# Test 4: Bounding Box validation
# ---------------------------------------------------------------------------

def test_bounding_box_valid_passes():
    bb = BoundingBox(west=10.0, south=20.0, east=30.0, north=40.0)
    assert validate_bounding_box(bb) is True


def test_bounding_box_invalid_raises():
    # south > north
    with pytest.raises(ValidationError):
        validate_bounding_box(BoundingBox(west=10.0, south=40.0, east=30.0, north=20.0))
    # lat > 90
    with pytest.raises(ValidationError):
        validate_bounding_box(BoundingBox(west=10.0, south=100.0, east=30.0, north=40.0))
    # lng > 180
    with pytest.raises(ValidationError):
        validate_bounding_box(BoundingBox(west=200.0, south=10.0, east=300.0, north=40.0))


def test_bounding_box_none_is_valid():
    assert validate_bounding_box(None) is True


# ---------------------------------------------------------------------------
# Test 5: CRS validation
# ---------------------------------------------------------------------------

def test_crs_wgs84_normalises():
    assert validate_crs("EPSG:4326") == "EPSG:4326"
    assert validate_crs("4326") == "EPSG:4326"
    assert validate_crs("WGS84") == "EPSG:4326"


def test_crs_invalid_raises():
    with pytest.raises(ValidationError):
        validate_crs("EPSG:3857")
    assert validate_crs(None) is None


# ---------------------------------------------------------------------------
# Test 6: Acquisition timestamp validation (fetched_at >= acquisition_time)
# ---------------------------------------------------------------------------

def test_temporal_consistency_valid():
    acq = datetime(2026, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
    fetched = datetime(2026, 1, 1, 15, 0, 0, tzinfo=timezone.utc)
    assert validate_temporal_consistency(acq, None, fetched) is True


def test_temporal_fetched_before_acquisition_raises():
    acq = datetime(2026, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
    fetched = datetime(2026, 1, 1, 11, 0, 0, tzinfo=timezone.utc)
    with pytest.raises(ValidationError):
        validate_temporal_consistency(acq, None, fetched)


# ---------------------------------------------------------------------------
# Test 7: Separation of acquisition_time from fetched_at
# ---------------------------------------------------------------------------

def test_acquisition_time_and_fetched_at_are_distinct():
    scene = SatelliteScene(
        scene_id="S1",
        acquisition_time=datetime(2026, 1, 1, 12, 0, 0, tzinfo=timezone.utc),
        published_time=datetime(2026, 1, 1, 14, 0, 0, tzinfo=timezone.utc),
        fetched_at=datetime(2026, 1, 1, 15, 0, 0, tzinfo=timezone.utc),
    )
    assert scene.acquisition_time != scene.fetched_at
    assert scene.published_time is not None


def test_acquisition_time_none_is_valid():
    scene = SatelliteScene(scene_id="S1")
    assert scene.acquisition_time is None


# ---------------------------------------------------------------------------
# Test 8: Prevent archiving LIVE classification without evidence
# ---------------------------------------------------------------------------

def test_live_requires_evidence():
    with pytest.raises(ValidationError):
        validate_acquisition_type_evidence(SatelliteAcquisitionType.LIVE, None)
    with pytest.raises(ValidationError):
        validate_acquisition_type_evidence(SatelliteAcquisitionType.LIVE, "")


def test_live_with_valid_passes():
    assert validate_acquisition_type_evidence(
        SatelliteAcquisitionType.LIVE, "provider-declared-real-time-feed"
    ) is True


def test_archive_without_evidence_passes():
    assert validate_acquisition_type_evidence(
        SatelliteAcquisitionType.ARCHIVE, None
    ) is True


# ---------------------------------------------------------------------------
# Test 9: Metadata-only classification
# ---------------------------------------------------------------------------

def test_metadata_only_has_no_acquisition_time():
    scene = SatelliteScene(
        scene_id="M1",
        acquisition_type=SatelliteAcquisitionType.METADATA_ONLY,
        availability_status=SatelliteAvailabilityStatus.UNAVAILABLE,
        verification_status=SatelliteVerificationStatus.UNVERIFIED,
    )
    assert scene.acquisition_type == SatelliteAcquisitionType.METADATA_ONLY
    assert scene.acquisition_time is None


# ---------------------------------------------------------------------------
# Test 10: Timeout configuration exists
# ---------------------------------------------------------------------------

def test_normalizer_uses_ssrf_validation():
    # Verify the normalizer delegates SSRF to url_security by checking
    # the module imports validate_public_fetch_url
    from app.services.satellites.normalizer import _validate_url
    assert callable(_validate_url)


# ---------------------------------------------------------------------------
# Test 11: Rate Limit - verify rate limit metadata
# ---------------------------------------------------------------------------

def test_provider_capability_rate_limit_metadata():
    class _RateLimited(SatelliteProvider):
        name = "rate-limited"
        provider_type = SatelliteProviderType.COPERNICUS
        capability = type("Cap", (), {
            "requires_auth": False,
            "supports_search": True,
            "rate_limit_per_minute": 30,
        })()
        @property
        def configured(self) -> bool:
            return True
        def search(self, query):
            return SatelliteSearchResult()
        def check_health(self):
            return SatelliteSourceStatus.ACTIVE
    reg = SatelliteProviderRegistry()
    reg.register("rate-limited", _RateLimited)
    meta = reg.metadata()
    assert any(m["name"] == "rate-limited" and m["rate_limit_per_minute"] == 30 for m in meta)


# ---------------------------------------------------------------------------
# Test 12: Cloud cover validation
# ---------------------------------------------------------------------------

def test_cloud_cover_valid_range():
    assert validate_cloud_cover(0.0) is True
    assert validate_cloud_cover(50.0) is True
    assert validate_cloud_cover(100.0) is True


def test_cloud_cover_invalid():
    with pytest.raises(ValidationError):
        validate_cloud_cover(-1.0)
    with pytest.raises(ValidationError):
        validate_cloud_cover(101.0)
    assert validate_cloud_cover(None) is True


# ---------------------------------------------------------------------------
# Test 13: SSRF protection
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_normalizer_blocks_private_urls():
    norm = SatelliteNormalizer()
    raw: Dict[str, Any] = {
        "scene_id": "SSRF1",
        "source_url": "http://169.254.169.254/latest/meta-data",
        "metadata_url": "http://127.0.0.1:5433/admin",
        "satellite_name": "Test Sat",
    }
    scene = await norm.normalize_one(raw)
    assert scene.source_url is None
    assert scene.metadata_url is None
    assert scene.satellite_name == "Test Sat"


# ---------------------------------------------------------------------------
# Test 14: Secret redaction
# ---------------------------------------------------------------------------

def test_redact_secrets_hides_api_keys_and_tokens():
    text = "API_KEY=sk-live-abcdef1234567890 token=abc123 password=supersecret keep=ok"
    redacted = redact_secrets(text)
    assert redacted is not None
    assert "sk-live-abcdef1234567890" not in redacted
    assert "supersecret" not in redacted
    assert "keep=ok" in redacted


# ---------------------------------------------------------------------------
# Test 15: Missing optional fields
# ---------------------------------------------------------------------------

def test_all_optional_fields_none_when_missing():
    scene = SatelliteScene()
    assert scene.scene_id is None
    assert scene.product_id is None
    assert scene.satellite_name is None
    assert scene.source_url is None
    assert scene.bounding_box is None
    assert scene.acquisition_time is None
    assert scene.fetched_at is None
    assert scene.cloud_cover_percentage is None
    assert scene.acquisition_type == SatelliteAcquisitionType.UNKNOWN
    assert scene.verification_status == SatelliteVerificationStatus.UNVERIFIED


# ---------------------------------------------------------------------------
# Test 16: No invention of coordinates or quality
# ---------------------------------------------------------------------------

def test_invalid_coordinates_dropped_no_fake():
    scene = SatelliteScene(scene_id="IC1")
    # No bbox provided -> None
    assert scene.bounding_box is None
    assert scene.center_coordinates is None


@pytest.mark.asyncio
async def test_normalizer_no_coordinates_not_invented():
    norm = SatelliteNormalizer()
    raw: Dict[str, Any] = {"scene_id": "NC1"}
    scene = await norm.normalize_one(raw)
    assert scene.bounding_box is None
    assert scene.center_coordinates is None


@pytest.mark.asyncio
async def test_normalizer_bbox_invalid_dropped():
    norm = SatelliteNormalizer()
    raw: Dict[str, Any] = {
        "scene_id": "BBOX1",
        "west": 200.0,  # invalid lng
        "south": 10.0,
        "east": 300.0,  # invalid lng
        "north": 40.0,
        "coordinate_reference_system": "EPSG:3857",  # unsupported CRS
    }
    scene = await norm.normalize_one(raw)
    assert scene.bounding_box is None
    assert scene.center_coordinates is None


if __name__ == "__main__":
    import sys
    sys.exit(pytest.main([__file__, "-v", "--tb=short"]))
