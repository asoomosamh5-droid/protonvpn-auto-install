"""Phase 7 tests: SSRF validation, CSV formula injection, rate limiting,
production startup validation, WS hub caps/eviction, refresh auditing,
and the Phase 7 index migration head."""
import asyncio
import csv
import io
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from app.core.config import settings, validate_runtime_settings
from app.core.database import AsyncSessionLocal
from app.core.rate_limit import _hit_memory, _mem, categorize
from app.core.security import create_access_token, create_refresh_token, get_password_hash
from app.core.url_security import validate_public_fetch_url
from app.core.ws import MAX_CONNECTIONS_PER_USER, NewsHub
from app.db.models import AuditLog, NewsSource, User
from app.main import app
from app.services.reports import _csv_safe_cell, report_to_csv

client = TestClient(app, raise_server_exceptions=False)
MARK = f"p7test-{uuid.uuid4().hex[:8]}"


# ---------------- SSRF validator ----------------

@pytest.mark.parametrize("url", [
    "http://127.0.0.1/feed.xml",
    "http://10.0.0.5/feed.xml",
    "http://192.168.1.20/feed.xml",
    "http://172.16.0.1/feed.xml",
    "http://169.254.169.254/latest/meta-data/",
    "http://[::1]/feed.xml",
    "http://0.0.0.0/feed.xml",
    "file:///etc/passwd",
    "ftp://example.com/feed.xml",
    "https://user:secret@example.com/feed.xml",
    "http://",
    "",
])
def test_ssrf_rejects_private_and_bad_schemes(url):
    async def run():
        with pytest.raises(ValueError):
            await validate_public_fetch_url(url, allow_private=False)
    asyncio.run(run())


def test_ssrf_allows_public_ip_literal():
    async def run():
        assert await validate_public_fetch_url("https://8.8.8.8/feed.xml", allow_private=False)
    asyncio.run(run())


def test_ssrf_allow_private_opt_in():
    async def run():
        assert await validate_public_fetch_url("http://127.0.0.1/feed.xml", allow_private=True)
    asyncio.run(run())


def test_ssrf_rejects_localhost_name():
    async def run():
        with pytest.raises(ValueError):
            await validate_public_fetch_url("http://localhost/feed.xml", allow_private=False)
    asyncio.run(run())


# ---------------- CSV formula injection ----------------

@pytest.mark.parametrize("evil", ["=2+5", "+cmd", "-2+3", "@SUM(1+1)", " |calc", "%2+5", "\t=cmd", "  =cmd"])
def test_csv_injection_neutralized(evil):
    out = _csv_safe_cell(evil)
    assert isinstance(out, str) and out.startswith("'")
    assert out[1:] == evil


@pytest.mark.parametrize("safe", ["العراق بغداد", "normal,title", "", "https://example.com/a?b=1"])
def test_csv_safe_cells_unchanged(safe):
    assert _csv_safe_cell(safe) == safe


def test_csv_numeric_cells_unchanged_and_export_sanitized():
    assert _csv_safe_cell(-5) == -5
    assert _csv_safe_cell(3.14) == 3.14
    payload = {"table_rows": [
        {"section": "article", "label": "=HYPERLINK(\"http://evil\")", "value": "", "reference_url": ""},
        {"section": "article", "label": "خبر عادي", "value": 2, "reference_url": "https://x.test/a"},
    ]}
    raw = report_to_csv(payload)
    rows = list(csv.reader(io.StringIO(raw.decode("utf-8-sig"))))
    assert rows[1][1].startswith("'=")
    assert rows[2][1] == "خبر عادي" and rows[2][2] == "2"


# ---------------- rate limiting ----------------

def test_rate_limit_categories():
    assert categorize("GET", "/api/v1/health") is None
    assert categorize("OPTIONS", "/api/v1/news") is None
    assert categorize("POST", "/api/v1/auth/login")[0] == "login"
    assert categorize("POST", "/api/v1/auth/register")[0] == "register"
    assert categorize("POST", "/api/v1/sources/3/collect")[0] == "expensive"
    assert categorize("POST", "/api/v1/ai/chat")[0] == "expensive"
    assert categorize("GET", "/api/v1/reports/1/export/csv")[0] == "expensive"
    assert categorize("GET", "/api/v1/news")[0] == "default"


def test_rate_limit_memory_window():
    _mem.clear()
    key = f"rl:test:{MARK}"
    assert _hit_memory(key, 2, 60) == 1
    assert _hit_memory(key, 2, 60) == 2
    assert _hit_memory(key, 2, 60) == 3
    _mem.clear()


# ---------------- production startup validation ----------------

def test_production_validation_fails_closed(monkeypatch):
    monkeypatch.setattr(settings, "environment", "production")
    monkeypatch.setattr(settings, "secret_key", "dev-secret-change-me-in-production")
    monkeypatch.setattr(settings, "postgres_password", "postgres")
    monkeypatch.setattr(settings, "debug", True)
    with pytest.raises(RuntimeError) as exc:
        validate_runtime_settings()
    msg = str(exc.value)
    assert "SECRET_KEY" in msg and "POSTGRES_PASSWORD" in msg and "DEBUG" in msg


