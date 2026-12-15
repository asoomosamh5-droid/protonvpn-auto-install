"""Geocoding provider architecture for Phase C event location mapping.

This package provides a pluggable geocoding provider system that supports:
- Gazetteer-only mode (deterministic, DB-backed, always available)
- Optional external providers (Nominatim, OpenAI-compatible, Ollama)
- In-memory caching with configurable TTL
- Rate limiting per provider
- Precision/confidence evaluation for every coordinate
- Provenance tracking (source, method, timestamp)
"""

from app.services.geocoding.providers import (
    PrecisionTier,
    ConfidenceTier,
    GeocodeResult,
    GeocodeRequest,
    ProviderNotConfiguredError,
    ProviderCapability,
    GeocodingProvider,
    GazetteerProvider,
    NominatimProvider,
    RateLimiter,
)
from app.services.geocoding.cache import (
    TTLCache,
    ProviderManager,
    DEFAULT_TTL_SECONDS,
    DEFAULT_MAX_ENTRIES,
)

__all__ = [
    "GeocodingProvider",
    "ProviderCapability",
    "GeocodeRequest",
    "GeocodeResult",
    "PrecisionTier",
    "ConfidenceTier",
    "RateLimiter",
    "TTLCache",
    "ProviderManager",
]