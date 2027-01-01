"""Batch 82 tests: deterministic platform-aware chat assistant.

DB-free by design: _counts/_recent are monkeypatched with fixed live
values, so branch logic (greeting / counts / page guides / Yemen /
breaking / evidence fallback) is verified without a database. One
integration test exercises the real /ai/chat endpoint when a database
is reachable and skips cleanly otherwise.
"""

import asyncio
import uuid

import pytest

from app.ai import platform_assistant as pa


class _FakeSession:
    pass


@pytest.fixture
def fake_counts(monkeypatch):
    async def _counts(session):
        return {"total": 5528, "active": 5000,
                "by_type": {"rss": 4000, "telegram_web": 300, "youtube_rss": 200,
                            "json": 2, "gdelt": 50},
                "articles_24h": 1234, "yemen_24h": 77, "cameras": 42}
    monkeypatch.setattr(pa, "_counts", _counts)


@pytest.fixture
def fake_recent(monkeypatch):
    async def _recent(session, *, yemen=False, breaking_first=False, limit=5):
        titles = ["خبر يمني أول", "خبر يمني ثان"] if yemen else ["خبر عاجل أول"]
        cites = [{"kind": "article", "title": t, "snippet": "", "url": ""}
                 for t in titles]
        return titles, cites
    monkeypatch.setattr(pa, "_recent", _recent)


def _run(coro):
    return asyncio.new_event_loop().run_until_complete(coro)


def test_greeting_lists_capabilities(fake_counts, fake_recent):
    text, cites, handled = _run(pa.answer(_FakeSession(), "مرحبا", []))
    assert handled is True
    assert "اليمن" in text


def test_sources_count_from_db(fake_counts, fake_recent):
    text, cites, handled = _run(pa.answer(_FakeSession(), "كم مصدر أخبار لدى المنصة؟", []))
    assert handled is True
    assert "5528" in text or "5,528" in text or "٥٥٢٨" in text or "5528" in text.replace(",", "")
    assert "RSS" in text


def test_json_page_guide(fake_counts, fake_recent):
    text, cites, handled = _run(
        pa.answer(_FakeSession(), "كيف أستخدم صفحة مصادر JSON؟", []))
    assert handled is True
    assert "JSON" in text


def test_yemen_briefing(fake_counts, fake_recent):
    text, cites, handled = _run(pa.answer(_FakeSession(), "ما آخر أخبار اليمن؟", []))
    assert handled is True
    assert "خبر يمني أول" in text
    assert cites and cites[0]["kind"] == "article"


def test_breaking_briefing(fake_counts, fake_recent):
    text, cites, handled = _run(pa.answer(_FakeSession(), "ما آخر الأخبار العاجلة؟", []))
    assert handled is True
    assert "خبر عاجل أول" in text


def test_status_includes_llm_hint_when_unconfigured(fake_counts, fake_recent):
    text, cites, handled = _run(
        pa.answer(_FakeSession(), "ما حالة المنصة؟", [], llm_configured=False))
    assert handled is True
    assert "OPENAI_API_KEY" in text  # honest upgrade hint, no fabrication
    text2, _, _ = _run(
        pa.answer(_FakeSession(), "ما حالة المنصة؟", [], llm_configured=True))
    assert "OPENAI_API_KEY" not in text2


def test_unknown_question_suggestions_not_handled(fake_counts, fake_recent):
    text, cites, handled = _run(
        pa.answer(_FakeSession(), "xyzzy blorp quux", []))
    assert handled is False
    assert text  # helpful suggestions, marked unhandled for the API layer


def test_evidence_fallback(fake_counts, fake_recent):
    ev = [{"kind": "article", "title": "عنوان مسترجع", "snippet": "ملخص ما"}]
    text, cites, handled = _run(pa.answer(_FakeSession(), "موضوع غامض تماماً", ev))
    assert handled is True
    assert "عنوان مسترجع" in text


def test_context_text_uses_counts(fake_counts):
    ctx = _run(pa.context_text(_FakeSession()))
    assert "5528" in ctx or "5,528" in ctx.replace(",", "") or "5000" in ctx


@pytest.fixture(scope="module")
def db_client():
    """Single-loop client (like uvicorn) with boot seeds/scheduler
    neutered — a bare TestClient spawns a fresh event loop per
    request, stranding pooled asyncpg connections (harness artifact
    that 503s the auth gate intermittently). Skips without a DB."""
    from fastapi.testclient import TestClient

    from app.main import app

    import argus_import
    import seed_sources
    import app.services.scheduler as scheduler_mod
    from app.core.config import settings as _settings

    try:
        from sqlalchemy import create_engine

        eng = create_engine(_settings.sync_database_url)
        with eng.connect():
            pass
        eng.dispose()
    except Exception:
        pytest.skip("no reachable test database in this environment")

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


def test_chat_endpoint_integration_if_db_available(db_client, monkeypatch):
    """Real endpoint check against a reachable Postgres."""
    from app.core.config import settings
    from app.core.security import create_access_token, get_password_hash
    from sqlalchemy import delete

    from app.db.models import User

    monkeypatch.setattr(settings, "ollama_enabled", False)
    monkeypatch.setattr(settings, "openai_api_key", "")
    monkeypatch.setattr(settings, "ai_provider", "auto")

    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    eng = create_engine(settings.sync_database_url)
    Session = sessionmaker(bind=eng)
    email = f"b82-{uuid.uuid4().hex[:8]}@example.com"
    s = Session()
    try:
        u = User(email=email, hashed_password=get_password_hash("b82-pass-123"),
                 is_active=True, account_status="active", is_superuser=True)
        s.add(u)
        s.commit()
        uid = u.id
    finally:
        s.close()
    try:
        h = {"Authorization": f"Bearer {create_access_token({'sub': str(uid)})}"}
        r = db_client.post("/api/v1/ai/chat", headers=h,
                           json={"message": "كم مصدر أخبار لدى المنصة؟"})
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["status"] == "ok"
        assert d.get("platform_assistant") is True
        assert d.get("ai_generated") is False
        assert d.get("answer")
    finally:
        s = Session()
        try:
            s.execute(delete(User).where(User.id == uid))
            s.commit()
        finally:
            s.close()
            eng.dispose()
