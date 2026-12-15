from app.core.config import settings
from app.core.logging import get_logger
from .base import BaseConnector, ConnectorNotConfiguredError, ConnectorRegistry

logger = get_logger(__name__)

REQUIREMENTS = (
    "TikTok official APIs (e.g. Research API, Display API, Content Posting API) "
    "require TikTok vetting/approval and are not available to general integrators. "
    "Eligibility, region restrictions and permissions are determined by TikTok. "
    "No scraping of TikTok websites is performed."
)


class TikTokConnector(BaseConnector):
    """TikTok official API — approval-gated; reports NOT CONFIGURED without
    an authorized client token, and never scrapes TikTok web properties."""

    def _token(self) -> str:
        creds = self.config.credentials or {}
        return creds.get("access_token") or settings.tiktok_access_token

    async def fetch(self):
        if not self._token():
            raise ConnectorNotConfiguredError(f"TIKTOK_ACCESS_TOKEN is not configured. {REQUIREMENTS}")
        raise ConnectorNotConfiguredError(f"TikTok API access was not granted for this client. {REQUIREMENTS}")

    async def normalize(self, raw_data):
        return []

    async def health_check(self) -> bool:
        return False


ConnectorRegistry.register("tiktok", TikTokConnector)
