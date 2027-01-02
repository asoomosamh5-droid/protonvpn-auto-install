import feedparser

from app.core.logging import get_logger
from app.core.url_security import fetch_bytes_safely
from app.services.normalize import normalize_article
from .base import BaseConnector, ConnectorRegistry

logger = get_logger(__name__)


class RSSConnector(BaseConnector):
    """Generic RSS/Atom feed. config: url (required), language, country, limit."""

    def _feed_url(self) -> str:
        cfg = self.config.config or {}
        return cfg.get("url") or self.config.credentials.get("url", "") if self.config.credentials else cfg.get("url", "")

    async def fetch(self):
        cfg = self.config.config or {}
        url = cfg.get("url") or ""
        if not url:
            raise ValueError("RSS connector requires config.url")
        # SSRF-guarded fetch: scheme/IP validation per hop, bounded
        # redirects and response size (Phase 7). ValueError propagates
        # and marks the collection job failed without internal details.
        _bot_ua = {"User-Agent": "Mozilla/5.0 (compatible; NewsIntelPro/0.1; RSS reader)"}
        _browser_ua = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
            "Accept": "application/rss+xml, application/atom+xml, application/xml;q=0.9, text/xml;q=0.8, */*;q=0.5",
            "Accept-Language": "ar,en-US;q=0.9,en;q=0.8",
        }
        try:
            content = await fetch_bytes_safely(
                url, timeout=self.config.timeout, headers=_bot_ua)
        except Exception:
            # Batch 89: many publishers 403 the bot UA but serve a real
            # browser UA — one retry before the job is marked failed.
            content = await fetch_bytes_safely(
                url, timeout=self.config.timeout, headers=_browser_ua)
        parsed = feedparser.parse(content)
        limit = int(cfg.get("limit", 25))
        entries = []
        for e in parsed.entries[:limit]:
            content = ""
            if getattr(e, "content", None):
                content = e.content[0].get("value", "")
            media = []
            for enc in getattr(e, "enclosures", []) or []:
                href = enc.get("href") if isinstance(enc, dict) else getattr(enc, "href", None)
                mtype = enc.get("type") if isinstance(enc, dict) else getattr(enc, "type", None)
                if href:
                    media.append({"url": href, "mime_type": mtype})
            for item in getattr(e, "media_content", []) or []:
                url = item.get("url") if isinstance(item, dict) else getattr(item, "url", None)
                mtype = item.get("type") if isinstance(item, dict) else getattr(item, "type", None)
                if url:
                    media.append({"url": url, "mime_type": mtype})
            thumb = getattr(e, "media_thumbnail", None)
            if thumb:
                t = thumb[0]
                turl = t.get("url") if isinstance(t, dict) else getattr(t, "url", None)
                if turl:
                    media.append({"url": turl, "mime_type": "image"})
            published_parsed = getattr(e, "published_parsed", None)
            updated_parsed = getattr(e, "updated_parsed", None)
            entries.append({
                "title": getattr(e, "title", ""),
                "url": getattr(e, "link", ""),
                "summary": getattr(e, "summary", ""),
                "content": content,
                "author": getattr(e, "author", ""),
                # Part 22 §5: keep published and updated distinct; the
                # normalizer labels provenance (feed_published/feed_updated).
                "published_parsed": published_parsed,
                "updated_parsed": updated_parsed,
                "published_at_source": (
                    "feed_published" if published_parsed
                    else "feed_updated" if updated_parsed else None),
                "language": getattr(e, "language", None),
                "media": media,
            })
        return entries

    async def normalize(self, raw_data):
        cfg = self.config.config or {}
        out = []
        for item in raw_data:
            n = normalize_article(item, source_language=cfg.get("language"),
                                  country_code=cfg.get("country"))
            if n:
                out.append(n)
        return out

    async def health_check(self) -> bool:
        cfg = self.config.config or {}
        url = cfg.get("url") or ""
        if not url:
            return False
        try:
            await fetch_bytes_safely(
                url, timeout=10,
                headers={"User-Agent": "Mozilla/5.0 (compatible; NewsIntelPro/0.1; RSS healthcheck)"})
            return True
        except Exception:
            return False


ConnectorRegistry.register("rss", RSSConnector)
