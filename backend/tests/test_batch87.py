"""Batch 87 tests: chat country digest + Arabic folding + WS heartbeat.

Root causes covered:
- «اخبار ايران» matched zero rows (query folded, stored text not) and the
  free-form retrieval scanned title+summary+FULL CONTENT with a COALESCE
  sort — chat timed out / dead-ended with "no results".
- /ws/news had no heartbeat: idle sockets were dropped by proxies every
  few minutes (badge strobing live→disconnected→live) and half-open
  corpses consumed the per-user connection cap.
- The auth gate DB-looked-up the user on every request; pool pressure
  surfaced platform-wide as 503 "Authentication unavailable".
"""

import time
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select

import app.core.ws as wsmod
from app.ai.chat import _GENERIC_TOKENS
from app.ai.platform_assistant import _country_code_in_text, _norm_ar
from app.main import app

MARK = f"b87-{uuid.uuid4().hex[:8]}"


# ---------- pure unit tests (no DB) ----------

def test_norm_ar_folds_hamza_forms():
    assert _norm_ar("إيران") == "ايران"
    assert _norm_ar("أخبار") == "اخبار"
    assert _norm_ar("أمريكا") == "امريكا"
    assert _norm_ar("السعودية") == "السعوديه"


def test_country_alias_detection():
    assert _country_code_in_text(_norm_ar("اخر اخبار ايران")) == "IR"
    assert _country_code_in_text(_norm_ar("ما آخر أخبار أمريكا؟")) == "US"
    assert _country_code_in_text(_norm_ar("latest Yemen news")) == "YE"
    assert _country_code_in_text(_norm_ar("آخر أخبار العالم")) is None
    assert _country_code_in_text(_norm_ar("ما حالة المنصة؟")) is None


def test_generic_tokens_cover_news_words():
    for w in ("اخبار", "اخر", "احدث", "اليوم"):
        assert w in _GENERIC_TOKENS


# ---------- DB-backed fixture (single portal loop, like batch85) ----------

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


def _seeded_ids():
    """Seed country/source/articles through the app's own loop+engine
    (portal), so Arabic titles encode correctly even on odd local DBs."""
    from datetime import datetime, timedelta, timezone

    from app.core.database import AsyncSessionLocal
    from app.db.models import Country, NewsArticle, NewsSource

    async def _seed():
        now = datetime.now(timezone.utc)
        async with AsyncSessionLocal() as s:
            ir = (await s.execute(select(Country).where(Country.code == "IR"))).scalar_one_or_none()
            if ir is None:
                ir = Country(code="IR", name_en="Iran", name_ar="إيران", is_monitored=True)
                s.add(ir)
                await s.flush()
            us = (await s.execute(select(Country).where(Country.code == "US"))).scalar_one_or_none()
            if us is None:
                us = Country(code="US", name_en="United States", name_ar="الولايات المتحدة", is_monitored=True)
                s.add(us)
                await s.flush()
            src = NewsSource(name=f"{MARK} src", type="rss",
                             url=f"https://example.com/{MARK}.xml", country_id=ir.id, is_active=True)
            s.add(src)
            await s.flush()
            s.add_all([
                NewsArticle(source_id=src.id, country_id=ir.id,
                            title="إيران تعلن إطلاق صاروخ باليستي جديد",
                            summary="أعلنت إيران عن تجربة صاروخية ناجحة",
                            url=f"https://example.com/{MARK}/ir1", language="ar",
                            verification_status="unverified",
                            published_at=now - timedelta(hours=1),
                            first_seen_at=now - timedelta(hours=1),
                            fetched_at=now - timedelta(hours=1)),
                NewsArticle(source_id=src.id, country_id=None,
                            title="زلزال بقوة 5 درجات يضرب غرب إيران",
                            summary="ضرب زلزال غرب البلاد",
                            url=f"https://example.com/{MARK}/ir3", language="ar",
                            verification_status="unverified",
                            published_at=now - timedelta(hours=2),
                            first_seen_at=now - timedelta(hours=2),
                            fetched_at=now - timedelta(hours=2)),
                NewsArticle(source_id=src.id, country_id=us.id,
                            title=f"{MARK} Washington policy speech",
                            summary="Policy speech in Washington",
                            url=f"https://example.com/{MARK}/us1", language="en",
                            verification_status="unverified",
                            published_at=now - timedelta(hours=1),
                            first_seen_at=now - timedelta(hours=1),
                            fetched_at=now - timedelta(hours=1)),
            ])
            await s.commit()
            return src.id

    return _seed


