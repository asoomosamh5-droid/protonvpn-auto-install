"""In-memory TTL cache + provider manager for the geocoding subsystem.

The cache is deliberately in-memory for Phase C: it avoids any DB schema
change while still deduplicating repeated provider calls (rate-limit and
cost protection). A persistent ``geocode_cache`` table is specified in the
Phase C migration proposal for production use.
"""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field
from typing import Optional

from app.core.logging import get_logger
from app.services.geocoding.providers import (
    GazetteerProvider,
    GeocodingProvider,
    GeocodeRequest,
    GeocodeResult,
    NominatimProvider,
    PrecisionTier,
    ConfidenceTier,
    RateLimiter,
    ProviderNotConfiguredError,
)

logger = get_logger(__name__)

DEFAULT_TTL_SECONDS = 24 * 60 * 60  # 24h
DEFAULT_MAX_ENTRIES = 10_000


@dataclass
class _CacheEntry:
    result: GeocodeResult
    expires_at: float


@dataclass
class TTLCache:
    """Simple bounded TTL cache keyed by provider cache key."""

    ttl_seconds: int = DEFAULT_TTL_SECONDS
    max_entries: int = DEFAULT_MAX_ENTRIES
    _entries: dict[str, _CacheEntry] = field(default_factory=dict)
    _lock: asyncio.Lock = field(default_factory=asyncio.Lock)

    async def get(self, key: str) -> Optional[GeocodeResult]:
        async with self._lock:
            entry = self._entries.get(key)
            if entry is None:
                return None
            if entry.expires_at < time.monotonic():
                del self._entries[key]
                return None
            # Return a copy flagged cached=True so callers can audit.
            import copy
            result = copy.deepcopy(entry.result)
            result.cached = True
            return result

    async def set(self, key: str, result: GeocodeResult) -> None:
        async with self._lock:
            if len(self._entries) >= self.max_entries:
                # Evict the soonest-to-expire entry (bounded memory).
                victim = min(self._entries, key=lambda k: self._entries[k].expires_at)
                del self._entries[victim]
            self._entries[key] = _CacheEntry(
                result=result, expires_at=time.monotonic() + self.ttl_seconds)

    async def stats(self) -> dict:
        async with self._lock:
            now = time.monotonic()
            live = sum(1 for e in self._entries.values() if e.expires_at >= now)
            return {"entries_live": live, "entries_total": len(self._entries),
                    "ttl_seconds": self.ttl_seconds, "max_entries": self.max_entries}


@dataclass
class ProviderManager:
    """Coordinates provider selection, caching, and rate limiting.

    Strategy (in order):
      1. Gazetteer exact city match → HIGH confidence, city precision.
         (Deterministic, zero network, zero cost.)
      2. Configured external provider (Nominatim when enabled) → provider
         confidence, subject to rate limit + cache.
      3. Country centroid → LOW confidence, country precision, approx=True.
         Only when a country is actually matched in the text.
      4. No result → UNKNOWN precision, no coordinates (never invented).
    """

    gazetteer: GazetteerProvider = field(default_factory=GazetteerProvider)
    nominatim: NominatimProvider = field(default_factory=NominatimProvider)
    cache: TTLCache = field(default_factory=TTLCache)
    limiter: RateLimiter = field(default_factory=RateLimiter)

    def __post_init__(self) -> None:
        self.limiter.set_limit("nominatim", 30)
        self.cache = self.cache or TTLCache()

    def _external_provider(self) -> Optional[GeocodingProvider]:
        if self.nominatim.configured:
            return self.nominatim
        return None

    async def geocode(self, request: GeocodeRequest) -> GeocodeResult:
        # 1) Cache check (gazetteer + external share the same key space
        #    because the key is deterministic on the query).
        cache_key = self.gazetteer.cache_key(request)
        cached = await self.cache.get(cache_key)
        if cached is not None:
            return cached

        # 2) Gazetteer city match (HIGH, deterministic)
        gaz = await self.gazetteer.geocode(request)
        if gaz and gaz.precision == PrecisionTier.CITY:
            await self.cache.set(cache_key, gaz)
            return gaz

        # 3) External provider (rate-limited, cached)
        external = self._external_provider()
        if external is not None:
            if await self.limiter.acquire(external.name):
                try:
                    ext = await external.geocode(request)
                except ProviderNotConfiguredError:
                    ext = None
                except Exception as exc:  # never crash caller
                    logger.warning("external geocode failed (%s): %s", external.name, exc)
                    ext = None
                if ext and ext.latitude is not None:
                    await self.cache.set(cache_key, ext)
                    return ext
            else:
                logger.debug("rate limited, skipping external provider %s", external.name)

        # 4) Gazetteer country centroid (LOW, approximate)
        if gaz is not None:
            await self.cache.set(cache_key, gaz)
            return gaz

        # 5) Nothing reliable matched — return UNKNOWN, no coordinates.
        return GeocodeResult(
            precision=PrecisionTier.UNKNOWN,
            confidence=ConfidenceTier.UNKNOWN,
            confidence_score=0.0,
            provider="none",
            matched_text=request.query,
            method="no_match",
            error="No gazetteer city/country match and no configured external provider result",
        )

    async def health(self) -> dict:
        return {
            "gazetteer": {"configured": self.gazetteer.configured,
                          "capability": self.gazetteer.capability.name},
            "nominatim": {"configured": self.nominatim.configured,
                          "base_url": self.nominatim.base_url},
            "external_provider_active": self._external_provider().name if self._external_provider() else None,
            "cache": await self.cache.stats(),
            "rate_limiter": {
                "nominatim": self.limiter.usage("nominatim"),
            },
        }


__all__ = ["TTLCache", "ProviderManager", "DEFAULT_TTL_SECONDS", "DEFAULT_MAX_ENTRIES"]
