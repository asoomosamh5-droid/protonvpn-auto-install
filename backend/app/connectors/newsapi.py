import httpx

from app.core.config import settings
from app.core.logging import get_logger
from app.services.normalize import normalize_article
from .base import BaseConnector, ConnectorNotConfiguredError, ConnectorRegistry

logger = get_logger(__name__)


class NewsAPIConnector(BaseConnector):
    """NewsAPI.org. config: endpoint(top-headlines|everything), query/q, sources,
    country, category, language, page_size. Requires NEWSAPI_KEY."""

    def _key(self) -> str:
        creds = self.config.credentials or {}
        return creds.get("api_key") or settings.newsapi_key

    async def fetch(self):
        key = self._key()
        if not key:
            raise ConnectorNotConfiguredError("NEWSAPI_KEY is not configured")
        cfg = self.config.config or {}
        endpoint = cfg.get("endpoint", "top-headlines" if not cfg.get("query") else "everything")
        params: dict = {"apiKey": key, "pageSize": int(cfg.get("page_size", 25))}
        if endpoint == "top-headlines":
            for k in ("country", "category", "sources"):
                if cfg.get(k):
                    params[k] = cfg[k]
            if cfg.get("query"):
                params["q"] = cfg["query"]
        else:
            if cfg.get("query"):
                params["q"] = cfg["query"]
            if cfg.get("sources"):
                params["sources"] = cfg["sources"]
            if cfg.get("language"):
                params["language"] = cfg["language"]
            if cfg.get("from"):
                params["from"] = cfg["from"]
            params["sortBy"] = cfg.get("sort_by", "publishedAt")
        async with httpx.AsyncClient(timeout=self.config.timeout) as client:
            resp = await client.get(f"https://newsapi.org/v2/{endpoint}", params=params)
            resp.raise_for_status()
            return resp.json().get("articles", [])

    async def normalize(self, raw_data):
        cfg = self.config.config or {}
        out = []
        for item in raw_data:
            n = normalize_article({
                "title": item.get("title"),
                "url": item.get("url"),
                "summary": item.get("description"),
                "content": item.get("content"),
                "author": item.get("author"),
                "published_at": item.get("publishedAt"),
                "language": cfg.get("language"),
            }, source_language=cfg.get("language"), country_code=cfg.get("country"))
            if n:
                out.append(n)
        return out

    async def health_check(self) -> bool:
        if not self._key():
            return False
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                r = await client.get("https://newsapi.org/v2/top-headlines",
                                     params={"apiKey": self._key(), "pageSize": 1})
                return r.status_code == 200
        except Exception:
            return False


ConnectorRegistry.register("newsapi", NewsAPIConnector)
