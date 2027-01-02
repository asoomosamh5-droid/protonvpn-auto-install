"""Batch 88 tests: collection speed + Yemen/region source surge.

Root causes covered:
- collect_all_active() walked due sources strictly sequentially and the
  scheduler then slept collect_interval (900s): fresh news took
  25-45 minutes; one dead feed burned a 30s timeout serially per cycle.
- Seeded sources carried no country, so their articles landed with
  country_id NULL and region_class 'international' — the Yemen tab
  (country_code=YE) and middle-east tab stayed near-empty.
- News list payloads carried every article's full content column.
"""

import re
import uuid
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select

import app.services.collector as collector
from app.main import app
from app.services.collector import _effective_interval

MARK = f"b88-{uuid.uuid4().hex[:8]}"


# ---------- pure unit tests (no DB) ----------

def test_effective_interval_caps_healthy_sources():
    assert _effective_interval(900, 0, cap=300, default=900) == 300
    assert _effective_interval(1800, 0, cap=300, default=900) == 300
    assert _effective_interval(None, 0, cap=300, default=900) == 300
    assert _effective_interval(120, 0, cap=300, default=900) == 120  # shorter seed wins
    assert _effective_interval(900, 1, cap=300, default=900) == 300
    assert _effective_interval(900, 2, cap=300, default=900) == 300


def test_effective_interval_backs_off_failures():
    assert _effective_interval(900, 3, cap=300, default=900) == 600
    assert _effective_interval(900, 4, cap=300, default=900) == 1200
    assert _effective_interval(900, 5, cap=300, default=900) == 1800
    assert _effective_interval(900, 9, cap=300, default=900) == 1800


def _load_seed_sources():
    import seed_sources
    return seed_sources


def test_b88_new_direct_sources_seeded():
    mod = _load_seed_sources()
    by_name = {s["name"]: s for s in mod.DEFAULT_SOURCES}
    for name in ("Ajel News", "Akhbaar24 SA", "Press TV", "Sabq on Telegram",
                 "Press TV on Telegram", "Mehr News on Telegram",
                 "AJ Network on Telegram"):
        assert name in by_name, name
    assert by_name["Ajel News"]["url"] == "https://ajel.sa/rss.xml"
    tg_channels = {s["config"]["channel"] for s in mod.DEFAULT_SOURCES
                   if s["type"] == "telegram_web"}
    assert {"sabqorg", "presstv", "mehrnews", "ajnetwork"} <= tg_channels
    # Google-News Yemen/region queries: old ~59 + 19 new
    gn = [n for n in by_name if n.startswith("GN ")]
    assert len(gn) >= 75, len(gn)
    for name in ("GN Houthis Today AR", "GN Yemen Ports AR", "GN Mukalla AR",
                 "GN Central Bank Yemen", "GN Iran AR", "GN Saudi EN"):
        assert name in by_name, name
        assert by_name[name]["collect_interval_seconds"] <= 1800
    # names unique (seeder matches by name)
    assert len(by_name) == len(mod.DEFAULT_SOURCES)


def test_b88_source_country_map_complete():
    mod = _load_seed_sources()
    cmap = mod._SOURCE_COUNTRY_CODES
    assert cmap["Ajel News"] == "SA"
    assert cmap["Sabq on Telegram"] == "SA"
    assert cmap["Press TV"] == "IR"
    assert cmap["Mehr News on Telegram"] == "IR"
    assert cmap["GN Iran AR"] == "IR"
    assert cmap["GN Houthis Today AR"] == "YE"
    assert cmap["GN Yemen Ports AR"] == "YE"
    assert cmap["Yemen Post"] == "YE"
    assert cmap["Al Arabiya"] == "SA"
    codes = set(cmap.values())
    assert codes <= {"YE", "SA", "AE", "QA", "IR", "IQ", "SY", "LB", "PS", "EG",
                     "JO", "BH", "OM", "MA", "SD", "TR", "PK"}
    # every mapped name must be a real seeded source (no orphans)
    names = {s["name"] for s in mod.DEFAULT_SOURCES}
    orphans = [n for n in cmap if n not in names]
    assert orphans == [], orphans


