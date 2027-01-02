"""Batch 6: keyless public social readers (telegram_web, youtube_rss),
Hong Kong traffic camera seeds, legacy dead-camera retirement.

Isolated tests only — no DB, no network. Live verification was done
against the real endpoints on 2026-12-26 (see seed comments).
"""

import asyncio
import importlib.util
import re
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parent.parent

TG_FIXTURE = """
<div class="tgme_widget_message" data-post="alarabiya/172957">
  <div class="tgme_widget_message_bubble">
    <div class="tgme_widget_message_author"><a class="tgme_widget_message_owner_name" href="https://t.me/Alarabiya"><span dir="auto">العربية</span></a></div>
    <div class="tgme_widget_message_text js-message_text" dir="auto">خبر عاجل من صنعاء #اليمن<br>تفاصيل إضافية</div>
    <a class="tgme_widget_message_date" href="https://t.me/alarabiya/172957"><time datetime="2026-12-26T13:41:22+00:00"></time></a>
    <span class="tgme_widget_message_views">12.3K</span>
  </div>
</div>
<div class="tgme_widget_message" data-post="alarabiya/172958">
  <div class="tgme_widget_message_bubble">
    <div class="tgme_widget_message_photo_wrap" style="background-image:url('https://cdn4.telesco.pe/file/abc.jpg')"></div>
    <div class="tgme_widget_message_text js-message_text" dir="auto">صورة من الميدان</div>
    <a class="tgme_widget_message_date" href="https://t.me/alarabiya/172958"><time datetime="2026-12-26T13:47:05+00:00"></time></a>
  </div>
</div>
"""


