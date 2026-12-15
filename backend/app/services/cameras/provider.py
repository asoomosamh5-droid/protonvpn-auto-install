"""Part 34 Phase D Batch 2 — Camera Provider Architecture.

CameraProvider — interface/abstract class defining the unified contract
between the system and any camera source provider.

Conventions:
- No provider invents coordinates or fake data.
- All URLs passed to fetch/health_check MUST pass SSRF validation
  via validate_public_fetch_url (Phase 7, Task 5).
- fetch may raise ConnectorNotConfiguredError if required credentials
  are missing from the environment.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, List, Optional

import httpx

from app.core.url_security import validate_public_fetch_url
from app.core.config import settings
from app.connectors import BaseConnector, ConnectorConfig, ConnectorNotConfiguredError

from app.services.cameras.models import (
    CameraRecord,
    CameraContentType,
    CameraCategory,
    CameraSourceStatus,
    CameraCategory as CamCategory,
)


# ---------------------------------------------------------------------------
# CameraProviderType — nominal tag used by the Registry
# ---------------------------------------------------------------------------

class CameraProviderType(str, Enum):
    """Nominal tag for discovering which kind of provider this is."""
    TRAFFIC = "traffic"
    CITY_INFRASTRUCTURE = "city_infrastructure"
    WEATHER = "weather"
    ENVIRONMENTAL = "environmental"
    PUBLIC_TRANSPORT = "public_transport"


# ---------------------------------------------------------------------------
# CameraProviderFeature — what a provider optionally supports
# ---------------------------------------------------------------------------

class CameraProviderFeature(str, Enum):
    FETCH = "fetch"
    STREAM = "stream"         # supports /stream endpoint
    SNAPSHOT = "snapshot"     # supports /snapshot endpoint
    METADATA = "metadata"     # supports basic metadata only
    COORDINATES = "coordinates"  # returns lat/lng
    HEALTH_CHECK = "health_check"


# ---------------------------------------------------------------------------
# CameraProviderCapability — mirrors ProviderCapability from geocoding
# ---------------------------------------------------------------------------

@dataclass
class CameraProviderCapability:
    name: str
    supports_search: bool = False
    supports_reverse: bool = False
    supports_content_types: frozenset = field(default_factory=frozenset)
    rate_limit_per_minute: int = 0  # 0 = unlimited (honour externally)
    requires_auth: bool = False


# ---------------------------------------------------------------------------
# CameraProvider — the core abstract contract
# ---------------------------------------------------------------------------

class CameraProvider(ABC):
    """Unified interface between the system and any camera source provider.

    Every concrete provider must implement:
      - configure() / configured  — reads env settings; returns False if
        required credentials are absent (never fake data).
      - get_cameras()        — return a list[CameraRecord].
      - check_health()       → CameraSourceStatus.
      - supports_content_type(cct) — bool.

    The provider may raise ConnectorNotConfiguredError when required
    API keys/tokens are missing (never invent data or bypass checks).
    """

    name: str = "base"
    provider_type: CameraProviderType = CameraProviderType.CITY_INFRASTRUCTURE
    capability: CameraProviderCapability = field(
        default_factory=lambda: CameraProviderCapability(name="base")
    )

    @property
    @abstractmethod
    def configured(self) -> bool:
        """True iff the provider has all required settings from the environment."""

    @abstractmethod
    async def get_cameras(self) -> List[CameraRecord]:
        """Fetch and return camera records from the provider.

        Must never invent coordinates or fake stream URLs.
        Returns an empty list rather than error when the provider has no
        data (this is normal, not a failure).
        """

    @abstractmethod
    async def check_health(self) -> CameraSourceStatus:
        """Return the current health state of the provider / source.

        The returned CameraSourceStatus MUST be one of:
          ACTIVE    — source confirmed reachable, at least one camera OK
          DEGRADED  — source reachable but some cameras failing
          OFFLINE   — source unreachable / verification failed
          BLOCKED   — access denied (SSRF block, proxy/auth wall)
          UNVERIFIED — no health check performed yet (initial state)
          NOT_CONFIGURED — provider not configured (missing credentials)
        """

    @abstractmethod
    def supports_content_type(self, cct: CameraContentType) -> bool:
        """Return True if this provider can supply cameras of the given
        content type (LIVE_STREAM, SNAPSHOT, METADATA_ONLY)."""

    # ------------------------------------------------------------------
    # Helper: parse provider config from env into a ConnectorConfig
    # ------------------------------------------------------------------

    @staticmethod
    @abstractmethod
    def _env_config() -> ConnectorConfig:
        """Build a ConnectorConfig from environment settings only.

        Subclasses must read only the environment; never embed secrets
        in code. The returned ConnectorConfig may have ``credentials``
        filled from env vars (e.g. API tokens). If any required credential
        is missing, the method should still return a config object — but
        ``configured`` must return False.
        """


# ---------------------------------------------------------------------------
# ProviderNotConfiguredError — raised when credentials are absent
# ---------------------------------------------------------------------------

class ProviderNotConfiguredError(RuntimeError):
    """Raised when a required camera API credential is missing from the
    environment. Handled by the caller as ``configured=False``, never as
    a hard failure that aborts the whole system."""
    pass


# ---------------------------------------------------------------------------
# Concrete minimal stub — used when no provider is configured
# ---------------------------------------------------------------------------

@dataclass
class _CameraProviderNotConfigured(BaseConnector):
    """A no-op provider returned when the environment has no camera API
    credentials. Demonstrates the contract without any real network I/O.

    This class is never registered as the default; it is only used to
    demonstrate the API shape so that downstream code can safely call
    ``configured`` and handle the ``False`` case."""
    name: str = "not_configured"
    provider_type: CameraProviderType = CameraProviderType.CITY_INFRASTRUCTURE
    capability: CameraProviderCapability = field(
        default_factory=lambda: CameraProviderCapability(
            name="not_configured",
            requires_auth=True,  # credentials always missing in this stub
        )
    )

    @property
    def configured(self) -> bool:
        return False

    async def get_cameras(self) -> List[CameraRecord]:
        return []

    async def check_health(self) -> CameraSourceStatus:
        return CameraSourceStatus.NOT_CONFIGURED

    def supports_content_type(self, cct: CameraContentType) -> bool:
        return False

    async def fetch(self) -> List[dict[str, Any]]:
        raise ProviderNotConfiguredError(
            "Camera provider not configured — no credentials available"
        )

    async def normalize(self, raw_data: List[dict[str, Any]]) -> List[dict[str, Any]]:
        return []

    async def health_check(self) -> bool:
        return False
