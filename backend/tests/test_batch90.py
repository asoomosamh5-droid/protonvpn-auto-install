"""Batch 90 tests: map Arabic titles, geo latin-boundary guard, GN replacements.

Root causes covered:
- map points carried title_ar=None always (getattr on a nonexistent
  column) — popups stayed in Spanish/English; events had no
  translation path at all.
- _city_name_hit used raw substring for names >=4 chars: latin city
  names hiding inside unrelated foreign words plotted overseas
  stories at Yemeni cities.
- Outlets whose direct RSS 403s from datacenter IPs get Google-News
  site: replacements (probe-verified); auto-disable threshold 100->25.
"""

import uuid
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from app.main import app
from app.services.geo import _city_name_hit

MARK = f"b90-{uuid.uuid4().hex[:8]}"


# ---------- pure unit tests ----------

def test_latin_names_need_boundaries():
    # substring inside a longer latin word must NOT hit anymore
    assert _city_name_hit("clima extremo en la region", "lima") is False
    assert _city_name_hit("santander bank announced", "tander") is False
    assert _city_name_hit("familias reciben el ano nuevo", "iedo") is False
    # standalone latin names still hit
    assert _city_name_hit("lima extreme weather hits coast", "lima") is True
    assert _city_name_hit("news from sanaa today", "sanaa") is True


def test_arabic_names_keep_substring():
    # Arabic prefixes (و/ب/ال) attach to the name — substring must stay
    assert _city_name_hit("فيصنعاء اليوم", "صنعاء") is True
    assert _city_name_hit("اشتباكات في عدن", "عدن") is True


def test_gn_site_replacements_seeded():
    import seed_sources as ss
    by_name = {s["name"]: s for s in ss.DEFAULT_SOURCES}
    for name in ("GN Al Arabiya", "GN Al Hadath", "GN Arab News", "GN Al Khaleej",
                 "GN Al Yaum", "GN Al Riyadh", "GN Al Jazirah", "GN Saudi Gazette",
                 "GN Ahram Online", "GN El Watan EG", "GN Al Masry Youm",
                 "GN Al Akhbar LB", "GN Saba News", "GN Al Masdar",
                 "GN Sudan Tribune", "GN Al Araby", "GN Middle East Eye"):
        assert name in by_name, name
        assert "site%3A" in by_name[name]["url"], name
    assert ss._SOURCE_COUNTRY_CODES["GN Al Arabiya"] == "SA"
    assert ss._SOURCE_COUNTRY_CODES["GN Saba News"] == "YE"
    assert ss._SOURCE_COUNTRY_CODES["GN Al Khaleej"] == "AE"
    names = set(by_name)
    assert [n for n in ss._SOURCE_COUNTRY_CODES if n not in names] == []


def test_auto_disable_threshold_is_25():
    from app.core.config import settings
    assert settings.auto_disable_after_failures == 25


# ---------- DB-backed fixture (single portal loop, like batch85/87/88) ----------

@pytest.fixture(scope="module")
def client():
    import argus_import
    import seed_sources
    import app.services.scheduler as scheduler_mod

    saved = (seed_sources._seed_cameras, seed_sources._seed_managed_sources,
             argus_import.import_argus_cameras, scheduler_mod.start_scheduler)

    async def _noop(*a, **k):
        return 0

    seed_sources._seed_cameras = _noop
    seed_sources._seed_managed_sources = _noop
    argus_import.import_argus_cameras = _noop
    scheduler_mod.start_scheduler = lambda: None
    try:
        with TestClient(app, raise_server_exceptions=False) as c:
            yield c
    finally:
        (seed_sources._seed_cameras, seed_sources._seed_managed_sources,
         argus_import.import_argus_cameras, scheduler_mod.start_scheduler) = saved


_sync_engine = None


def _sync_session():
    global _sync_engine
    if _sync_engine is None:
        from sqlalchemy import create_engine
        from app.core.config import settings
        _sync_engine = create_engine(settings.sync_database_url)
    from sqlalchemy.orm import sessionmaker
    return sessionmaker(bind=_sync_engine)()


