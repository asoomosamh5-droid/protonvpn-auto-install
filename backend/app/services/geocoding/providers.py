"""Core geocoding providers: interface, gazetteer, Nominatim (optional).

Design:
- Every provider returns GeocodeResult or raises ProviderNotConfiguredError.
- Gazetteer's coordinates come ONLY from the built-in reference gazetteer
  (``CITY_GAZETTEER``, ``COUNTRY_CENTROIDS``) keyed by matched text. It
  never invents a coordinate.
- External providers return provider-reported coordinates and are
  subject to rate limiting + caching. They NEVER silently override the
  gazetteer; fallback is explicit and recorded.
"""

from __future__ import annotations

import asyncio
import hashlib
import re
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional

import httpx

from app.ai.extraction import normalize_entity_name
from app.core.config import settings
from app.core.logging import get_logger
from app.services.geo_seed import CITY_GAZETTEER, COUNTRY_CENTROIDS

logger = get_logger(__name__)


class PrecisionTier(str, Enum):
    """How precise the coordinate is (geographic granularity)."""
    EXACT = "exact"            # building/address-level, provider-verified
    CITY = "city"              # city centre / populated place
    DISTRICT = "district"      # neighbourhood / district
    REGION = "region"          # province / governorate / state
    COUNTRY = "country"        # country centroid (approximate)
    UNKNOWN = "unknown"        # no coordinate at all


class ConfidenceTier(str, Enum):
    """How confident we are that this coordinate is the event location."""
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    UNVERIFIED = "unverified"
    UNKNOWN = "unknown"


@dataclass
class GeocodeResult:
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    precision: PrecisionTier = PrecisionTier.UNKNOWN
    confidence: ConfidenceTier = ConfidenceTier.UNKNOWN
    confidence_score: float = 0.0  # 0.0..1.0
    provider: str = "none"
    address: Optional[str] = None
    city: Optional[str] = None
    country_code: Optional[str] = None
    matched_text: Optional[str] = None
    evidence: Optional[str] = None
    method: str = "none"  # gazetteer_match|provider_search|country_centroid
    cached: bool = False
    error: Optional[str] = None


@dataclass
class GeocodeRequest:
    query: str
    country_hint: Optional[str] = None
    language: Optional[str] = "en"


class ProviderNotConfiguredError(RuntimeError):
    pass


@dataclass
class ProviderCapability:
    name: str
    supports_search: bool = False
    supports_reverse: bool = False
    rate_limit_per_minute: int = 0  # 0 = unlimited
    requires_auth: bool = False


class GeocodingProvider(ABC):
    name: str = "base"
    capability: ProviderCapability = field(default_factory=lambda: ProviderCapability(name="base"))

    @property
    @abstractmethod
    def configured(self) -> bool: ...

    @abstractmethod
    async def geocode(self, request: GeocodeRequest) -> Optional[GeocodeResult]: ...

    async def reverse_geocode(self, lat: float, lng: float) -> Optional[GeocodeResult]:
        return None

    def cache_key(self, request: GeocodeRequest) -> str:
        raw = f"{request.query}|{request.country_hint or ''}|{request.language or 'en'}"
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]


# ---------------------------------------------------------------------------
# Rate limiting (simple in-memory token bucket / sliding window)
# ---------------------------------------------------------------------------

class RateLimiter:
    """Sliding-window limiter keyed by provider name.

    Default behaviour when limit is 0: unlimited (returns True always).
    """

    def __init__(self, limits: Optional[dict[str, int]] = None):
        self.limits: dict[str, int] = limits or {}
        self._windows: dict[str, list[float]] = {}
        self._lock = asyncio.Lock()

    def set_limit(self, provider: str, per_minute: int) -> None:
        self.limits[provider] = per_minute

    async def acquire(self, provider: str) -> bool:
        limit = self.limits.get(provider, 0)
        if limit <= 0:
            return True
        async with self._lock:
            now = time.monotonic()
            window = [t for t in self._windows.get(provider, []) if now - t < 60.0]
            if len(window) >= limit:
                self._windows[provider] = window
                return False
            window.append(now)
            self._windows[provider] = window
            return True

    def usage(self, provider: str) -> dict:
        now = time.monotonic()
        window = [t for t in self._windows.get(provider, []) if now - t < 60.0]
        return {"provider": provider, "used_last_minute": len(window),
                "limit_per_minute": self.limits.get(provider, 0)}


# ---------------------------------------------------------------------------
# Gazetteer provider (deterministic, always available)
# ---------------------------------------------------------------------------

class GazetteerProvider(GeocodingProvider):
    """Local gazetteer lookup against the built-in reference data.

    Matches normalized city/country names in the query text exactly as the
    existing ``geo.py`` does, but returns a provider-shaped result so the
    rest of the system never needs to know the coordinate came from a
    static table.
    """

    name = "gazetteer"

    def __init__(self) -> None:
        self.capability = ProviderCapability(
            name=self.name, supports_search=True, supports_reverse=False,
            rate_limit_per_minute=0, requires_auth=False,
        )

    @property
    def configured(self) -> bool:
        return True

    async def geocode(self, request: GeocodeRequest) -> Optional[GeocodeResult]:
        query = normalize_entity_name(request.query or "")
        if not query:
            return None

        # City match (longest name wins, same rule as geo.py)
        best_city = None
        for name_ar, name_en, code, lat, lng in CITY_GAZETTEER:
            for name in (name_ar, name_en):
                if normalize_entity_name(name) in query:
                    if best_city is None or len(name) > len(best_city[3]):
                        best_city = (name_ar, name_en, code, name, lat, lng)
        if best_city:
            name_ar, name_en, code, matched, lat, lng = best_city
            return GeocodeResult(
                latitude=lat, longitude=lng,
                precision=PrecisionTier.CITY,
                confidence=ConfidenceTier.HIGH,
                confidence_score=0.85,
                provider=self.name,
                city=name_ar,
                country_code=code,
                matched_text=matched,
                method="gazetteer_match",
            )

        # Country centroid fallback (approximate, honestly flagged)
        for code, (lat, lng) in COUNTRY_CENTROIDS.items():
            # Simple code or canonical name check via caller-provided hint
            if request.country_hint and request.country_hint.upper() == code:
                return GeocodeResult(
                    latitude=lat, longitude=lng,
                    precision=PrecisionTier.COUNTRY,
                    confidence=ConfidenceTier.LOW,
                    confidence_score=0.30,
                    provider=self.name,
                    country_code=code,
                    matched_text=code,
                    method="country_centroid",
                )
        return None


