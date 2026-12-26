"""Telegram public channels via the t.me/s web preview (no token).

Reads only channels whose owner enabled the public preview page
(https://t.me/s/<channel>); private/restricted channels return no
posts and are reported as NOT CONFIGURED — restrictions are never
bypassed. Posts are normalized onto the same 'telegram' platform
surface as the Bot API connector (platform_id namespaced
'web:<channel>:<post_id>' so dedup keys never collide).

config: channel (required handle, '@' optional), limit, language, country.
"""

import re
from html.parser import HTMLParser
from typing import Optional

import httpx

from app.core.logging import get_logger
from app.services.normalize import normalize_social
from .base import BaseConnector, ConnectorNotConfiguredError, ConnectorRegistry

logger = get_logger(__name__)

_CHANNEL_RE = re.compile(r"^[A-Za-z0-9_]{3,32}$")
_BG_URL_RE = re.compile(r"url\(['\"]?([^'\")]+)['\"]?\)")
_UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/126.0 Safari/537.36"}


class _TelegramPreviewParser(HTMLParser):
    """Extract posts from a public t.me/s/<channel> preview page.

    Deliberately forgiving: Telegram markup evolves, so a block that
    lacks a data-post id or any content is skipped rather than failing
    the whole page.
    """

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.posts: list[dict] = []
        self._cur: Optional[dict] = None
        self._div_depth = 0
        self._capture: Optional[str] = None
        self._capture_depth = 0
        self._buf: list[str] = []
        self._in_date_link = False

    def _start_capture(self, kind: str) -> None:
        self._capture = kind
        self._capture_depth = self._div_depth
        self._buf = []

    def _finish_capture(self) -> None:
        text = "".join(self._buf).strip()
        if self._cur is not None and text:
            if self._capture == "text":
                self._cur["text"] = text
            elif self._capture == "author":
                self._cur["author"] = text
            elif self._capture == "views":
                self._cur["views"] = text
        self._capture = None
        self._buf = []

    def _emit(self) -> None:
        post = self._cur
        self._cur = None
        self._capture = None
        self._buf = []
        self._in_date_link = False
        if post and post.get("data_post"):
            self.posts.append(post)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        cls = (a.get("class") or "").split()
        if tag == "div" and "data-post" in a and self._cur is None:
            self._cur = {"data_post": a.get("data-post", ""), "text": "",
                         "author": "", "views": "", "media": [],
                         "datetime": None, "url": None}
            self._div_depth = 1
            return
        if self._cur is None:
            return
        if tag == "div":
            self._div_depth += 1
            if "tgme_widget_message_text" in cls:
                self._start_capture("text")
            if "tgme_widget_message_photo_wrap" in cls:
                m = _BG_URL_RE.search(a.get("style") or "")
                if m:
                    self._cur["media"].append(m.group(1))
        elif tag == "br" and self._capture == "text":
            self._buf.append("\n")
        elif tag == "a":
            if "tgme_widget_message_date" in cls:
                self._in_date_link = True
                self._cur["url"] = a.get("href")
            elif "tgme_widget_message_owner_name" in cls:
                self._start_capture("author")
            elif "tgme_widget_message_video_thumb" in cls:
                m = _BG_URL_RE.search(a.get("style") or "")
                if m:
                    self._cur["media"].append(m.group(1))
        elif tag == "span" and "tgme_widget_message_views" in cls:
            self._start_capture("views")
        elif tag == "time" and self._in_date_link:
            self._cur["datetime"] = a.get("datetime")

    def handle_endtag(self, tag):
        if self._cur is None:
            return
        if tag == "a":
            if self._capture == "author":
                self._finish_capture()
            self._in_date_link = False
        elif tag == "span" and self._capture == "views":
            self._finish_capture()
        if tag == "div":
            if self._capture == "text" and self._div_depth == self._capture_depth:
                self._finish_capture()
            self._div_depth -= 1
            if self._div_depth == 0:
                self._emit()

    def handle_data(self, data):
        if self._capture and self._cur is not None:
            self._buf.append(data)


def parse_telegram_preview(html_text: str) -> list[dict]:
    """Parse a t.me/s preview page into raw post dicts (oldest first)."""
    parser = _TelegramPreviewParser()
    parser.feed(html_text or "")
    parser.close()
    return parser.posts


class TelegramWebConnector(BaseConnector):
    """Keyless reader for public Telegram channels (t.me/s preview)."""

    def _channel(self) -> str:
        cfg = self.config.config or {}
        channel = str(cfg.get("channel") or "").strip().lstrip("@")
        if not _CHANNEL_RE.match(channel):
            raise ConnectorNotConfiguredError(
                f"telegram_web requires a valid channel handle, got {channel!r}")
        return channel

    async def fetch(self):
        channel = self._channel()
        url = f"https://t.me/s/{channel}"
        async with httpx.AsyncClient(timeout=self.config.timeout,
                                     follow_redirects=True) as client:
            resp = await client.get(url, headers=_UA)
        if resp.status_code == 404:
            raise ConnectorNotConfiguredError(
                f"Telegram channel @{channel} not found (no public preview page)")
        resp.raise_for_status()
        posts = parse_telegram_preview(resp.text)
        if not posts:
            raise ConnectorNotConfiguredError(
                f"Telegram channel @{channel} returned no public posts "
                "(preview disabled or channel restricted)")
        logger.info("telegram_web fetched channel=%s posts=%s", channel, len(posts))
        return posts

    async def normalize(self, raw_data):
        cfg = self.config.config or {}
        channel = self._channel()
        limit = int(cfg.get("limit", 25))
        out = []
        for post in (raw_data or [])[-limit:]:
            data_post = post.get("data_post") or ""
            post_id = data_post.rsplit("/", 1)[-1] if "/" in data_post else data_post
            if not post_id:
                continue
            text = (post.get("text") or "").strip()
            raw = {
                "platform_id": f"web:{channel}:{post_id}",
                "account_name": post.get("author") or channel,
                "account_id": channel,
                "post_text": text,
                "url": post.get("url") or f"https://t.me/{channel}/{post_id}",
                "published_at": post.get("datetime"),
                "engagement": {"views": post["views"]} if post.get("views") else {},
                "hashtags": [w[1:].strip(".,!?;:") for w in text.split()
                             if w.startswith("#") and len(w) > 1],
                "media_urls": post.get("media") or [],
            }
            n = normalize_social(raw, platform="telegram",
                                 source_language=cfg.get("language"),
                                 country_code=cfg.get("country"))
            if n:
                out.append(n)
        return out

    async def health_check(self) -> bool:
        try:
            channel = self._channel()
        except ConnectorNotConfiguredError:
            return False
        try:
            async with httpx.AsyncClient(timeout=10, follow_redirects=True) as client:
                r = await client.get(f"https://t.me/s/{channel}", headers=_UA)
            return r.status_code == 200 and "tgme_widget_message" in r.text
        except Exception:
            return False


ConnectorRegistry.register("telegram_web", TelegramWebConnector)