@pytest.fixture(scope="module")
def seeded(client):
    from app.core.database import AsyncSessionLocal
    from app.db.models import (ArticleTranslation, Country, Event, EventSource,
                               Location, NewsArticle, NewsSource)

    async def _seed():
        now = datetime.now(timezone.utc)
        async with AsyncSessionLocal() as s:
            sa = (await s.execute(select(Country).where(Country.code == "SA"))).scalar_one_or_none()
            if sa is None:
                sa = Country(code="SA", name_en="Saudi Arabia", name_ar="السعودية", is_monitored=True)
                s.add(sa)
                await s.flush()
            loc = Location(country_id=sa.id, city=f"{MARK} city",
                           place_name=f"{MARK} city", latitude=24.71, longitude=46.67,
                           coordinate_source="b90-test", precision="city")
            s.add(loc)
            src = NewsSource(name=f"{MARK} src", type="rss",
                             url=f"https://example.com/{MARK}.xml", country_id=sa.id, is_active=True)
            s.add(src)
            await s.flush()
            art = NewsArticle(
                source_id=src.id, country_id=sa.id, location_id=loc.id,
                title=f"{MARK} Lima floods displace families after rains",
                summary="Heavy rains hit the coast",
                url=f"https://example.com/{MARK}/a1", language="es",
                verification_status="unverified",
                published_at=now - timedelta(minutes=20),
                first_seen_at=now - timedelta(minutes=20),
                fetched_at=now - timedelta(minutes=20))
            s.add(art)
            await s.flush()
            s.add(ArticleTranslation(
                news_article_id=art.id, source_language="es", target_language="ar",
                translated_title="فيضانات ليما تشرد العائلات بعد الأمطار",
                translated_summary="أمطار غزيرة تضرب الساحل"))
            ev = Event(title=f"{MARK} Lima floods event", country_id=sa.id,
                       start_at=now - timedelta(minutes=15))
            s.add(ev)
            await s.flush()
            s.add(EventSource(event_id=ev.id, news_article_id=art.id))
            await s.commit()
            return {"art_id": art.id, "ev_id": ev.id, "loc_id": loc.id, "src_id": src.id}

    ids = client.portal.call(_seed)
    yield ids
    from app.db.models import Event, Location, NewsArticle, NewsSource
    s = _sync_session()
    try:
        s.execute(delete(EventSource).where(EventSource.event_id == ids["ev_id"]))
        s.execute(delete(Event).where(Event.id == ids["ev_id"]))
        s.execute(delete(NewsArticle).where(NewsArticle.id == ids["art_id"]))
        s.execute(delete(Location).where(Location.id == ids["loc_id"]))
        s.execute(delete(NewsSource).where(NewsSource.id == ids["src_id"]))
        s.commit()
    finally:
        s.close()


def test_map_news_carries_real_arabic_title(client, seeded):
    import functools

    from app.api.v1.map import map_news

    res = client.portal.call(functools.partial(map_news, q=MARK, limit=500, min_threat_score=None))
    points = [p for p in res["points"] if p.get("article_id") == seeded["art_id"]]
    assert points, res["points"][:2]
    assert points[0]["title_ar"] == "فيضانات ليما تشرد العائلات بعد الأمطار"
    assert points[0]["summary_ar"] == "أمطار غزيرة تضرب الساحل"


def test_map_live_news_carries_real_arabic_title(client, seeded):
    import functools

    from app.api.v1.map import map_live_news

    res = client.portal.call(functools.partial(map_live_news, limit=1000))
    points = [p for p in res["points"] if p.get("article_id") == seeded["art_id"]]
    assert points
    assert points[0]["title_ar"] == "فيضانات ليما تشرد العائلات بعد الأمطار"


def test_map_events_carries_first_article_translation(client, seeded):
    import functools

    from app.api.v1.map import map_events

    res = client.portal.call(functools.partial(map_events, q=MARK, limit=500))
    points = [p for p in res["points"] if p.get("id") == seeded["ev_id"]]
    assert points, res["points"][:2]
    assert points[0]["article_id"] == seeded["art_id"]
    assert points[0]["title_ar"] == "فيضانات ليما تشرد العائلات بعد الأمطار"
