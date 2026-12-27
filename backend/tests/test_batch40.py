"""Batch 40 (LIVE RESOLVER + CAMS EAGER): the user reported live
channels still dead after Batch 39. Root cause proven in a real
browser engine (headless Chromium, HTTP origin): YouTube's
/embed/live_stream?channel_id= embeds now return "This video is
unavailable" on BOTH the www and nocookie hosts, while embedding
the channel's CURRENT live videoId plays immediately. Batch 40
resolves that videoId server-side (canonical watch URL of the
channel /live page, 45s cache, strict channel-id validation)
and embeds by id; offline channels get an honest offline panel
with the official YouTube button instead of a dead player.
Cameras: popup images drop loading=lazy (lazy-in-display:none
stalls in some engines; eager preloads while hidden, instant on
open) — raw URLs and onError-hide from Batch 39 stay.

Static-contract + parser unit tests (isolated, no network).
Live proof is the production build + Jest run alongside.
"""

from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
FRONTEND = BACKEND.parent / "frontend"


def _read(rel: str) -> str:
    return (FRONTEND / rel).read_text(encoding="utf-8")


def test_extract_live_video_id_canonical():
    from app.api.v1.live import extract_live_video_id

    html = ('<link rel="canonical" href="https://www.youtube.com/'
            'watch?v=gCNeDWCI0vo">')
    assert extract_live_video_id(html) == "gCNeDWCI0vo"
    assert extract_live_video_id('<link rel="canonical" href="undefined">') is None
    assert extract_live_video_id("") is None
    assert extract_live_video_id("<html>nothing here</html>") is None


def test_extract_live_video_id_isnow_window():
    from app.api.v1.live import extract_live_video_id

    html = '{"videoId":"FelGGahCbS8","isLiveNow":true}'
    assert extract_live_video_id(html) == "FelGGahCbS8"


def test_channel_id_validation():
    from app.api.v1.live import CHANNEL_ID_RE

    assert CHANNEL_ID_RE.match("UCNye-wNBqNL5ZzHSJj3l8Bg")
    assert not CHANNEL_ID_RE.match("../../etc/passwd")
    assert not CHANNEL_ID_RE.match("UCshort")
    assert not CHANNEL_ID_RE.match("");  # noqa: B033 - regex on empty


def test_resolver_wired_end_to_end():
    live_py = (BACKEND / "app/api/v1/live.py").read_text(encoding="utf-8")
    main_py = (BACKEND / "app/main.py").read_text(encoding="utf-8")
    assert '"/live/resolve/{channel_id}"' in live_py
    assert "live_router" in main_py
    api_ts = _read("src/lib/api.ts")
    assert "resolveLiveStream" in api_ts
    dash = _read("src/app/dashboard/page.tsx")
    comp = _read("src/components/feed/live-tv.tsx")
    assert "resolveLiveStream" in dash and "resolveLiveStream" in comp
    assert "embed/live_stream" not in dash and "embed/live_stream" not in comp  # dead endpoint retired


def test_offline_i18n_and_eager_cams():
    i18n = _read("src/lib/i18n.tsx")
    assert i18n.count("live_offline:") == 2  # ar + en
    dash = _read("src/app/dashboard/page.tsx")
    # lazy remains only on article thumbs + the live iframe, not cam snapshots
    assert dash.count('loading="lazy"') == 2
