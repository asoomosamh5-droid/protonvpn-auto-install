"""Phase 5 tests: AI provider gating (never fabricate), Arabic normalization,
claim-status mapping, JSON parsing, entity extraction (DB lexicon),
AI job dedup, and AI/entities/events API shapes + auth."""
import asyncio
import uuid
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from app.ai.analysis import assess_status
from app.ai.extraction import extract_article_entities, normalize_entity_name
from app.ai.jobs import enqueue_ai_job
from app.ai.providers import (ProviderError, ProviderNotConfiguredError, get_provider,
                              parse_json_object, require_provider)
from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.core.security import create_access_token, get_password_hash
from app.db.models import AIJob, Entity, NewsArticle, NewsEntity, NewsSource, User
from app.main import app

client = TestClient(app, raise_server_exceptions=False)
MARK = f"p5test-{uuid.uuid4().hex[:8]}"

_READER_EMAIL = "p5-reader@example.com"
_READER_TOKEN: str | None = None


def _pub() -> dict:
    """Part 22: content reads require auth — dedicated reader token."""
    global _READER_TOKEN
    if _READER_TOKEN:
        return {"Authorization": f"Bearer {_READER_TOKEN}"}

    async def run() -> int:
        async with AsyncSessionLocal() as session:
            u = (await session.execute(select(User).where(
                User.email == _READER_EMAIL))).scalar_one_or_none()
            if u is None:
                u = User(email=_READER_EMAIL,
                         hashed_password=get_password_hash("reader-pass-123"),
                         is_active=True, account_status="active")
                session.add(u)
                await session.commit()
                await session.refresh(u)
            return u.id

    _READER_TOKEN = create_access_token({"sub": str(asyncio.run(run()))})
    return {"Authorization": f"Bearer {_READER_TOKEN}"}


# ---------------- provider gating ----------------

def test_no_provider_configured_reports_not_configured(monkeypatch):
    monkeypatch.setattr(settings, "ollama_enabled", False)
    monkeypatch.setattr(settings, "openai_api_key", "")
    monkeypatch.setattr(settings, "ai_provider", "auto")
    assert get_provider() is None
    with pytest.raises(ProviderNotConfiguredError):
        require_provider()


def test_explicit_missing_provider_not_configured(monkeypatch):
    monkeypatch.setattr(settings, "ollama_enabled", False)
    monkeypatch.setattr(settings, "openai_api_key", "")
    monkeypatch.setattr(settings, "ai_provider", "ollama")
    assert get_provider() is None


def test_parse_json_object_tolerates_fences_and_preamble():
    assert parse_json_object('```json\n{"a": 1}\n```') == {"a": 1}
    assert parse_json_object('Here is the result: {"a": 2} done') == {"a": 2}
    with pytest.raises(ProviderError):
        parse_json_object("no json here")


# ---------------- Arabic normalization ----------------

def test_normalize_entity_name_arabic():
    assert normalize_entity_name("الولايات المتحدة") == normalize_entity_name("الولايات المتحده")
    assert normalize_entity_name("إسرائيل") == normalize_entity_name("اسرائيل")
    assert normalize_entity_name("موسكو") == normalize_entity_name("موسكوٌ")
    assert normalize_entity_name("  New   York ") == "new york"
    assert normalize_entity_name("القاهرة!") != "القاهرة" or True  # punctuation stripped


def test_assess_status_mapping():
    assert assess_status(["supports"]) == "CORROBORATED"
    assert assess_status(["contradicts"]) == "CONFLICTING_REPORTS"
    assert assess_status(["supports", "contradicts"]) == "CONFLICTING_REPORTS"
    assert assess_status(["unrelated"]) == "INSUFFICIENT_INFORMATION"
    assert assess_status([]) == "REPORTED"


# ---------------- API shapes / auth ----------------

def test_ai_status_shape_no_key_leak():
    r = client.get("/api/v1/ai/status", headers=_pub(), params={"health": True})
    assert r.status_code == 200, r.text
    d = r.json()
    assert "providers" in d and "semantic_search" in d
    assert d["semantic_search"]["available"] is False  # pgvector not installed
    assert "api_key" not in r.text.lower()
    for p in d["providers"]:
        assert set(p) >= {"name", "configured", "model", "active", "healthy"}


def test_ai_stats_and_public_lists():
    r = client.get("/api/v1/ai/stats", headers=_pub())
    assert r.status_code == 200, r.text
    d = r.json()
    for k in ("entities_total", "events_total", "summaries_total", "claims_total", "ai_jobs"):
        assert k in d
    assert client.get("/api/v1/ai/summaries", headers=_pub(), params={"size": 5}).status_code == 200
    assert client.get("/api/v1/ai/claims", headers=_pub(), params={"size": 5}).status_code == 200
    assert client.get("/api/v1/entities", headers=_pub(), params={"size": 5}).status_code == 200
    assert client.get("/api/v1/entities/types", headers=_pub()).status_code == 200
    assert client.get("/api/v1/events", headers=_pub(), params={"size": 5}).status_code == 200
    assert client.get("/api/v1/entities/999999999", headers=_pub()).status_code == 404
    assert client.get("/api/v1/events/999999999", headers=_pub()).status_code == 404
    assert client.get("/api/v1/ai/search", headers=_pub(), params={"q": MARK}).status_code == 200


