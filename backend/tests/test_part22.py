"""Part 22 tests: account lifecycle (pending approval, username login,
lockout, must-change-password, admin-issued reset tokens, suspension),
auth gate, deterministic threat assessment, news threat filters +
analyst review/bookmarks, and source-status derivation.

All fixtures are uniquely-marked test rows created and removed by the
tests themselves. Run against a migrated+seeded database:
    .venv/bin/python -m pytest tests/test_part22.py -q
"""
import asyncio
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.core.redis_client import get_redis
from app.core.security import create_access_token, get_password_hash
from app.db.models import (Category, Country, NewsArticle, NewsSource, Role,
                           User, UserRoleAssociation)
from app.main import app
from app.services.threat import assess
from app.api.v1.sources import derive_status

client = TestClient(app, raise_server_exceptions=False)
MARK = f"p22test-{uuid.uuid4().hex[:8]}"
PASSWORD = "Password123"


@pytest.fixture(autouse=True)
def _raise_limits(monkeypatch):
    # Rate limiting is covered by Phase 7 tests; here it would only add
    # cross-test interference (the lockout test exercises its own 429).
    monkeypatch.setattr(settings, "rate_limit_login_per_minute", 100000)
    monkeypatch.setattr(settings, "rate_limit_register_per_hour", 100000)
    monkeypatch.setattr(settings, "rate_limit_default_per_minute", 100000)
    monkeypatch.setattr(settings, "rate_limit_expensive_per_minute", 100000)


def _make_user(email: str, username: str | None = None, password: str = PASSWORD,
               **flags) -> int:
    async def run() -> int:
        async with AsyncSessionLocal() as session:
            u = User(email=email, username=username,
                     hashed_password=get_password_hash(password),
                     is_active=flags.get("is_active", True),
                     is_superuser=flags.get("is_superuser", False),
                     account_status=flags.get("account_status", "active"),
                     must_change_password=flags.get("must_change_password", False))
            session.add(u)
            await session.commit()
            await session.refresh(u)
            return u.id
    return asyncio.run(run())


def _delete_user(uid: int) -> None:
    async def run():
        async with AsyncSessionLocal() as session:
            await session.execute(delete(User).where(User.id == uid))
            await session.commit()
        try:
            await (await get_redis()).delete(f"login_fail:{uid}")
        except Exception:
            pass
    asyncio.run(run())


def _make_role_user(email: str, role_name: str, username: str | None = None) -> int:
    uid = _make_user(email, username=username)

    async def run():
        async with AsyncSessionLocal() as session:
            role = (await session.execute(select(Role).where(
                Role.name == role_name))).scalar_one_or_none()
            if role is None:
                role = Role(name=role_name)
                session.add(role)
                await session.flush()
            session.add(UserRoleAssociation(user_id=uid, role_id=role.id))
            await session.commit()
    asyncio.run(run())
    return uid


def _make_admin() -> int:
    return _make_user(f"{MARK}-admin@example.com", username=f"{MARK}admin",
                      is_superuser=True)


def _auth(uid: int) -> dict:
    return {"Authorization": f"Bearer {create_access_token({'sub': str(uid)})}"}


def _login(identifier: str, password: str):
    return client.post("/api/v1/auth/login",
                       json={"login_id": identifier, "password": password})


# ---------------- gate + lifecycle ----------------

def test_anonymous_reads_require_auth_health_open():
    assert client.get("/api/v1/health").status_code == 200
    assert client.get("/api/v1/news").status_code == 401
    assert client.get("/api/v1/stats/dashboard").status_code == 401
    assert client.get("/api/v1/sources").status_code == 401


def test_register_pending_admin_approve_login_identifiers():
    email = f"{MARK}-pending@example.com"
    username = f"{MARK}user"
    admin_id = _make_admin()
    user_id = None
    try:
        r = client.post("/api/v1/auth/register", json={
            "email": email, "username": username,
            "password": PASSWORD, "full_name": "Pending User"})
        assert r.status_code == 201, r.text
        user_id = r.json()["id"]
        assert r.json()["account_status"] == "pending"
        assert r.json()["is_active"] is False

        # pending accounts cannot log in (either identifier)
        assert _login(username, PASSWORD).status_code == 403
        assert _login(email, PASSWORD).status_code == 403

        # admin sees the pending account and approves it
        r = client.get("/api/v1/auth/users", headers=_auth(admin_id),
                       params={"q": email})
        assert r.status_code == 200, r.text
        assert any(u["id"] == user_id and u["account_status"] == "pending"
                   for u in r.json()["items"])
        r = client.patch(f"/api/v1/auth/users/{user_id}", headers=_auth(admin_id),
                         json={"account_status": "active"})
        assert r.status_code == 200, r.text
        assert r.json()["account_status"] == "active"

        # login by username AND by (legacy) email field
        r = _login(username, PASSWORD)
        assert r.status_code == 200, r.text
        assert r.json()["account_status"] == "active"
        r = client.post("/api/v1/auth/login",
                        json={"email": email, "password": PASSWORD})
        assert r.status_code == 200, r.text

        me = client.get("/api/v1/auth/me", headers=_auth(user_id))
        assert me.status_code == 200
        assert me.json()["username"] == username
        assert "VIEWER" in me.json()["roles"]
    finally:
        if user_id:
            _delete_user(user_id)
        _delete_user(admin_id)