def test_production_validation_passes_with_strong_settings(monkeypatch):
    monkeypatch.setattr(settings, "environment", "production")
    monkeypatch.setattr(settings, "secret_key", "x" * 48)
    monkeypatch.setattr(settings, "postgres_password", "a-real-random-password-123")
    monkeypatch.setattr(settings, "debug", False)
    monkeypatch.setattr(settings, "backend_cors_origins", ["https://app.example.com"])
    assert validate_runtime_settings() == []


def test_development_validation_returns_problems_without_raising(monkeypatch):
    monkeypatch.setattr(settings, "environment", "development")
    monkeypatch.setattr(settings, "secret_key", "short")
    problems = validate_runtime_settings()
    assert any("SECRET_KEY" in p for p in problems)


# ---------------- WS hub: caps, eviction, unregister ----------------

class _FakeWS:
    def __init__(self, fail=False):
        self.sent = []
        self.fail = fail

    async def send_json(self, message):
        if self.fail:
            raise RuntimeError("dead socket")
        self.sent.append(message)


def test_ws_per_user_connection_cap():
    async def run():
        hub = NewsHub()
        socks = [_FakeWS() for _ in range(MAX_CONNECTIONS_PER_USER)]
        for s in socks:
            assert await hub.register(s, user_id=7) is True
        assert await hub.register(_FakeWS(), user_id=7) is False  # cap reached
        assert await hub.register(_FakeWS(), user_id=8) is True   # other user unaffected
        assert await hub.register(_FakeWS()) is True              # anonymous uncapped
        assert hub.user_connection_count(7) == MAX_CONNECTIONS_PER_USER
        await hub.unregister(socks[0])
        assert hub.user_connection_count(7) == MAX_CONNECTIONS_PER_USER - 1
        assert await hub.register(_FakeWS(), user_id=7) is True  # slot freed
    asyncio.run(run())


def test_ws_broadcast_evicts_dead_connections():
    async def run():
        hub = NewsHub()
        good, bad = _FakeWS(), _FakeWS(fail=True)
        await hub.register(good, user_id=1)
        await hub.register(bad, user_id=2)
        await hub.broadcast({"type": "public"})
        assert len(good.sent) == 1
        assert hub.user_connection_count(2) == 0  # evicted
        assert hub.connection_count == 1
    asyncio.run(run())


def test_ws_send_to_unknown_user_is_noop():
    async def run():
        hub = NewsHub()
        assert await hub.send_to_user(99999, {"type": "x"}) == 0
    asyncio.run(run())


# ---------------- DB-backed: source SSRF at config time + refresh audit ----------------

def _make_superuser(email: str) -> int:
    async def run():
        async with AsyncSessionLocal() as session:
            u = User(email=email, hashed_password=get_password_hash("test-pass-123"),
                     is_active=True, is_superuser=True)
            session.add(u)
            await session.commit()
            await session.refresh(u)
            return u.id
    return asyncio.run(run())


def _delete_user(uid: int) -> None:
    async def run():
        async with AsyncSessionLocal() as session:
            await session.execute(delete(AuditLog).where(AuditLog.user_id == uid))
            await session.execute(delete(User).where(User.id == uid))
            await session.commit()
    asyncio.run(run())


def _auth(uid: int) -> dict:
    return {"Authorization": f"Bearer {create_access_token({'sub': str(uid)})}"}


def test_rss_source_create_rejects_ssrf_target():
    uid = _make_superuser(f"p7ssrf-{uuid.uuid4().hex[:6]}@example.com")
    try:
        for bad in ["http://127.0.0.1:11434/api", "http://169.254.169.254/feed"]:
            r = client.post("/api/v1/sources", headers=_auth(uid), json={
                "name": f"{MARK} ssrf", "type": "rss", "url": bad,
                "config": {"url": bad}})
            assert r.status_code == 422, (bad, r.status_code, r.text)
    finally:
        _delete_user(uid)


def test_refresh_token_is_audited():
    uid = _make_superuser(f"p7ref-{uuid.uuid4().hex[:6]}@example.com")
    try:
        refresh = create_refresh_token({"sub": str(uid)})
        # Critical fix 5: refresh tokens are revocable server-side
        # sessions — register the jti exactly as login does, otherwise
        # /auth/refresh now (correctly) rejects the bare token with 401.
        from app.core.security import decode_token
        from app.core.refresh_sessions import register_refresh_session
        jti = decode_token(refresh)["jti"]
        asyncio.run(register_refresh_session(uid, jti))
        r = client.post("/api/v1/auth/refresh", json={"refresh_token": refresh})
        assert r.status_code == 200, r.text

        # One-time rotation: replaying the consumed token must fail.
        replay = client.post("/api/v1/auth/refresh", json={"refresh_token": refresh})
        assert replay.status_code == 401, replay.text

        async def run():
            async with AsyncSessionLocal() as session:
                rows = (await session.execute(select(AuditLog).where(
                    AuditLog.user_id == uid, AuditLog.action == "auth.refresh"))).scalars().all()
                return rows
        rows = asyncio.run(run())
        assert rows, "auth.refresh audit row expected"
        assert "sub" not in str(rows[0].details)  # no token material in audit details

        bad = client.post("/api/v1/auth/refresh", json={"refresh_token": "not-a-token"})
        assert bad.status_code == 401
    finally:
        _delete_user(uid)


def test_phase7_migration_is_head():
    import pathlib
    import re
    versions = pathlib.Path(__file__).parent.parent / "alembic" / "versions"
    heads = set()
    downs = set()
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
