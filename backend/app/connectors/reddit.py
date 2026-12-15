import httpx

from app.core.config import settings
from app.core.logging import get_logger
from app.services.normalize import normalize_social
from .base import BaseConnector, ConnectorNotConfiguredError, ConnectorRegistry

logger = get_logger(__name__)


class RedditConnector(BaseConnector):
    """Reddit JSON API (app-only OAuth2 client_credentials).
    config: subreddit (required), limit, language, country.
    Requires REDDIT_CLIENT_ID / REDDIT_CLIENT_SECRET."""

    def _creds(self) -> tuple[str, str]:
        creds = self.config.credentials or {}
        return (creds.get("client_id") or settings.reddit_client_id,
                creds.get("client_secret") or settings.reddit_client_secret)

    async def _access_token(self, client: httpx.AsyncClient) -> str:
        cid, secret = self._creds()
        if not cid or not secret:
            raise ConnectorNotConfiguredError("REDDIT_CLIENT_ID/REDDIT_CLIENT_SECRET not configured")
        resp = await client.post(
            "https://www.reddit.com/api/v1/access_token",
            data={"grant_type": "client_credentials"},
            auth=(cid, secret),
            headers={"User-Agent": settings.reddit_user_agent},
        )
        resp.raise_for_status()
        return resp.json()["access_token"]

    async def fetch(self):
        cfg = self.config.config or {}
        subreddit = cfg.get("subreddit")
        query = cfg.get("query")
        if not subreddit and not query:
            raise ValueError("Reddit connector requires config.subreddit or config.query")
        async with httpx.AsyncClient(timeout=self.config.timeout) as client:
            token = await self._access_token(client)
            if subreddit:
                url = f"https://oauth.reddit.com/r/{subreddit}/new"
                params = {"limit": int(cfg.get("limit", 25)), "raw_json": 1}
            else:
                url = "https://oauth.reddit.com/search"
                params = {"q": query, "sort": cfg.get("sort", "new"),
                          "limit": int(cfg.get("limit", 25)), "raw_json": 1}
                if cfg.get("subreddit_restrict"):
                    params["restrict_sr"] = "true"
            resp = await client.get(
                url,
                params=params,
                headers={"Authorization": f"Bearer {token}", "User-Agent": settings.reddit_user_agent},
            )
            resp.raise_for_status()
            children = resp.json().get("data", {}).get("children", [])
        raw = []
        for c in children:
            d = c.get("data", {})
            media = []
            if d.get("thumbnail") and str(d["thumbnail"]).startswith("http"):
                media.append(d["thumbnail"])
            raw.append({
                "platform_id": d.get("id"),
                "account_name": d.get("author"),
                "account_id": d.get("author_fullname"),
                "post_text": "\n".join(filter(None, [d.get("title"), d.get("selftext")])),
                "url": f"https://www.reddit.com{d.get('permalink', '')}",
                "published_at": d.get("created_utc"),
                "engagement": {"score": d.get("score"), "num_comments": d.get("num_comments"),
                               "upvote_ratio": d.get("upvote_ratio")},
                "media_urls": media,
            })
        return raw

    async def normalize(self, raw_data):
        cfg = self.config.config or {}
        out = []
        for item in raw_data:
            # created_utc is epoch seconds -> convert in parse via datetime handled by normalize? convert here
            from datetime import datetime, timezone
            if isinstance(item.get("published_at"), (int, float)):
                item = {**item, "published_at": datetime.fromtimestamp(item["published_at"], tz=timezone.utc)}
            n = normalize_social(item, platform="reddit", source_language=cfg.get("language"),
                                 country_code=cfg.get("country"))
            if n:
                out.append(n)
        return out

    async def health_check(self) -> bool:
        cid, secret = self._creds()
        if not cid or not secret:
            return False
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                token = await self._access_token(client)
                r = await client.get("https://oauth.reddit.com/r/news/new", params={"limit": 1},
                                     headers={"Authorization": f"Bearer {token}",
                                              "User-Agent": settings.reddit_user_agent})
                return r.status_code == 200
        except Exception:
            return False


ConnectorRegistry.register("reddit", RedditConnector)