def test_register_password_policy():
    r = client.post("/api/v1/auth/register", json={
        "email": f"{MARK}-weak@example.com", "password": "short1"})
    assert r.status_code == 422
    r = client.post("/api/v1/auth/register", json={
        "email": f"{MARK}-weak2@example.com", "password": "onlyletterslong"})
    assert r.status_code == 422


def test_login_lockout_after_threshold():
    email = f"{MARK}-lock@example.com"
    uid = _make_user(email)
    try:
        statuses = [_login(email, "WrongPass999").status_code for _ in range(10)]
        assert statuses == [401] * 10, statuses
        assert _login(email, PASSWORD).status_code == 429
    finally:
        _delete_user(uid)


def test_must_change_password_gate_and_flow():
    uid = _make_user(f"{MARK}-mustchange@example.com", must_change_password=True)
    try:
        h = _auth(uid)
        r = client.get("/api/v1/news", headers=h)
        assert r.status_code == 403
        assert r.json().get("code") == "password_change_required"
        me = client.get("/api/v1/auth/me", headers=h)
        assert me.status_code == 200 and me.json()["must_change_password"] is True

        r = client.post("/api/v1/auth/change-password", headers=h, json={
            "current_password": "not-the-password", "new_password": "BrandNew123"})
        assert r.status_code == 401
        r = client.post("/api/v1/auth/change-password", headers=h, json={
            "current_password": PASSWORD, "new_password": "BrandNew123"})
        assert r.status_code == 200, r.text
        assert client.get("/api/v1/news", headers=h).status_code == 200
    finally:
        _delete_user(uid)


def test_admin_issued_password_reset_flow():
    email = f"{MARK}-reset@example.com"
    uid = _make_user(email)
    admin_id = _make_admin()
    try:
        r = client.post(f"/api/v1/auth/users/{uid}/password-reset-token",
                        headers=_auth(admin_id))
        assert r.status_code == 200, r.text
        token = r.json()["token"]
        assert r.json()["expires_in_minutes"] == 30

        bad = client.post("/api/v1/auth/password-reset/confirm", json={
            "token": "bogus-token", "new_password": "ResetPass123"})
        assert bad.status_code == 401

        ok = client.post("/api/v1/auth/password-reset/confirm", json={
            "token": token, "new_password": "ResetPass123"})
        assert ok.status_code == 200, ok.text
        assert _login(email, "ResetPass123").status_code == 200
        assert _login(email, PASSWORD).status_code == 401
    finally:
        _delete_user(uid)
        _delete_user(admin_id)


def test_suspended_account_loses_access_immediately():
    email = f"{MARK}-suspend@example.com"
    uid = _make_user(email)
    admin_id = _make_admin()
    try:
        assert client.get("/api/v1/news", headers=_auth(uid)).status_code == 200
        r = client.patch(f"/api/v1/auth/users/{uid}", headers=_auth(admin_id),
                         json={"account_status": "suspended"})
        assert r.status_code == 200, r.text
        # outstanding access token is rejected by the gate
        assert client.get("/api/v1/news", headers=_auth(uid)).status_code == 403
        assert _login(email, PASSWORD).status_code == 403
    finally:
        _delete_user(uid)
        _delete_user(admin_id)


# ---------------- deterministic threat assessment (pure) ----------------

def test_threat_assessment_deterministic_and_yemen_rule():
    calm = assess(title="Yemen football team wins local match",
                  category_slug="sports", country_code="YE")
    assert calm["region_class"] == "yemen"
    assert calm["threat_score"] == 5  # default category base only; Yemen alone adds nothing
    assert not any(f["key"] == "yemen_severity_context"
                   for f in calm["factors"]["factor_points"])

    severe = assess(title="Missile strike kills civilians near airport in Yemen",
                    category_slug="military", country_code="YE",
                    verification_status="verified")
    repeat = assess(title="Missile strike kills civilians near airport in Yemen",
                    category_slug="military", country_code="YE",
                    verification_status="verified")
    assert severe["threat_score"] == repeat["threat_score"]
    assert severe["threat_level"] == repeat["threat_level"]
    assert severe["threat_score"] > calm["threat_score"]
    assert any(f["key"] == "yemen_severity_context"
               for f in severe["factors"]["factor_points"])

    disputed = assess(title="Missile strike kills civilians near airport in Yemen",
                      category_slug="military", country_code="YE",
                      verification_status="disputed")
    # verification changes confidence, never the threat score
    assert disputed["threat_score"] == severe["threat_score"]
    assert disputed["factors"]["confidence"] < severe["factors"]["confidence"]


