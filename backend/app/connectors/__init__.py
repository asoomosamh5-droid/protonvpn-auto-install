"""Connector registry: importing this package registers all connectors."""
from .base import BaseConnector, ConnectorConfig, ConnectorNotConfiguredError, ConnectorRegistry
from . import gdelt, json, meta, newsapi, reddit, rss, telegram, telegram_web, tiktok, x, youtube, youtube_rss  # noqa: F401  (registration side-effects)  # noqa: F401  (registration side-effects)

__all__ = [
    "BaseConnector",
    "ConnectorConfig",
    "ConnectorNotConfiguredError",
    "ConnectorRegistry",
]
