"""Part 35 Phase D — Satellite Provider Architecture (Batch 3).

Pluggable, SSRF-safe, no-fake-data satellite provider framework.

Exports the unified contracts used by future batches (Search API,
Map Integration, Event Correlation).
"""

from app.services.satellites.models import (
    SatelliteScene,
    SatelliteSearchQuery,
    SatelliteSearchResult,
    SatelliteAcquisitionType,
    SatelliteAvailabilityStatus,
    SatelliteVerificationStatus,
    SatelliteSourceStatus,
    BoundingBox,
)
from app.services.satellites.provider import (
    SatelliteProvider,
    SatelliteProviderType,
    SatelliteProviderCapability,
    ProviderNotConfiguredError as SatelliteProviderNotConfiguredError,
)
from app.services.satellites.registry import SatelliteProviderRegistry
from app.services.satellites.normalizer import SatelliteNormalizer
from app.services.cameras.normalizer import redact_secrets
from app.services.satellites.validator import (
    validate_scene,
    validate_provider_urls,
    ValidationError,
    redact_secrets as validator_redact_secrets,
)
from app.services.satellites.health import SatelliteHealthChecker, derive_satellite_status

__all__ = [
    # Models
    "SatelliteScene",
    "SatelliteSearchQuery",
    "SatelliteSearchResult",
    "SatelliteAcquisitionType",
    "SatelliteAvailabilityStatus",
    "SatelliteVerificationStatus",
    "SatelliteSourceStatus",
    "BoundingBox",
    # Provider
    "SatelliteProvider",
    "SatelliteProviderType",
    "SatelliteProviderCapability",
    "SatelliteProviderNotConfiguredError",
    "SatelliteProviderRegistry",
    # Normalizer
    "SatelliteNormalizer",
    # Redact
    "redact_secrets",
    # Validator
    "validate_scene",
    "validate_provider_urls",
    "ValidationError",
    "validator_redact_secrets",
    # Health
    "SatelliteHealthChecker",
    "derive_satellite_status",
]
