"""Part 35 Phase D Batch 3 — Satellite Provider Architecture.

SatelliteProvider — interface/abstract class defining the unified
contract between the system and any satellite source provider.

Conventions:
- No provider invents coordinates, acquisition times, or quality
  values: every field may be None until the provider reports it.
- All URLs passed to fetch/search must pass SSRF validation via
  validate_public_fetch_url (Phase 7, Task 5).
- fetch may raise ProviderNotConfiguredError if required credentials
  are missing from the environment.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, List, Optional

import httpx

from app.connectors import BaseConnector, ConnectorConfig, ConnectorNotConfiguredError

from app.services.satellites.models import (
    SatelliteScene,
    SatelliteSearchQuery,
    SatelliteSearchResult,
    SatelliteSourceStatus,
)


# ---------------------------------------------------------------------------
# SatelliteProviderType — nominal tag used by the Registry
# ---------------------------------------------------------------------------

class SatelliteProviderType(str, Enum):
    """Nominal tag for discovering which kind of provider this is."""
    COPERNICUS = "copernicus"
    SENTINEL_HUB = "sentinel_hub"
    NASA_EARTHDATA = "nasa_earthdata"
    USGS = "usgs"
    NOMINATIM = "nominatim"  # optional geocoding reuse (not imagery)


# ---------------------------------------------------------------------------
# SatelliteProviderCapability — what a provider optionally supports
# ---------------------------------------------------------------------------

@dataclass
class SatelliteProviderCapability:
    name: str
    supports_search: bool = False
    supports_bbox_filter: bool = False
    supports_datetime_filter: bool = False
    supports_collection_filter: bool = False
    supports_satellite_sensor_filter: bool = False
    supports_cloud_cover_filter: bool = False
    supports_resolution_filter: bool = False
    supports_product_type_filter: bool = False
    supports_sorting: bool = False
    rate_limit_per_minute: int = 0  # 0 = unlimited (honour externally)
    requires_auth: bool = False


# ---------------------------------------------------------------------------
# SatelliteProvider — the core abstract contract
# ---------------------------------------------------------------------------

class SatelliteProvider(ABC):
    """Unified interface between the system and any satellite source provider.

    Every concrete provider must implement:
      - configured  — reads env settings; False if required credentials
        are absent (never fake data).
      - search(query) -> SatelliteSearchResult
      - check_health() -> SatelliteSourceStatus

    The provider may raise ProviderNotConfiguredError when required
    API keys/tokens are missing (never invent data or bypass checks).
    """

    name: str = "base"
    provider_type: SatelliteProviderType = SatelliteProviderType.COPERNICUS
    capability: SatelliteProviderCapability = field(
        default_factory=lambda: SatelliteProviderCapability(name="base")
    )

    @property
    @abstractmethod
    def configured(self) -> bool:
        """True iff the provider has all required settings from the environment."""

    @abstractmethod
    def search(self, query: SatelliteSearchQuery) -> SatelliteSearchResult:
        """Search scenes matching the query against this provider.

        The provider filters using only the query fields it declares
        support for (per its capability metadata). Unsupported filters
        are recorded in result.dropped_filters.
        """

    @abstractmethod
    def check_health(self) -> SatelliteSourceStatus:
        """Return the current health state of the provider / source."""

    # ------------------------------------------------------------------
    # Helper: parse provider config from env into a ConnectorConfig
    # ------------------------------------------------------------------

    @staticmethod
    @abstractmethod
    def _env_config() -> ConnectorConfig:
        """Build a ConnectorConfig from environment settings only."""


# ---------------------------------------------------------------------------
# ProviderNotConfiguredError — raised when credentials are absent
# ---------------------------------------------------------------------------

class ProviderNotConfiguredError(RuntimeError):
    """Raised when a required satellite API credential is missing from
    the environment. Handled by the caller as ``configured=False``,
    never as a hard failure that aborts the whole system."""
    pass


# ---------------------------------------------------------------------------
# Concrete minimal stub — used when no provider is configured
# ---------------------------------------------------------------------------

@dataclass
class _SatelliteProviderNotConfigured(BaseConnector):
    """A no-op provider returned when the environment has no satellite
    API credentials. Demonstrates the contract without any real network
    I/O."""

    name: str = "not_configured"
    provider_type: SatelliteProviderType = SatelliteProviderType.COPERNICUS
    capability: SatelliteProviderCapability = field(
        default_factory=lambda: SatelliteProviderCapability(
            name="not_configured",
            requires_auth=True,  # credentials always missing in this stub
        )
    )

    @property
    def configured(self) -> bool:
        return False

    def search(self, query: SatelliteSearchQuery) -> SatelliteSearchResult:
        return SatelliteSearchResult()

    def check_health(self) -> SatelliteSourceStatus:
        return SatelliteSourceStatus.NOT_CONFIGURED

    async def fetch(self) -> List[dict[str, Any]]:
        raise ProviderNotConfiguredError(
            "Satellite provider not configured — no credentials available"
        )

    async def normalize(self, raw_data: List[dict[str, Any]]) -> List[dict[str, Any]]:
        return []

    async def health_check(self) -> bool:
        return False