@pytest.fixture(scope="module")
def seeded(client):
    from app.core.security import create_access_token, get_password_hash
    from app.db.models import Role, User, UserRoleAssociation

    try:
        src_id = client.portal.call(_seeded_ids())
    except Exception:
        pytest.skip("database unavailable for batch87 seeding")

    s = _sync_session()
    try:
        u = User(email=f"{MARK}-viewer@example.com",
                 hashed_password=get_password_hash("b87-pass-1234"),
                 is_active=True, account_status="active", is_superuser=False)
        s.add(u)
        s.flush()
        role = s.execute(select(Role).where(Role.name == "VIEWER")).scalar_one_or_none()
        if role is None:
            role = Role(name="VIEWER", description="b87 test viewer")
            s.add(role)
            s.flush()
        s.add(UserRoleAssociation(user_id=u.id, role_id=role.id))  # ai:read lives here
        s.commit()
        uid = u.id
    finally:
        s.close()
    token = create_access_token({"sub": str(uid)})
    yield {"src_id": src_id, "user_id": uid,
           "headers": {"Authorization": f"Bearer {token}"}}
    # cleanup (bulk deletes; urls/names are ASCII-marked)
    from app.db.models import NewsArticle, NewsSource
    s = _sync_session()
    try:
        s.execute(delete(NewsArticle).where(NewsArticle.url.like(f"https://example.com/{MARK}/%")))
        s.execute(delete(NewsSource).where(NewsSource.id == src_id))
        s.execute(delete(User).where(User.id == uid))
        s.commit()
    finally:
        s.close()


def _chat(client, headers, msg):
    t0 = time.time()
    r = client.post("/api/v1/ai/chat", headers=headers, json={"message": msg})
    return r, time.time() - t0


# ---------- chat behavior ----------

def test_chat_iran_arabic_fastpath(client, seeded):
    r, dt = _chat(client, seeded["headers"], "اخر اخبار ايران")
    d = r.json()
    assert r.status_code == 200, r.text[:200]
    assert dt < 10, f"chat took {dt:.1f}s"
    assert d.get("note") == "platform_assistant_fastpath", d.get("note")
    assert "صاروخ باليستي" in (d.get("answer") or "")


def test_chat_iran_scan_fallback_country_null(client, seeded):
    r, _dt = _chat(client, seeded["headers"], "ما اخبار ايران")
    d = r.json()
    assert r.status_code == 200
    # country_id=None Arabic article must be found by the normalized scan
    assert "زلزال" in (d.get("answer") or "")


def test_chat_us_alias(client, seeded):
    r, _dt = _chat(client, seeded["headers"], "ما آخر أخبار أمريكا؟")
    d = r.json()
    assert r.status_code == 200
    assert "Washington policy speech" in (d.get("answer") or "")


def test_chat_world_latest_not_dead_end(client, seeded):
    r, _dt = _chat(client, seeded["headers"], "آخر أخبار العالم")
    d = r.json()
    assert r.status_code == 200
    assert d.get("note") == "platform_assistant_fastpath", d.get("note")
    assert len(d.get("answer") or "") > 30


def test_retrieve_evidence_folds_query_tokens(client, seeded):
    from app.ai.chat import retrieve_evidence
    from app.core.database import AsyncSessionLocal

    async def _run():
        async with AsyncSessionLocal() as s:
            return await retrieve_evidence(s, "ايران باليستي")

    ev = client.portal.call(_run)
    titles = " ".join(e.get("title") or "" for e in ev if e.get("kind") == "article")
    assert "صاروخ باليستي" in titles


# ---------- websocket heartbeat ----------

def test_ws_server_pings_and_tolerates_pong(client):
    old = wsmod.WS_PING_SECONDS
    wsmod.WS_PING_SECONDS = 1
    try:
        with client.websocket_connect("/ws/news") as ws:
            m1 = ws.receive_json()
            assert m1.get("type") == "ping"
            ws.send_text("pong")
            m2 = ws.receive_json()
            assert m2.get("type") == "ping"
    finally:
        wsmod.WS_PING_SECONDS = old
