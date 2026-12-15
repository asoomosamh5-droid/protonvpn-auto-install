import httpx

from app.core.config import settings
from app.core.logging import get_logger
from app.services.normalize import normalize_social
from .base import BaseConnector, ConnectorNotConfiguredError, ConnectorRegistry

logger = get_logger(__name__)


class YouTubeConnector(BaseConnector):
    """YouTube Data API v3 search. config: query (required), max_results,
    channel_id, language, country (regionCode), published_after ISO8601.
    Requires YOUTUBE_API_KEY."""

    def _key(self) -> str:
        creds = self.config.credentials or {}
        return creds.get("api_key") or settings.youtube_api_key

    async def fetch(self):
        key = self._key()
        if not key:
            raise ConnectorNotConfiguredError("YOUTUBE_API_KEY is not configured")
        cfg = self.config.config or {}
        params = {
            "part": "snippet", "type": "video", "key": key,
            "maxResults": int(cfg.get("max_results", 25)),
            "order": cfg.get("order", "date"),
        }
        if cfg.get("query"):
            params["q"] = cfg["query"]
        if cfg.get("channel_id"):
            params["channelId"] = cfg["channel_id"]
        if cfg.get("published_after"):
            params["publishedAfter"] = cfg["published_after"]
        if cfg.get("country"):
            params["regionCode"] = cfg["country"]
        async with httpx.AsyncClient(timeout=self.config.timeout) as client:
            resp = await client.get("https://www.googleapis.com/youtube/v3/search", params=params)
            resp.raise_for_status()
            items = resp.json().get("items", [])
        raw = []
        for it in items:
            sn = it.get("snippet", {})
            vid = (it.get("id") or {}).get("videoId")
            thumbs = sn.get("thumbnails", {})
            thumb = (thumbs.get("high") or thumbs.get("medium") or thumbs.get("default") or {}).get("url")
            raw.append({
                "platform_id": vid,
                "account_name": sn.get("channelTitle"),
                "account_id": sn.get("channelId"),
                "post_text": "\n".join(filter(None, [sn.get("title"), sn.get("description")])),
                "url": f"https://www.youtube.com/watch?v={vid}" if vid else "",
                "published_at": sn.get("publishedAt"),
                "language": cfg.get("language"),
                "media_urls": [thumb] if thumb else [],
            })
        return raw

    async def normalize(self, raw_data):
        cfg = self.config.config or {}
        out = []
        for item in raw_data:
            n = normalize_social(item, platform="youtube", source_language=cfg.get("language"),
                                 country_code=cfg.get("country"))
            if n:
                out.append(n)
        return out

    async def health_check(self) -> bool:
        if not self._key():
            return False
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                r = await client.get("https://www.googleapis.com/youtube/v3/search",
                                     params={"part": "snippet", "q": "news", "maxResults": 1,
                                             "key": self._key()})
                return r.status_code == 200
        except Exception:
            return False


ConnectorRegistry.register("youtube", YouTubeConnector)