def _load_seed_sources():
    spec = importlib.util.spec_from_file_location(
        "seed_sources_b6", BACKEND / "seed_sources.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_telegram_preview_parser_extracts_posts():
    from app.connectors.telegram_web import parse_telegram_preview

    posts = parse_telegram_preview(TG_FIXTURE)
    assert len(posts) == 2
    first, second = posts
    assert first["data_post"] == "alarabiya/172957"
    assert "خبر عاجل من صنعاء" in first["text"]
    assert "#اليمن" in first["text"]
    assert first["author"] == "العربية"
    assert first["views"] == "12.3K"
    assert first["datetime"] == "2026-12-26T13:41:22+00:00"
    assert first["url"] == "https://t.me/alarabiya/172957"
    assert second["media"] == ["https://cdn4.telesco.pe/file/abc.jpg"]


def test_telegram_preview_parser_tolerates_garbage():
    from app.connectors.telegram_web import parse_telegram_preview

    assert parse_telegram_preview("") == []
    assert parse_telegram_preview("<html><body>no posts</body></html>") == []
    assert parse_telegram_preview(None) == []


def test_telegram_web_normalize_shape():
    import app.connectors  # noqa: F401 - registration side-effects
    from app.connectors import ConnectorConfig, ConnectorRegistry
    from app.connectors.telegram_web import parse_telegram_preview

    cls = ConnectorRegistry.get("telegram_web")
    assert cls is not None
    conn = cls(ConnectorConfig(name="t", type="telegram_web", enabled=True,
                               config={"channel": "alarabiya", "language": "ar"},
                               credentials=None))
    raw = parse_telegram_preview(TG_FIXTURE)
    items = asyncio.run(conn.normalize(raw))
    assert len(items) == 2
    first = items[0]
    assert first["kind"] == "social"
    assert first["platform"] == "telegram"
    assert first["platform_id"] == "web:alarabiya:172957"
    assert first["account_id"] == "alarabiya"
    assert first["url"] == "https://t.me/alarabiya/172957"
    assert first["published_at"] is not None
    assert first["engagement"] == {"views": "12.3K"}
    assert "اليمن" in first["hashtags"]


def test_telegram_web_rejects_bad_handle():
    import app.connectors  # noqa: F401
    from app.connectors import ConnectorConfig, ConnectorNotConfiguredError, ConnectorRegistry

    cls = ConnectorRegistry.get("telegram_web")
    conn = cls(ConnectorConfig(name="t", type="telegram_web", enabled=True,
                               config={"channel": "bad handle!"},
                               credentials=None))
    with pytest.raises(ConnectorNotConfiguredError):
        asyncio.run(conn.normalize([]))


def test_youtube_rss_normalize_shape_and_live_flag():
    import app.connectors  # noqa: F401
    from app.connectors import ConnectorConfig, ConnectorRegistry

    cls = ConnectorRegistry.get("youtube_rss")
    assert cls is not None
    conn = cls(ConnectorConfig(
        name="y", type="youtube_rss", enabled=True,
        config={"channel_id": "UC7nv41HpN5wqwjC2EQykymQ", "language": "ar"},
        credentials=None))
    raw = {
        "channel_id": "UC7nv41HpN5wqwjC2EQykymQ",
        "live_map": {"dQw4w9WgXcQ": True},
        "items": [
            {"title": "عنوان الفيديو", "url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
             "guid": "yt:video:dQw4w9WgXcQ", "author": "الجزيرة نت",
             "published_at": "2026-12-26T10:00:00+00:00"},
            {"title": "خبر آخر", "url": "",
             "guid": "yt:video:abcDEF12345", "author": "",
             "published_at": None},
            {"title": "بلا معرف", "url": "https://example.com/x",
             "guid": "not-a-video", "author": "", "published_at": None},
        ],
    }
    items = asyncio.run(conn.normalize(raw))
    # Third item has no video id anywhere and must be skipped.
    assert len(items) == 2
    live_item, plain_item = items
    assert live_item["platform"] == "youtube"
    assert live_item["platform_id"] == "dQw4w9WgXcQ"
    assert live_item["is_live"] is True
    assert live_item["media_urls"] == ["https://i.ytimg.com/vi/dQw4w9WgXcQ/hqdefault.jpg"]
    assert plain_item["platform_id"] == "abcDEF12345"
    assert plain_item["url"] == "https://www.youtube.com/watch?v=abcDEF12345"
    assert plain_item["is_live"] is False


def test_youtube_rss_requires_channel_id_or_handle():
    import app.connectors  # noqa: F401
    from app.connectors import ConnectorConfig, ConnectorRegistry

    cls = ConnectorRegistry.get("youtube_rss")
    conn = cls(ConnectorConfig(name="y", type="youtube_rss", enabled=True,
                               config={}, credentials=None))
    assert conn._channel_id() is None
    assert conn._handle() is None
    bad = cls(ConnectorConfig(name="y", type="youtube_rss", enabled=True,
                              config={"channel_id": "not-a-channel"},
                              credentials=None))
    assert bad._channel_id() is None


def test_seeds_register_keyless_social_sources():
    mod = _load_seed_sources()
    by_type = {}
    for src in mod.DEFAULT_SOURCES:
        by_type.setdefault(src["type"], []).append(src)

    tg = by_type.get("telegram_web", [])
    yt = by_type.get("youtube_rss", [])
    assert {s["config"]["channel"] for s in tg} == {
        "alarabiya", "alhadath", "asharqnews",  # Batch 6
        # Batch 80: Yemen surge (probed live, titles verified)
        "almasdaronline", "ALYMENET", "alyemenchannel",  # marebpress retired Batch 89
        "almawqeapost", "NWSYEME", "France24_Arabic",  # Batch 89: marebpress/AlMayadeenChannel retired (probed dead)
        "sabqorg", "presstv", "mehrnews", "ajnetwork"}  # Batch 88 (probed live)
    assert len(yt) >= 8  # 5 Batch 6 + 3 Batch 10 + 5 Batch 11 (all feed-verified)
    for s in yt:
        assert re.fullmatch(r"UC[A-Za-z0-9_-]{22}", s["config"]["channel_id"])
    for s in tg + yt:
        assert s["is_active"] is True

    # Seeder matches existing rows BY NAME: a name clash with an RSS
    # source would silently repoint that row. Names must be unique.
    names = [s["name"] for s in mod.DEFAULT_SOURCES]
    assert len(names) == len(set(names))


def test_seeds_cameras_are_verified_hk_and_legacy_retired():
    mod = _load_seed_sources()
    assert [s["provider"] for s in mod.CAMERA_SOURCES] == ["hk-td", "caltrans-d7"]  # Batch 43
    assert len(mod.CAMERAS) == 21  # Batch 43: 11 HK snapshots + 10 Caltrans HLS
    for cam in [c for c in mod.CAMERAS if c["country_code"] == "HK"]:
        assert cam["source_url"].startswith("https://tdcctv.data.one.gov.hk/")
        assert cam["source_url"].endswith(".JPG")
        assert cam["content_type"] == "snapshot"
    for cam in [c for c in mod.CAMERAS if c["country_code"] == "US"]:  # Batch 43 HLS cams
        assert cam["content_type"] == "stream"
        assert cam["metadata"]["stream_url"].endswith("/playlist.m3u8")
    cam_ids = {c["provider_camera_id"] for c in mod.CAMERAS}
    assert set(mod.LEGACY_DEAD_CAMERA_IDS).isdisjoint(cam_ids)
    assert set(mod.LEGACY_DEAD_CAMERA_IDS) == {
        "uk-m25-j10", "uk-m6-j8", "us-101-sf", "us-405-la"}