def test_source_status_derivation():
    now = datetime.now(timezone.utc)

    def src(**kw):
        base = dict(name="t", type="rss", url="https://example.com/f.xml",
                    is_active=True)
        base.update(kw)
        return NewsSource(**base)

    assert derive_status(src(is_active=False)) == "disabled"
    assert derive_status(src(last_error="HTTP 401 Unauthorized")) == "auth_required"
    assert derive_status(src(last_error="HTTP 429 Too Many Requests")) == "rate_limited"
    assert derive_status(src(consecutive_failures=3)) == "failed"
    assert derive_status(src(consecutive_failures=1, last_success_at=now)) == "degraded"
    assert derive_status(src(consecutive_failures=0, sync_status="ok",
                             last_success_at=now)) == "healthy"
    assert derive_status(src(consecutive_failures=0, last_success_at=now)) == "connected"
    assert derive_status(src()) == "untested"


# ---------------- news threat / review / bookmarks (DB fixtures) ----------------

def _make_article_fixture():
    async def run():
        async with AsyncSessionLocal() as session:
            country = (await session.execute(select(Country).where(
                Country.code == "YE"))).scalar_one()
            category = Category(name="Military", slug=f"{MARK}-military")
            session.add(category)
            source = NewsSource(name=f"{MARK} source", type="rss",
                                url=f"https://example.com/{MARK}.xml")
            session.add(source)
            await session.flush()
            now = datetime.now(timezone.utc)
            title = f"{MARK} missile strike kills civilians near airport"
            result = assess(title=title, content="Explosion at the airport area.",
                            category_slug=category.slug, category_name=category.name,
                            country_code=country.code, country_region=country.region,
                            verification_status="unverified")
            article = NewsArticle(
                source_id=source.id, country_id=country.id, category_id=category.id,
                title=title, summary="Missile strike reported.",
                content="Explosion at the airport area.",
                url=f"https://example.com/{MARK}/a1", language="en",
                verification_status="unverified",
                published_at=now - timedelta(hours=2),
                published_at_source="feed",
                first_seen_at=now, fetched_at=now,
                threat_score=result["threat_score"], threat_level=result["threat_level"],
                importance_score=result["importance_score"],
                threat_factors=result["factors"], region_class=result["region_class"],
            )
            session.add(article)
            await session.commit()
            return article.id, result["threat_score"], result["threat_level"]
    return asyncio.run(run())


def _delete_article_fixture(article_id: int) -> None:
    async def run():
        async with AsyncSessionLocal() as session:
            await session.execute(delete(NewsArticle).where(
                NewsArticle.id == article_id))
            await session.execute(delete(NewsSource).where(
                NewsSource.name == f"{MARK} source"))
            await session.execute(delete(Category).where(
                Category.slug == f"{MARK}-military"))
            await session.commit()
    asyncio.run(run())


