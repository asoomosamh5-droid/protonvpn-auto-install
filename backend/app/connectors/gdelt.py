import asyncio

import httpx

from app.core.config import settings
from app.core.logging import get_logger
from app.services.normalize import normalize_article
from .base import BaseConnector, ConnectorRegistry

logger = get_logger(__name__)


class GDELTConnector(BaseConnector):
    """GDELT DOC 2.0 API (free, no key). config: query, timespan, maxrecords, language."""

    async def fetch(self):
        cfg = self.config.config or {}
        params = {
            "query": cfg.get("query") or self.config.name or "world",
            "mode": "ArtList",
            "format": "json",
            "maxrecords": int(cfg.get("maxrecords", 25)),
            "timespan": cfg.get("timespan", "1d"),
            "sort": "DateDesc",
        }
        if cfg.get("language"):
            params["query"] += f' language:{cfg["language"]}'
        url = cfg.get("base_url") or settings.gdelt_base_url
        async with httpx.AsyncClient(timeout=self.config.timeout,
                                     headers={"User-Agent": "NewsIntelPro/0.1.0 GDELT client"}) as client:
            max_attempts = int(cfg.get("max_attempts", 5))
            base_delay = float(cfg.get("base_delay_seconds", 2.0))
            for attempt in range(max_attempts):
                resp = await client.get(url, params=params)
                if resp.status_code == 429:
                    wait = None
                    retry_after = resp.headers.get("Retry-After") or resp.headers.get("retry-after")
                    if retry_after:
                        try:
                            wait = max(0.0, float(retry_after))
                        except ValueError:
                            pass
                    if wait is None:
                        wait = base_delay * (2 ** attempt)
                    last = attempt == max_attempts - 1
                    logger.warning("GDELT 429 (attempt %s/%s): %s in %ss",
                                   attempt + 1, max_attempts,
                                   "giving up" if last else "retrying", wait)
                    if last:
                        resp.raise_for_status()
                    await asyncio.sleep(wait)
                    continue
                resp.raise_for_status()
                return resp.json().get("articles", [])

    async def normalize(self, raw_data):
        cfg = self.config.config or {}
        out = []
        for item in raw_data:
            n = normalize_article(
                {
                    "title": item.get("title"),
                    "url": item.get("url"),
                    "summary": item.get("title"),
                    "published_at": item.get("seendate"),
                    "language": item.get("language") or cfg.get("language"),
                    "author": item.get("domain"),
                },
                source_language=cfg.get("language"),
                country_code=cfg.get("country"),
            )
            if n:
                n["raw"] = item
                out.append(n)
        return out

    async def health_check(self) -> bool:
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                r = await client.get(settings.gdelt_base_url, params={
                    "query": "test", "mode": "ArtList", "format": "json", "maxrecords": 1})
                return r.status_code == 200
        except Exception:
            return False


ConnectorRegistry.register("gdelt", GDELTConnector)
