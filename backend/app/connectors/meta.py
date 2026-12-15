from app.core.config import settings
from app.core.logging import get_logger
from .base import BaseConnector, ConnectorNotConfiguredError, ConnectorRegistry

logger = get_logger(__name__)

REQUIREMENTS = (
    "Meta Graph API access requires a registered Meta app, appropriate "
    "permissions (e.g. pages_read_engagement / instagram_basic), app review "
    "and business verification for most data access. No scraping is performed. "
    "Set META_ACCESS_TOKEN only with an approved app token."
)


class MetaConnector(BaseConnector):
    """Meta (Facebook/Instagram) Graph API — permission-gated.

    Without an approved app token this connector reports NOT CONFIGURED.
    Even with a token, collection is restricted to data the configured app
    is permitted to access; no page scraping is ever performed.
    """

    def _token(self) -> str:
        creds = self.config.credentials or {}
        return creds.get("access_token") or settings.meta_access_token

    async def fetch(self):
        if not self._token():
            raise ConnectorNotConfiguredError(f"META_ACCESS_TOKEN is not configured. {REQUIREMENTS}")
        raise ConnectorNotConfiguredError(
            "Meta collection requires approved Graph API permissions for the "
            f"specific page/IG objects configured. {REQUIREMENTS}")

    async def normalize(self, raw_data):
        return []

    async def health_check(self) -> bool:
        return False


ConnectorRegistry.register("meta", MetaConnector)
ConnectorRegistry.register("facebook", MetaConnector)
ConnectorRegistry.register("instagram", MetaConnector)