def test_news_threat_filter_review_and_bookmarks():
    article_id, auto_score, _auto_level = _make_article_fixture()
    analyst_id = _make_role_user(f"{MARK}-analyst@example.com", "ANALYST")  # explicit role (no legacy fallback)
    viewer_id = _make_role_user(f"{MARK}-viewer@example.com", "VIEWER")
    try:
        # honest collection delay preserved (2h) and filters apply
        r = client.get("/api/v1/news", headers=_auth(analyst_id),
                       params={"q": MARK, "size": 5})
        assert r.status_code == 200, r.text
        item = next(i for i in r.json()["items"] if i["id"] == article_id)
        assert item["collection_delay_seconds"] == 7200
        assert item["threat_score"] == auto_score
        assert item["threat_manual"] is False
        assert item["region_class"] == "yemen"

        r = client.get("/api/v1/news", headers=_auth(analyst_id),
                       params={"q": MARK, "min_threat_score": auto_score,
                               "region_class": "yemen"})
        assert any(i["id"] == article_id for i in r.json()["items"])
        r = client.get("/api/v1/news", headers=_auth(analyst_id),
                       params={"q": MARK, "has_geo": "true"})
        assert all(i["id"] != article_id for i in r.json()["items"])

        # viewer cannot review; analyst override wins and is audited
        r = client.patch(f"/api/v1/news/{article_id}/verification",
                         headers=_auth(viewer_id),
                         json={"verification_status": "verified"})
        assert r.status_code == 403
        r = client.patch(f"/api/v1/news/{article_id}/verification",
                         headers=_auth(analyst_id),
                         json={"verification_status": "maybe"})
        assert r.status_code == 422
        r = client.patch(f"/api/v1/news/{article_id}/verification",
                         headers=_auth(analyst_id),
                         json={"verification_status": "verified",
                               "manual_threat_score": 91})
        assert r.status_code == 200, r.text
        assert r.json()["threat_score"] == 91
        assert r.json()["threat_level"] == "CRITICAL"
        assert r.json()["threat_manual"] is True
        assert r.json()["verification_status"] == "verified"

        # effective-level filter sees the manual override
        r = client.get("/api/v1/news", headers=_auth(analyst_id),
                       params={"q": MARK, "threat_level": "CRITICAL"})
        assert any(i["id"] == article_id for i in r.json()["items"])

        # clearing the override restores the deterministic assessment
        r = client.patch(f"/api/v1/news/{article_id}/verification",
                         headers=_auth(analyst_id),
                         json={"clear_manual_threat": True})
        assert r.status_code == 200, r.text
        assert r.json()["threat_manual"] is False
        assert r.json()["threat_score"] == auto_score

        # bookmarks are per-user
        r = client.post(f"/api/v1/news/{article_id}/bookmark", headers=_auth(viewer_id))
        assert r.status_code == 200 and r.json()["bookmarked"] is True
        r = client.get("/api/v1/news", headers=_auth(viewer_id), params={"q": MARK})
        item = next(i for i in r.json()["items"] if i["id"] == article_id)
        assert item["bookmarked"] is True
        r = client.get("/api/v1/news/bookmarks", headers=_auth(viewer_id))
        assert any(i["id"] == article_id for i in r.json()["items"])
        r = client.delete(f"/api/v1/news/{article_id}/bookmark", headers=_auth(viewer_id))
        assert r.status_code == 200 and r.json()["bookmarked"] is False
    finally:
        _delete_article_fixture(article_id)
        _delete_user(analyst_id)
        _delete_user(viewer_id)


def test_migration_head_is_p22():
    import pathlib
    import re
    versions = pathlib.Path(__file__).parent.parent / "alembic" / "versions"
    heads, downs = set(), set()
    for f in versions.glob("*.py"):
        text = f.read_text()
        m = re.search(r'^revision: str = "([^"]+)"', text, re.M)
        # down_revision may be a single id or a tuple (merge migrations)
        d = re.search(r'^down_revision[^=]*= (.+)$', text, re.M)
        if m:
            heads.add(m.group(1))
        if d:
            downs.update(re.findall(r'"([^"]+)"', d.group(1)))
    assert heads - downs == {"p43camts001"}, heads - downs


def test_temporal_window_parser():
    from app.ai.chat import parse_temporal_window

    assert parse_temporal_window("last 6 hours Yemen") == {"hours": 6, "yemen": True, "label": "last_6h"}
    assert parse_temporal_window("آخر ٣ ساعات")["hours"] == 3
    assert parse_temporal_window("آخر ساعة")["hours"] == 1
    today = parse_temporal_window("اليوم في اليمن")
    assert today["hours"] is not None and today["yemen"] is True and today["label"] == "today"
    assert parse_temporal_window("what happened in Baghdad")["hours"] is None
    assert parse_temporal_window("last 1h")["hours"] == 1


def test_report_xlsx_is_real_workbook_and_sanitized():
    import io
    import zipfile

    from app.services.reports import report_to_xlsx

    payload = {
        "summary": {"articles_total": 2},
        "table_rows": [{"section": "article", "label": "=2+2", "value": 1, "reference_url": "https://x/1"}],
        "recent_articles": [],
        "title_en": "R", "title_ar": "ت", "generated_at": "g",
        "period": {"start": "a", "end": "b"},
    }
    blob = report_to_xlsx(payload)
    assert blob[:2] == b"PK"
    zf = zipfile.ZipFile(io.BytesIO(blob))
    assert "xl/workbook.xml" in zf.namelist()
    data_xml = zf.read("xl/worksheets/sheet2.xml").decode()
    assert "'=2+2" in data_xml


def test_threat_escalation_alert_matching():
    from app.services.alerts import match_article

    class Rule:
        keywords = []
        channels = ["threat_escalation"]
        breaking_only = False
        country_ids = []
        cities = []
        category_ids = []
        source_ids = []
        entity_names = []

    class Article:
        title = "t"
        summary = ""
        content = ""
        is_breaking = False
        country_id = None
        category_id = None
        source_id = None
        manual_threat_score = None
        manual_threat_level = None
        threat_score = 90
        threat_level = "CRITICAL"

    assert match_article(Rule(), Article(), [], None, None) == ["threat_level:CRITICAL"]

    class Low(Article):
        threat_score = 10
        threat_level = "LOW"

    assert match_article(Rule(), Low(), [], None, None) == []
