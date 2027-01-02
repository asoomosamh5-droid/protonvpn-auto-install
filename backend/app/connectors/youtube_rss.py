"""YouTube public channels via the no-key RSS feed (videos.xml).

Resolves @handles to channel ids from the public channel page and
reads https://www.youtube.com/feeds/videos.xml?channel_id=<id> —
fully public, no API key, no account. Entries map onto youtube
SocialPost rows (the watch page becomes the video media asset).

config: handle (e.g. '@AJArabic'), channel_id (preferred when known),
        limit, language, country.
"""

import re
from typing import Optional
from urllib.parse import quote

import feedparser
import httpx

from app.core.logging import get_logger
from app.core.url_security import fetch_bytes_safely
from app.services.normalize import normalize_social
from .base import BaseConnector, ConnectorNotConfiguredError, ConnectorRegistry

logger = get_logger(__name__)

_CHANNEL_ID_RE = re.compile(r"UC[A-Za-z0-9_-]{22}")
_VIDEO_ID_RE = re.compile(r"^[\w-]{11}$")
_VIDEO_LIVE_RE = re.compile(r'"isLive"\s*:\s*true')
_FEED_UA = {"User-Agent": "Mozilla/5.0 (compatible; NewsIntelPro/0.1; RSS reader)"}
_PAGE_UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                          "(KHTML, like Gecko) Chrome/126.0 Safari/537.36"}


