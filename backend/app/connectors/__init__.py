"""Connector registry: importing this package registers all connectors."""
from .base import BaseConnector, ConnectorConfig, ConnectorNotConfiguredError, ConnectorRegistry
from . import gdelt, newsapi, rss, reddit, telegram, tiktok, x, youtube, meta, json  # noqa: F401  (registration side-effects)

__all__ = [
    "BaseConnector",
    "ConnectorConfig",
    "ConnectorNotConfiguredError",
    "ConnectorRegistry",
]