# ---------- DB-backed fixture (single portal loop, like batch85/87) ----------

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
    from datetime import datetime, timedelta, timezone

    from app.core.database import AsyncSessionLocal
    from app.db.models import Country, NewsArticle, NewsSource

    async def _seed():
        now = datetime.now(timezone.utc)
        async with AsyncSessionLocal() as s:
            sa = (await s.execute(select(Country).where(Country.code == "SA"))).scalar_one_or_none()
            if sa is None:
                sa = Country(code="SA", name_en="Saudi Arabia", name_ar="السعودية", is_monitored=True)
                s.add(sa)
                await s.flush()
            src = NewsSource(name=f"{MARK} src", type="rss",
                             url=f"https://example.com/{MARK}.xml", country_id=sa.id, is_active=True)
            s.add(src)
            await s.flush()
            art = NewsArticle(
                source_id=src.id, country_id=None, region_class="international",
                title=f"{MARK} Riyadh summit concludes",
                summary="قمة الرياض تختتم أعمالها",
                content="FULL BODY TEXT that lists must not carry " + MARK,
                url=f"https://example.com/{MARK}/sa1", language="en",
                verification_status="unverified",
                published_at=now - timedelta(minutes=30),
                first_seen_at=now - timedelta(minutes=30),
                fetched_at=now - timedelta(minutes=30))
            s.add(art)
            await s.commit()
            return {"src_id": src.id, "art_id": art.id, "sa_id": sa.id}

    ids = client.portal.call(_seed)

    from app.core.security import create_access_token, get_password_hash
    from app.db.models import Role, User, UserRoleAssociation

    s = _sync_session()
    try:
        from app.db.models import User as _U
        u = _U(email=f"{MARK}@example.com",
               hashed_password=get_password_hash("b88-pass-1234"),
               is_active=True, account_status="active", is_superuser=False)
        s.add(u)
        s.flush()
        role = s.execute(select(Role).where(Role.name == "VIEWER")).scalar_one_or_none()
        if role is None:
            role = Role(name="VIEWER", description="b88 test viewer")
            s.add(role)
            s.flush()
        s.add(UserRoleAssociation(user_id=u.id, role_id=role.id))
        s.commit()
        uid = u.id
    finally:
        s.close()
    token = create_access_token({"sub": str(uid)})
    yield {**ids, "user_id": uid,
           "headers": {"Authorization": f"Bearer {token}"}}
    # cleanup (bulk deletes; urls/names are ASCII-marked)
    from app.db.models import NewsArticle, NewsSource, User
    s = _sync_session()
    try:
        s.execute(delete(NewsArticle).where(NewsArticle.url.like(f"https://example.com/{MARK}/%")))
        s.execute(delete(NewsSource).where(NewsSource.id == ids["src_id"]))
        s.execute(delete(User).where(User.id == uid))
        s.commit()
    finally:
        s.close()


# ---------- ingest fallback + geo inheritance ----------

def test_ingest_falls_back_to_source_country(client, seeded):
    from datetime import datetime, timezone

    from app.core.database import AsyncSessionLocal
    from app.db.models import NewsArticle

    item = {
        "kind": "article",
        "title": f"{MARK} Jeddah port expansion announced",
        "summary": "م توسعة ميناء جدة",
        "content": "body",
        "url": f"https://example.com/{MARK}/sa2",
        "author": "b88-test",
        "language": "en",
        "published_at": datetime.now(timezone.utc),
    }

    class _Fake:
        config = SimpleNamespace(type="rss")

        async def collect(self):
            return [item]

    orig = collector.build_connector
    collector.build_connector = lambda fake: _Fake()
    try:
        summary = client.portal.call(collector.collect_source, seeded["src_id"])
    finally:
        collector.build_connector = orig
    assert summary["status"] == "completed", summary
    assert summary["inserted"] == 1, summary

    async def _fetch():
        async with AsyncSessionLocal() as s:
            return (await s.execute(select(NewsArticle).where(
                NewsArticle.url == item["url"]))).scalar_one()

    art = client.portal.call(_fetch)
    assert art.country_id == seeded["sa_id"]
    assert art.region_class == "arabian_peninsula"


def test_geo_inheritance_backfills_country_and_region(client, seeded):
    from app.core.database import AsyncSessionLocal
    from app.db.models import NewsArticle
    from app.services.geo import normalize_unlocated_articles

    async def _before():
        async with AsyncSessionLocal() as s:
            return (await s.execute(select(NewsArticle).where(
                NewsArticle.id == seeded["art_id"]))).scalar_one()

    before = client.portal.call(_before)
    assert before.country_id is None  # seeded null on purpose

    stats = client.portal.call(normalize_unlocated_articles, 50)
    assert stats["source_country_set"] >= 1, stats

    after = client.portal.call(_before)
    assert after.country_id == seeded["sa_id"]
    assert after.region_class == "arabian_peninsula"


# ---------- news list payload ----------

def test_news_list_defers_content_detail_keeps_it(client, seeded):
    r = client.get("/api/v1/news", headers=seeded["headers"],
                   params={"q": MARK, "size": 5})
    assert r.status_code == 200, r.text[:300]
    items = [i for i in r.json()["items"] if i["title"] and MARK in i["title"]]
    assert items, r.json()
    for i in items:
        assert not (i.get("content") or "").strip(), "list must not carry full content"

    r2 = client.get(f"/api/v1/news/{seeded['art_id']}", headers=seeded["headers"])
    assert r2.status_code == 200, r2.text[:300]
    assert "FULL BODY TEXT" in (r2.json()["article"].get("content") or "")


def test_news_country_filter_uses_inherited_country(client, seeded):
    r = client.get("/api/v1/news", headers=seeded["headers"],
                   params={"country_code": "SA", "q": MARK, "size": 5})
    assert r.status_code == 200, r.text[:300]
    titles = [i["title"] for i in r.json()["items"]]
    assert any(MARK in t for t in titles), titles
