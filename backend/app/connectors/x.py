import httpx

from app.core.config import settings
from app.core.logging import get_logger
from app.services.normalize import normalize_social
from .base import BaseConnector, ConnectorNotConfiguredError, ConnectorRegistry

logger = get_logger(__name__)


class XConnector(BaseConnector):
    """X (Twitter) API v2 recent search. config: query (required), max_results,
    language, country. Requires X_BEARER_TOKEN."""

    def _token(self) -> str:
        creds = self.config.credentials or {}
        return creds.get("bearer_token") or settings.x_bearer_token

    async def fetch(self):
        token = self._token()
        if not token:
            raise ConnectorNotConfiguredError("X_BEARER_TOKEN is not configured")
        cfg = self.config.config or {}
        query = cfg.get("query")
        if not query:
            raise ValueError("X connector requires config.query")
        params = {
            "query": query,
            "max_results": min(int(cfg.get("max_results", 25)), 100),
            "tweet.fields": "created_at,public_metrics,entities,author_id,lang",
            "expansions": "author_id",
            "user.fields": "username,name",
        }
        headers = {"Authorization": f"Bearer {token}"}
        async with httpx.AsyncClient(timeout=self.config.timeout, headers=headers) as client:
            resp = await client.get("https://api.twitter.com/2/tweets/search/recent", params=params)
            resp.raise_for_status()
            data = resp.json()
        users = {u["id"]: u for u in data.get("includes", {}).get("users", [])}
        raw = []
        for t in data.get("data", []):
            user = users.get(t.get("author_id"), {})
            hashtags = [h.get("tag") for h in t.get("entities", {}).get("hashtags", [])]
            raw.append({
                "platform_id": t.get("id"),
                "account_name": user.get("username") or t.get("author_id"),
                "account_id": t.get("author_id"),
                "post_text": t.get("text"),
                "url": f"https://x.com/{user.get('username', 'i')}/status/{t.get('id')}",
                "published_at": t.get("created_at"),
                "language": t.get("lang"),
                "engagement": t.get("public_metrics", {}),
                "hashtags": hashtags,
            })
        return raw

    async def normalize(self, raw_data):
        cfg = self.config.config or {}
        out = []
        for item in raw_data:
            n = normalize_social(item, platform="x", source_language=cfg.get("language"),
                                 country_code=cfg.get("country"))
            if n:
                out.append(n)
        return out

    async def health_check(self) -> bool:
        token = self._token()
        if not token:
            return False
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                r = await client.get("https://api.twitter.com/2/tweets/search/recent",
                                     params={"query": "news", "max_results": 10},
                                     headers={"Authorization": f"Bearer {token}"})
                return r.status_code == 200
        except Exception:
            return False


ConnectorRegistry.register("x", XConnector)
ConnectorRegistry.register("twitter", XConnector)
