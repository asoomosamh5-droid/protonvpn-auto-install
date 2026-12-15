from abc import ABC, abstractmethod
from typing import Any
from dataclasses import dataclass, field
from datetime import datetime, timezone

import httpx

MAX_FETCH_ATTEMPTS = 3
RETRYABLE_STATUS = {429, 500, 502, 503, 504}


class ConnectorNotConfiguredError(RuntimeError):
    """Raised when a required API credential is missing (never fake data)."""


@dataclass
class ConnectorConfig:
    name: str
    type: str
    enabled: bool = True
    config: dict | None = None
    credentials: dict | None = None
    rate_limit: int = 60
    timeout: int = 30


class BaseConnector(ABC):
    def __init__(self, config: ConnectorConfig):
        self.config = config
        self.last_sync: datetime | None = None
        self.error_count = 0

    @abstractmethod
    async def fetch(self) -> list[dict[str, Any]]:
        """Fetch and return raw data from the source."""
        pass

    @abstractmethod
    async def normalize(self, raw_data: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Normalize raw data to internal schema."""
        pass

    @abstractmethod
    async def health_check(self) -> bool:
        """Check if the connector is healthy."""
        pass

    async def collect(self) -> list[dict[str, Any]]:
        """Fetch with bounded retry on rate-limit/transient errors; never retries
        missing-credential errors."""
        import asyncio

        last_exc: Exception | None = None
        for attempt in range(1, MAX_FETCH_ATTEMPTS + 1):
            try:
                raw = await self.fetch()
                break
            except ConnectorNotConfiguredError:
                raise
            except httpx.HTTPStatusError as exc:
                last_exc = exc
                if exc.response.status_code not in RETRYABLE_STATUS or attempt == MAX_FETCH_ATTEMPTS:
                    raise
                retry_after = exc.response.headers.get("Retry-After")
                try:
                    delay = min(float(retry_after), 20.0) if retry_after else float(2 ** attempt)
                except ValueError:
                    delay = float(2 ** attempt)
                self.error_count += 1
                await asyncio.sleep(delay)
            except httpx.TransportError as exc:
                last_exc = exc
                if attempt == MAX_FETCH_ATTEMPTS:
                    raise
                self.error_count += 1
                await asyncio.sleep(float(2 ** attempt))
        normalized = await self.normalize(raw)
        self.last_sync = datetime.now(timezone.utc)
        return normalized


class ConnectorRegistry:
    _connectors: dict[str, type[BaseConnector]] = {}

    @classmethod
    def register(cls, name: str, connector_class: type[BaseConnector]) -> None:
        cls._connectors[name] = connector_class

    @classmethod
    def get(cls, name: str) -> type[BaseConnector] | None:
        return cls._connectors.get(name)

    @classmethod
    def list_available(cls) -> list[str]:
        return list(cls._connectors.keys())


# Connector implementations register themselves on import (see __init__.py).

