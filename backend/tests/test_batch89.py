"""Batch 89 tests: failing-source cleanup + infinite scroll prerequisites.

Backend half of B89 (the scroll UI is build-verified):
- Sources proven dead by a live probe of all 343 seeds are removed from
  the seed lists and disabled on existing rows by the boot seeder.
- Feeds that moved get probe-verified URL repairs, applied both to the
  seed list and to existing rows.
- The collector auto-disables sources that fail 100 times in a row so
  dead feeds stop burning collection slots and spamming FAILED badges.
"""

import uuid

from app.services.collector import _auto_disable_reached

MARK = f"b89-{uuid.uuid4().hex[:8]}"


# ---------- pure unit tests ----------

def test_auto_disable_threshold():
    assert _auto_disable_reached(100, 100) is True
    assert _auto_disable_reached(99, 100) is False
    assert _auto_disable_reached(0, 100) is False
    assert _auto_disable_reached(None, 100) is False
    assert _auto_disable_reached(250, 100) is True
    assert _auto_disable_reached("bad", 100) is False


def test_config_default_threshold():
    from app.core.config import settings
    assert settings.auto_disable_after_failures == 25  # Batch 90: lowered from 100


def test_retired_sources_removed_from_seeds():
    import seed_sources as ss
    names = {s["name"] for s in ss.DEFAULT_SOURCES + ss.SOCIAL_SOURCES + ss.JSON_SOURCES}
    for name in ss.RETIRED_SOURCE_NAMES:
        assert name not in names, name
    # spot-check the probed-dead headliners
    for name in ("Gulf News", "Saudi Gazette", "Middle East Eye", "VOA",
                 "Mareb Press on Telegram", "Al Mayadeen on Telegram"):
        assert name in ss.RETIRED_SOURCE_NAMES
    # country map must not orphan retired names
    assert not (set(ss._SOURCE_COUNTRY_CODES) & set(ss.RETIRED_SOURCE_NAMES))
    orphans = [n for n in ss._SOURCE_COUNTRY_CODES if n not in names]
    assert orphans == [], orphans


def test_url_repairs_applied_to_seeds():
    import seed_sources as ss
    by_name = {s["name"]: s for s in ss.DEFAULT_SOURCES}
    for name, url in ss._SOURCE_URL_REPAIRS.items():
        assert name not in ss.RETIRED_SOURCE_NAMES, name
        assert by_name[name]["url"] == url, name
    assert by_name["Times of India Top Stories"]["url"] == (
        "https://timesofindia.indiatimes.com/rssfeedstopstories.cms")
    assert by_name["Belqees News"]["url"] == "https://rss.belqees.net/feeds"
    assert by_name["Al Jazeera RSS"]["url"] == ss._SOURCE_URL_REPAIRS["Al Jazeera RSS"]


# ---------- DB-backed: seeder retire/repair on existing rows ----------

_sync_engine = None


def _sync_session():
    global _sync_engine
    if _sync_engine is None:
        from sqlalchemy import create_engine
        from app.core.config import settings
        _sync_engine = create_engine(settings.sync_database_url)
    from sqlalchemy.orm import sessionmaker
    return sessionmaker(bind=_sync_engine)()


def test_seeder_retires_and_repairs_existing_rows():
    import asyncio, importlib

    from sqlalchemy import select

    from app.db.models import NewsSource

    s = _sync_session()
    try:
        gulf = s.execute(select(NewsSource).where(
            NewsSource.name == "Gulf News")).scalar_one_or_none()
        if gulf is None:
            gulf = NewsSource(name="Gulf News", type="rss",
                              url="https://gulfnews.com/feed", is_active=True)
            s.add(gulf)
        else:
            gulf.is_active = True  # prove the seeder turns it off again
        belq = s.execute(select(NewsSource).where(
            NewsSource.name == "Belqees News")).scalar_one_or_none()
        if belq is None:
            belq = NewsSource(name="Belqees News", type="rss",
                              url="https://belqees.tv/rss", is_active=True)
            s.add(belq)
        else:
            belq.url = "https://belqees.tv/rss"  # stale URL to be repaired
            belq.config = {"url": "https://belqees.tv/rss"}
        s.commit()
    finally:
        s.close()

    import seed_sources as ss
    importlib.reload(ss)  # restore the real seeder (other fixtures may noop it)

    async def _run():
        from app.core.database import AsyncSessionLocal, engine
        from app.db.models import NewsSource as NS
        async with AsyncSessionLocal() as sess:
            await ss._seed_managed_sources(sess)
            await sess.commit()
            g = (await sess.execute(select(NS).where(NS.name == "Gulf News"))).scalar_one()
            b = (await sess.execute(select(NS).where(NS.name == "Belqees News"))).scalar_one()
            out = (g.is_active, b.url, (b.config or {}).get("url"))
        await engine.dispose()
        return out

    is_active, belq_url, belq_cfg_url = asyncio.run(_run())
    assert is_active is False
    assert belq_url == "https://rss.belqees.net/feeds"
    assert belq_cfg_url == "https://rss.belqees.net/feeds"