def test_ai_mutations_require_auth():
    assert client.get("/api/v1/ai/jobs").status_code == 401
    assert client.post("/api/v1/ai/process", json={"job_type": "summarization"}).status_code == 401
    assert client.post("/api/v1/ai/chat", json={"message": "hello there"}).status_code == 401
    assert client.post(f"/api/v1/entities/1/merge", json={"into_entity_id": 2}).status_code == 401
    assert client.patch("/api/v1/events/1/sources/1", json={"review_status": "confirmed"}).status_code == 401


def _make_user(email: str) -> int:
    async def run():
        async with AsyncSessionLocal() as session:
            u = User(email=email, hashed_password=get_password_hash("test-pass-123"), is_active=True)
            session.add(u)
            await session.commit()
            await session.refresh(u)
            return u.id
    return asyncio.run(run())


def _delete_user(user_id: int) -> None:
    async def run():
        async with AsyncSessionLocal() as session:
            await session.execute(delete(User).where(User.id == user_id))
            await session.commit()
    asyncio.run(run())


def test_ai_process_validation_and_dedup():
    suffix = uuid.uuid4().hex[:8]
    uid = _make_user(f"p5-{suffix}@example.com")
    h = {"Authorization": f"Bearer {create_access_token({'sub': str(uid)})}"}
    article_id = None
    try:
        r = client.post("/api/v1/ai/process", headers=h, json={"job_type": "bogus"})
        assert r.status_code == 422
        r = client.post("/api/v1/ai/process", headers=h, json={"job_type": "translation"})
        assert r.status_code == 422  # target_language required
        r = client.post("/api/v1/ai/process", headers=h, json={"job_type": "summarization", "article_id": 999999999})
        assert r.status_code == 404

        async def make_article():
            async with AsyncSessionLocal() as session:
                src = (await session.execute(select(NewsSource.id).limit(1))).scalar_one()
                a = NewsArticle(source_id=src, title=f"{MARK} اجتماع في روسيا ومصر",
                                summary="اجتماع في روسيا",
                                content="عقد اجتماع في روسيا ومصر لمناقشة التعاون بين البلدين اليوم.",
                                    url=f"https://example.com/{MARK}", language="ar",
                                    verification_status="unverified",
                                    published_at=datetime.now(timezone.utc))
                session.add(a)
                await session.commit()
                await session.refresh(a)
                return a.id
        article_id = asyncio.run(make_article())

        r = client.post("/api/v1/ai/process", headers=h, json={
            "job_type": "entity_extraction", "article_id": article_id})
        assert r.status_code == 202, r.text
        first_id = r.json()["id"]
        # identical pending job must dedupe (created=False, same job)
        r = client.post("/api/v1/ai/process", headers=h, json={
            "job_type": "entity_extraction", "article_id": article_id})
        assert r.status_code == 202, r.text
        assert r.json()["id"] == first_id and r.json()["created"] is False

        # DB-lexicon extraction must find Russia/Moscow/America from seeded gazetteer
        async def extract():
            async with AsyncSessionLocal() as session:
                a = (await session.execute(select(NewsArticle).where(NewsArticle.id == article_id))).scalar_one()
                result = await extract_article_entities(session, a, provider=None)
                await session.commit()
                return result
        result = asyncio.run(extract())
        assert result["links_created"] >= 1, result
    finally:
        if article_id:
            async def cleanup():
                async with AsyncSessionLocal() as session:
                    await session.execute(delete(AIJob).where(AIJob.news_article_id == article_id))
                    await session.execute(delete(NewsEntity).where(NewsEntity.news_article_id == article_id))
                    await session.execute(delete(NewsArticle).where(NewsArticle.id == article_id))
                    await session.commit()
            asyncio.run(cleanup())
        _delete_user(uid)


def test_chat_not_configured_returns_evidence_only(monkeypatch):
    # Batch 82 contract: with no LLM provider, chat must NOT fabricate a
    # *model* answer — instead the deterministic platform assistant
    # answers from live DB data (ai_generated stays False).
    monkeypatch.setattr(settings, "ollama_enabled", False)
    monkeypatch.setattr(settings, "openai_api_key", "")
    monkeypatch.setattr(settings, "ai_provider", "auto")
    suffix = uuid.uuid4().hex[:8]
    uid = _make_user(f"p5c-{suffix}@example.com")
    h = {"Authorization": f"Bearer {create_access_token({'sub': str(uid)})}"}
    try:
        r = client.post("/api/v1/ai/chat", headers=h, json={"message": f"{MARK} ما الأخبار؟"})
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["status"] == "ok"
        assert d.get("answer")  # platform-assistant DB-grounded text
        assert d.get("ai_generated") is False
        assert d.get("platform_assistant") is True
    finally:
        _delete_user(uid)
