"""Part 34 Phase D Batch 2 - Camera Provider Architecture tests.

Isolated unit tests only - no DB writes, no external APIs.
Test fixtures are marked TEST DATA and never reach production.
"""
from __future__ import annotations
import pytest
from app.services.cameras.models import CameraContentType, CameraCategory, CameraSourceStatus
from app.services.cameras.registry import CameraProviderRegistry
from app.services.cameras.normalizer import CameraNormalizer, redact_secrets
from app.services.cameras.health import derive_camera_status
from app.services.geocoding.providers import PrecisionTier, ConfidenceTier
from app.services.cameras.provider import CameraProvider, CameraProviderType

def test_registry_register_and_discovery():
    class _TestProvider(CameraProvider):
        name = "test-provider"
        provider_type = CameraProviderType.CITY_INFRASTRUCTURE
        capability = type("Cap", (), {"requires_auth": False, "supports_search": True, "supports_content_types": frozenset({CameraContentType.LIVE_STREAM}), "rate_limit_per_minute": 60})()
        @property
        def configured(self) -> bool:
            return True
        async def get_cameras(self):
            return []
        async def check_health(self):
            return CameraSourceStatus.ACTIVE
        def supports_content_type(self, cct):
            return cct == CameraContentType.LIVE_STREAM
    reg = CameraProviderRegistry()
    reg.register("test-provider", _TestProvider)
    assert "test-provider" in reg.list_available()
    assert reg.get("test-provider") is _TestProvider
    assert reg.get("nonexistent") is None

def test_status_not_configured_when_credentials_missing():
    assert derive_camera_status(configured=False) == CameraSourceStatus.NOT_CONFIGURED

def test_never_shown_as_live_when_not_configured():
    assert derive_camera_status(configured=False) != CameraSourceStatus.ACTIVE

@pytest.mark.asyncio
async def test_normalizer_raw_to_standard_record():
    norm = CameraNormalizer()
    raw = {"camera_id": 42, "camera_name": "Al Fardan Roundabout Traffic", "category": "traffic", "country": "Yemen", "city": "Sanaa", "latitude": 15.3694, "longitude": 44.191, "coordinate_source": "provider_api", "stream_url": "https://example.com/stream/m42.m3u8", "snapshot_url": "https://example.com/snap/m42.jpg", "license": "CC-BY-4.0", "status": "active", "verification": "operator-verified 2026-01-01"}
    rec = await norm.normalize_one(raw, "public-traffic-provider", provider_id=1)
    assert rec.provider_name == "public-traffic-provider"
    assert rec.camera_id == 42
    assert rec.camera_name == "Al Fardan Roundabout Traffic"
    assert rec.category == CameraCategory.TRAFFIC
    assert rec.latitude == pytest.approx(15.3694)
    assert rec.longitude == pytest.approx(44.191)
    assert rec.coordinate_source == "provider_api"
    assert rec.coordinate_precision == PrecisionTier.CITY
    assert rec.coordinate_confidence == ConfidenceTier.MEDIUM
    assert rec.stream_url == "https://example.com/stream/m42.m3u8"
    assert rec.snapshot_url == "https://example.com/snap/m42.jpg"
    assert rec.content_type == CameraContentType.LIVE_STREAM
    assert rec.license == "CC-BY-4.0"
    assert rec.status == CameraSourceStatus.ACTIVE
    assert rec.verification == "operator-verified 2026-01-01"

def test_consecutive_failures_lead_to_offline():
    assert derive_camera_status(configured=True, consecutive_failures=3, last_success_at=None) == CameraSourceStatus.OFFLINE

def test_blocked_policy_yields_blocked():
    assert derive_camera_status(configured=True, blocked=True) == CameraSourceStatus.BLOCKED

def test_unclassified_source_is_unverified_not_active():
    assert derive_camera_status(configured=True, last_success_at=None, consecutive_failures=0, last_error=None) == CameraSourceStatus.UNVERIFIED

def test_redact_secrets_hides_api_keys_and_tokens():
    text = "API_KEY=sk-live-abcdef1234567890 token=abc123 password=supersecret other=keep_this"
    redacted = redact_secrets(text)
    assert redacted is not None
    assert "sk-live-abcdef1234567890" not in redacted
    assert "supersecret" not in redacted
    assert "keep_this" in redacted
    assert "[REDACTED]" in redacted

@pytest.mark.asyncio
async def test_normalizer_blocks_private_urls():
    norm = CameraNormalizer()
    raw = {"camera_id": 99, "camera_name": "Internal cam", "stream_url": "http://169.254.169.254/latest/meta-data", "snapshot_url": "http://127.0.0.1:5433/admin", "source_url": "https://example.com/feed", "category": "traffic"}
    rec = await norm.normalize_one(raw, "evil-provider")
    assert rec.stream_url is None
    assert rec.snapshot_url is None
    assert rec.source_url == "https://example.com/feed"
    assert rec.content_type == CameraContentType.METADATA_ONLY

@pytest.mark.asyncio
async def test_snapshot_never_upgraded_to_live_stream():
    norm = CameraNormalizer()
    raw = {"camera_id": 7, "camera_name": "Weather snapshot cam", "category": "weather", "snapshot_url": "https://example.com/snap/w7.jpg", "country": "Saudi Arabia", "city": "Riyadh"}
    rec = await norm.normalize_one(raw, "weather-provider")
    assert rec.stream_url is None
    assert rec.snapshot_url is not None
    assert rec.content_type == CameraContentType.SNAPSHOT
    assert rec.content_type != CameraContentType.LIVE_STREAM

@pytest.mark.asyncio
async def test_invalid_coordinates_dropped_no_fake():
    norm = CameraNormalizer()
    raw = {"camera_id": 1, "camera_name": "Bad coord cam", "category": "traffic", "latitude": 200.0, "longitude": 44.191, "coordinate_source": "provider_api"}
    rec = await norm.normalize_one(raw, "bad-provider")
    assert rec.latitude is None
    assert rec.longitude is None
    assert rec.coordinate_source is None or rec.coordinate_source == ""
    assert rec.content_type == CameraContentType.METADATA_ONLY

@pytest.mark.asyncio
async def test_no_coordinates_kept_as_none_no_invention():
    norm = CameraNormalizer()
    raw = {"camera_id": 2, "camera_name": "No coord cam", "category": "city_infrastructure"}
    rec = await norm.normalize_one(raw, "no-provider")
    assert rec.latitude is None
    assert rec.longitude is None
    assert rec.coordinate_source is None or rec.coordinate_source == ""
    assert rec.content_type == CameraContentType.METADATA_ONLY

@pytest.mark.asyncio
async def test_unknown_category_normalizes_gracefully():
    norm = CameraNormalizer()
    raw = {"camera_id": 3, "camera_name": "Odd cam", "category": "not-a-real-category"}
    rec = await norm.normalize_one(raw, "weird-provider")
    assert rec.category is None
    assert rec.camera_name == "Odd cam"

if __name__ == "__main__":
    import sys
    sys.exit(pytest.main([__file__, "-v", "--tb=short"]))
