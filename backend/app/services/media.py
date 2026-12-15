"""Multimedia helpers: URL validation, type detection, asset persistence.

Only metadata + legitimate external URLs are stored; media files themselves
are never downloaded or copied.
"""

from urllib.parse import urlparse

from sqlalchemy import select

from app.core.logging import get_logger
from app.db.models import MediaAsset

logger = get_logger(__name__)

_IMAGE_EXT = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".avif", ".bmp", ".svg"}
_VIDEO_EXT = {".mp4", ".webm", ".mov", ".m4v", ".mkv"}
_AUDIO_EXT = {".mp3", ".wav", ".ogg", ".m4a", ".aac", ".flac"}


def validate_media_url(url: str | None) -> str | None:
    """Return a safe http(s) URL or None. Rejects credentials, odd schemes,
    fragments with scripts, and anything beyond the DB column limit."""
    if not url or not isinstance(url, str):
        return None
    u = url.strip()
    if not u or len(u) > 500:
        return None
    try:
        p = urlparse(u)
    except Exception:
        return None
    if p.scheme.lower() not in ("http", "https"):
        return None
    if not p.hostname or p.username or p.password:
        return None
    # Rebuild without fragment (fragments never needed for media identity)
    rebuilt = p._replace(fragment="").geturl()
    return rebuilt[:500]


def guess_media_type(url: str, mime_hint: str | None = None) -> str:
    if mime_hint:
        mt = mime_hint.lower()
        if mt.startswith("image/"):
            return "image"
        if mt.startswith("video/"):
            return "video"
        if mt.startswith("audio/"):
            return "audio"
    path = urlparse(url).path.lower()
    ext = "." + path.rsplit(".", 1)[-1] if "." in path.rsplit("/", 1)[-1] else ""
    if ext in _IMAGE_EXT:
        return "image"
    if ext in _VIDEO_EXT:
        return "video"
    if ext in _AUDIO_EXT:
        return "audio"
    return "link"


async def persist_media_asset(
    session,
    *,
    url: str | None,
    type_hint: str | None = None,
    mime_hint: str | None = None,
    thumbnail_url: str | None = None,
    platform: str | None = None,
    source_id: int | None = None,
    news_article_id: int | None = None,
    social_post_id: int | None = None,
    caption: str | None = None,
    metadata: dict | None = None,
) -> MediaAsset | None:
    safe_url = validate_media_url(url)
    if not safe_url:
        return None
    existing = (await session.execute(
        select(MediaAsset).where(MediaAsset.url == safe_url))).scalar_one_or_none()
    if existing:
        return None
    asset = MediaAsset(
        type=(type_hint or guess_media_type(safe_url, mime_hint))[:20],
        url=safe_url,
        thumbnail_url=validate_media_url(thumbnail_url) if thumbnail_url else None,
        platform=platform[:50] if platform else None,
        source_id=source_id,
        news_article_id=news_article_id,
        social_post_id=social_post_id,
        caption=(caption or "")[:2000] or None,
        mime_type=mime_hint[:100] if mime_hint else None,
        media_metadata=metadata or {},
    )
    session.add(asset)
    return asset