class YouTubeRssConnector(BaseConnector):
    """Keyless reader for public YouTube channels (RSS feed)."""

    def _channel_id(self) -> Optional[str]:
        cfg = self.config.config or {}
        cid = str(cfg.get("channel_id") or "").strip()
        return cid if _CHANNEL_ID_RE.fullmatch(cid) else None

    def _handle(self) -> Optional[str]:
        cfg = self.config.config or {}
        h = str(cfg.get("handle") or "").strip().lstrip("@")
        return h or None

    async def _resolve_channel(self) -> str:
        cid = self._channel_id()
        if cid:
            return cid
        handle = self._handle()
        if not handle:
            raise ConnectorNotConfiguredError(
                "youtube_rss requires config.channel_id or config.handle")
        url = f"https://www.youtube.com/@{quote(handle)}"
        async with httpx.AsyncClient(timeout=self.config.timeout,
                                     follow_redirects=True) as client:
            resp = await client.get(url, headers=_PAGE_UA)
        if resp.status_code == 404:
            raise ConnectorNotConfiguredError(
                f"YouTube handle @{handle} not found")
        resp.raise_for_status()
        text = resp.text or ""
        # The page carries many UC… strings (related channels, scripts);
        # only the canonical link / og:url identify THIS channel.
        m = (re.search(r'rel="canonical" href="https://www\.youtube\.com/channel/(UC[A-Za-z0-9_-]{22})"', text)
             or re.search(r'property="og:url" content="https://www\.youtube\.com/channel/(UC[A-Za-z0-9_-]{22})"', text)
             or re.search(r'"channelId"\s*:\s*"(UC[A-Za-z0-9_-]{22})"', text)
             or _CHANNEL_ID_RE.search(text))
        if not m:
            raise ConnectorNotConfiguredError(
                f"could not resolve channel id for @{handle} from its channel page")
        cid = m.group(1) if m.groups() else m.group(0)
        logger.info("youtube_rss resolved handle=%s channel_id=%s", handle, cid)
        return cid

    async def _prefetch_live(self, channel_id: str) -> dict:
        """Best-effort live map (video_id -> is_live) from the channel page.

        RSS entries alone do not reliably carry live status; the
        channel page JSON pairs videoId with isLive. One extra fetch,
        zero hard dependency: any failure yields an empty map.
        """
        handle = self._handle()
        if not handle:
            return {}
        try:
            async with httpx.AsyncClient(timeout=15, follow_redirects=True) as client:
                resp = await client.get(
                    f"https://www.youtube.com/@{quote(handle)}", headers=_PAGE_UA)
            text = resp.text or ""
        except Exception:
            return {}
        live: dict[str, bool] = {}
        for m in re.finditer(r'"videoId"\s*:\s*"([\w-]{11})"', text):
            window = text[m.start():m.start() + 600]
            live[m.group(1)] = bool(_VIDEO_LIVE_RE.search(window))
        return live

    async def fetch(self):
        channel_id = await self._resolve_channel()
        feed_url = (f"https://www.youtube.com/feeds/videos.xml"
                    f"?channel_id={quote(channel_id)}")
        try:
            content = await fetch_bytes_safely(feed_url, timeout=self.config.timeout,
                                               headers=_FEED_UA)
        except Exception:  # Batch 89: browser-UA retry (bot walls are intermittent)
            content = await fetch_bytes_safely(feed_url, timeout=self.config.timeout,
                                               headers=_PAGE_UA)
        parsed = feedparser.parse(content)
        entries = list(getattr(parsed, "entries", []) or [])
        if not entries:
            raise ConnectorNotConfiguredError(
                f"YouTube channel {channel_id} RSS feed returned no entries")
        items = []
        for e in entries:
            pub = (
                getattr(e, "published_parsed", None)
                or getattr(e, "updated_parsed", None)
            )
            published_at = None
            if pub:
                import calendar
                from datetime import datetime, timezone
                published_at = datetime.fromtimestamp(
                    calendar.timegm(pub), tz=timezone.utc).isoformat()
            items.append({
                "title": getattr(e, "title", "") or "",
                "url": getattr(e, "link", "") or "",
                "guid": getattr(e, "id", "") or "",
                "author": getattr(e, "author", "") or "",
                "published_at": published_at,
            })
        live_map = await self._prefetch_live(channel_id)
        logger.info("youtube_rss channel=%s entries=%s", channel_id, len(items))
        return {"items": items, "live_map": live_map, "channel_id": channel_id}

    async def normalize(self, raw_data):
        cfg = self.config.config or {}
        limit = int(cfg.get("limit", 25))
        items = (raw_data or {}).get("items") or []
        live_map = (raw_data or {}).get("live_map") or {}
        channel_id = (raw_data or {}).get("channel_id") or self._channel_id() or ""
        out = []
        for e in items[:limit]:
            link = (e.get("url") or "").strip()
            guid = (e.get("guid") or "").strip()
            # YouTube feed ids are "yt:video:<11-char id>"; only that
            # shape (or a watch?v= link) may yield a platform_id.
            vid = guid[len("yt:video:"):].strip() if guid.startswith("yt:video:") else ""
            if not _VIDEO_ID_RE.match(vid):
                m = re.search(r"[?&]v=([\w-]{11})", link)
                vid = m.group(1) if m else ""
            if not vid:
                continue
            url = link or f"https://www.youtube.com/watch?v={vid}"
            raw = {
                "platform_id": vid,
                "account_name": e.get("author") or channel_id,
                "account_id": channel_id,
                "post_text": (e.get("title") or "").strip(),
                "url": url,
                "published_at": e.get("published_at"),
                "engagement": {},
                "hashtags": [],
                "media_urls": [f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg"],
            }
            n = normalize_social(raw, platform="youtube",
                                 source_language=cfg.get("language"),
                                 country_code=cfg.get("country"))
            if n:
                n["is_live"] = bool(live_map.get(vid, False))
                out.append(n)
        return out

    async def health_check(self) -> bool:
        try:
            cid = await self._resolve_channel()
        except Exception:
            return False
        try:
            async with httpx.AsyncClient(timeout=10, follow_redirects=True) as client:
                r = await client.get(
                    f"https://www.youtube.com/feeds/videos.xml?channel_id={cid}",
                    headers=_FEED_UA)
            return r.status_code == 200 and "<feed" in r.text[:2000]
        except Exception:
            return False


ConnectorRegistry.register("youtube_rss", YouTubeRssConnector)