# ---------------------------------------------------------------------------
# Nominatim provider (optional external; NOT configured by default)
# ---------------------------------------------------------------------------

class NominatimProvider(GeocodingProvider):
    """OpenStreetMap Nominatim search client.

    Configuration (settings):
      - GEOCODING_PROVIDER=nominatim
      - NOMINATIM_BASE_URL (default https://nominatim.openstreetmap.org)
      - NOMINATIM_USER_AGENT

    Honors Nominatim usage policy: max 1 req/s, valid HTTP User-Agent,
    results cached. Falls back to gazetteer on any failure.
    """

    name = "nominatim"

    def __init__(self) -> None:
        self.capability = ProviderCapability(
            name=self.name, supports_search=True, supports_reverse=True,
            rate_limit_per_minute=30, requires_auth=False,  # policy: 1 req/s
        )
        self.base_url = (getattr(settings, "nominatim_base_url", "")
                         or "https://nominatim.openstreetmap.org").rstrip("/")
        self.user_agent = getattr(settings, "nominatim_user_agent", "") or "ABBAD-INTEL/0.1"

    @property
    def configured(self) -> bool:
        # Explicit opt-in only; never enabled implicitly.
        return bool(getattr(settings, "enable_nominatim", False))

    async def geocode(self, request: GeocodeRequest) -> Optional[GeocodeResult]:
        if not self.configured:
            raise ProviderNotConfiguredError(
                "Nominatim provider is NOT CONFIGURED (ENABLE_NOMINATIM is false)")
        params = {
            "q": request.query,
            "format": "jsonv2",
            "limit": 1,
            "addressdetails": 1,
        }
        if request.country_hint:
            params["countrycodes"] = request.country_hint.lower()
        try:
            async with httpx.AsyncClient(
                timeout=httpx.Timeout(10.0),
                headers={"User-Agent": self.user_agent},
            ) as client:
                resp = await client.get(f"{self.base_url}/search", params=params)
            if resp.status_code == 429:
                logger.warning("Nominatim rate-limited (429) for query=%r", request.query)
                return None
            resp.raise_for_status()
            data = resp.json()
        except (httpx.HTTPError, ValueError) as exc:
            logger.warning("Nominatim geocode failed query=%r: %s", request.query, exc)
            return None
        if not data:
            return None
        hit = data[0]
        try:
            lat, lng = float(hit["lat"]), float(hit["lon"])
        except (KeyError, TypeError, ValueError):
            return None
        addr = hit.get("address") or {}
        place_class = (hit.get("class") or "").lower()
        ptype = (hit.get("type") or "").lower()
        if place_class == "boundary" and ptype == "administrative":
            tier = addr.get("country_code")
            precision = PrecisionTier.COUNTRY if tier else PrecisionTier.REGION
        elif ptype in ("city", "town", "village", "hamlet", "suburb", "neighbourhood"):
            precision = PrecisionTier.CITY
        else:
            precision = PrecisionTier.CITY
        cc = (addr.get("country_code") or "").upper() or None
        return GeocodeResult(
            latitude=lat, longitude=lng,
            precision=precision,
            confidence=ConfidenceTier.MEDIUM,
            confidence_score=0.65,
            provider=self.name,
            address=hit.get("display_name"),
            city=addr.get("city") or addr.get("town") or addr.get("village"),
            country_code=cc,
            matched_text=request.query,
            method="provider_search",
        )

    async def reverse_geocode(self, lat: float, lng: float) -> Optional[GeocodeResult]:
        if not self.configured:
            return None
        try:
            async with httpx.AsyncClient(
                timeout=httpx.Timeout(10.0),
                headers={"User-Agent": self.user_agent},
            ) as client:
                resp = await client.get(f"{self.base_url}/reverse",
                                        params={"lat": lat, "lon": lng, "format": "jsonv2"})
            resp.raise_for_status()
            hit = resp.json()
        except (httpx.HTTPError, ValueError):
            return None
        addr = hit.get("address") or {}
        return GeocodeResult(
            latitude=lat, longitude=lng,
            precision=PrecisionTier.CITY,
            confidence=ConfidenceTier.MEDIUM,
            confidence_score=0.60,
            provider=self.name,
            address=hit.get("display_name"),
            city=addr.get("city") or addr.get("town") or addr.get("village"),
            country_code=(addr.get("country_code") or "").upper() or None,
            method="provider_reverse",
        )


# Re-export for create_provider_map
__all__ = [
    "PrecisionTier", "ConfidenceTier", "GeocodeResult", "GeocodeRequest",
    "ProviderNotConfiguredError", "ProviderCapability", "GeocodingProvider",
    "RateLimiter", "GazetteerProvider", "NominatimProvider",
]
