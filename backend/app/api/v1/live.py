"""Batch 40 — live-stream resolver.

YouTube's `/embed/live_stream?channel_id=` endpoint no longer
resolves a channel to its current broadcast: every embed shows
"This video is unavailable" even for 24/7 channels (verified in
a real browser engine — live_stream embeds fail on both the
www and nocookie hosts, while an embed by the channel's CURRENT
live videoId plays immediately). This router resolves that
videoId server-side by fetching the channel /live page and
reading the canonical watch URL (or following the redirect to
the watch page), caches per channel for 45s, and returns
video_id=null when the channel is offline or unresolvable so
the UI can show the official YouTube fallback instead of a dead
player. The channel id is strictly validated (UC + 22 chars)
and the upstream host is fixed, so no SSRF surface.
"""

import re
import time

import httpx
from fastapi import APIRouter, Depends, HTTPException

from app.api.deps import get_current_user
from app.db.models import User

router = APIRouter(tags=["live"])

CHANNEL_ID_RE = re.compile(r"^UC[\w-]{22}$")
_CANONICAL_RE = re.compile(
    r'<link rel="canonical" href="https://www\.youtube\.com/watch\?v=([\w-]{11})"'
)
_WATCH_URL_RE = re.compile(r"/watch\?v=([\w-]{11})")
_LIVE_NOW_RES = (
    re.compile(r'"videoId":"([\w-]{11})"[^}]{0,400}"isLiveNow":true'),
    re.compile(r'"isLiveNow":true[^}]{0,400}"videoId":"([\w-]{11})"'),
)

_CACHE: dict[str, tuple[str | None, float]] = {}
_CACHE_TTL = 45.0
_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)


def extract_live_video_id(html: str) -> str | None:
    """Current live videoId from a channel /live page, or None."""
    m = _CANONICAL_RE.search(html or "")
    if m:
        return m.group(1)
    for rx in _LIVE_NOW_RES:
        m = rx.search(html or "")
        if m:
            return m.group(1)
    return None


@router.get("/live/resolve/{channel_id}")
async def resolve_live(
    channel_id: str,
    user: User = Depends(get_current_user),
):
    if not CHANNEL_ID_RE.match(channel_id):
        raise HTTPException(status_code=422, detail="invalid channel_id")
    now = time.monotonic()
    hit = _CACHE.get(channel_id)
    if hit and hit[1] > now:
        vid = hit[0]
        return {"channel_id": channel_id, "video_id": vid, "live": vid is not None}
    vid: str | None = None
    try:
        async with httpx.AsyncClient(
            timeout=12.0,
            follow_redirects=True,
            headers={"User-Agent": _USER_AGENT, "Accept-Language": "en-US,en;q=0.9"},
        ) as client:
            # Batch 63: datacenter IPs often get a consent/robot wall with
            # no cookies, which silently breaks resolution (24/7 channels
            # showed "offline"). Warm the cookie jar + accept consent first.
            try:
                await client.get("https://www.youtube.com/")
            except Exception:
                pass
            try:
                await client.get(
                    "https://consent.youtube.com/complete"
                    "?continue=https%3A%2F%2Fwww.youtube.com%2F&gl=US&m=1&pc=tc&hl=en&cm=2&optin=1"
                )
            except Exception:
                pass
            resp = await client.get(
                f"https://www.youtube.com/channel/{channel_id}/live"
            )
            m = _WATCH_URL_RE.search(str(resp.url))
            if m and "/watch" in str(resp.url):
                vid = m.group(1)
            else:
                vid = extract_live_video_id(resp.text)
            if vid is None:
                # Batch 64: mobile host often serves canonical/redirect
                # when the desktop host walls datacenter IPs.
                try:
                    mresp = await client.get(f"https://m.youtube.com/channel/{channel_id}/live")
                    mm = _WATCH_URL_RE.search(str(mresp.url))
                    vid = mm.group(1) if mm and "/watch" in str(mresp.url) else extract_live_video_id(mresp.text)
                except Exception:
                    vid = None
            if vid is None:
                # Fallback: the /streams page lists the live broadcast.
                try:
                    streams = await client.get(
                        f"https://www.youtube.com/channel/{channel_id}/streams"
                    )
                    vid = extract_live_video_id(streams.text)
                except Exception:
                    vid = None
    except Exception:
        vid = None
    _CACHE[channel_id] = (vid, now + (_CACHE_TTL if vid else 10.0))  # Batch 64: failures expire fast
    return {"channel_id": channel_id, "video_id": vid, "live": vid is not None}
