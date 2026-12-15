"""Phase 4 tests: social/media/monitoring normalization, persistence, dedup,
registration, credential gating, URL validation, WebSocket hub, and API auth/CRUD.

DB-mutating tests use unique marker values and clean up after themselves.
Run: .venv/bin/python -m pytest tests/test_phase4.py -q
"""
import asyncio
import uuid
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select

import app.connectors  # noqa: F401  registers everything
from app.connectors import ConnectorConfig, ConnectorRegistry
from app.connectors.base import BaseConnector, ConnectorNotConfiguredError
from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.core.security import create_access_token, get_password_hash
from app.core.ws import news_hub
from app.db.models import MonitoringRule, SocialPost, User
from app.main import app
from app.services.collector import persist_social_items
from app.services.media import guess_media_type, validate_media_url
from app.services.monitoring import is_rule_due, rule_platform_config
from app.services.normalize import canonical_url, guess_language, normalize_social

client = TestClient(app, raise_server_exceptions=False)
MARK = f"p4test-{uuid.uuid4().hex[:8]}"

_READER_EMAIL = "p4-reader@example.com"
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


# ---------------- registration & credential gating ----------------

def test_all_connectors_registered():
    available = ConnectorRegistry.list_available()
    for name in ("x", "twitter", "reddit", "youtube", "telegram", "meta", "facebook", "instagram", "tiktok", "rss", "gdelt", "newsapi"):
        assert name in available, name


@pytest.mark.parametrize("platform,env_attr", [
    ("x", "x_bearer_token"), ("youtube", "youtube_api_key"),
    ("telegram", "telegram_bot_token"), ("meta", "meta_access_token"),
    ("tiktok", "tiktok_access_token"),
])
def test_unconfigured_connectors_report_not_configured(platform, env_attr, monkeypatch):
    monkeypatch.setattr(settings, env_attr, "")
    cls = ConnectorRegistry.get(platform)
    connector = cls(ConnectorConfig(name=platform, type=platform))
    with pytest.raises(ConnectorNotConfiguredError):
        asyncio.run(connector.collect())
    assert asyncio.run(connector.health_check()) is False


def test_reddit_unconfigured(monkeypatch):
    monkeypatch.setattr(settings, "reddit_client_id", "")
    monkeypatch.setattr(settings, "reddit_client_secret", "")
    cls = ConnectorRegistry.get("reddit")
    connector = cls(ConnectorConfig(name="reddit", type="reddit", config={"subreddit": "news"}))
    with pytest.raises(ConnectorNotConfiguredError):
        asyncio.run(connector.collect())


# ---------------- normalization ----------------

def test_normalize_social_fields_and_canonical_url():
    n = normalize_social({
        "platform_id": "123", "account_name": "someone", "account_id": "u1",
        "post_text": "  <b>Hello</b>   world #News ",
        "url": "https://x.com/someone/status/123?utm_source=share&ref=tw",
        "published_at": "2026-01-01T10:00:00Z", "language": "en",
        "engagement": {"like_count": 5}, "hashtags": ["News"],
        "media_urls": ["https://example.com/a.jpg"],
    }, platform="x")
    assert n is not None
    assert n["kind"] == "social" and n["platform"] == "x"
    assert n["url"] == "https://x.com/someone/status/123"
    assert "utm_source" not in n["url"] and "ref=" not in n["url"]
    assert n["post_text"] == "Hello world #News"
    assert n["published_at"].tzinfo is not None
    assert n["engagement"] == {"like_count": 5}


def test_normalize_social_rejects_missing_url_or_id():
    assert normalize_social({"platform_id": "1", "post_text": "hi"}, platform="x") is None
    assert normalize_social({"url": "https://x.com/a/1", "post_text": "hi"}, platform="x") is None


def test_canonical_url_strips_tracking_and_fragment():
    u = canonical_url("HTTPS://Example.COM/path/?fbclid=abc&keep=1#frag")
    assert u == "https://example.com/path/?keep=1"


def test_guess_language_arabic():
    assert guess_language("هذا خبر مهم جدًا عن الانتخابات والحكومة اليوم") == "ar"
    assert guess_language("plain english headline about the election") == "en"
    assert guess_language("anything", "fr") == "fr"


# ---------------- media URL validation ----------------

@pytest.mark.parametrize("url,ok", [
    ("https://cdn.example.com/img.jpg", True),
    ("http://example.com/video.mp4#t=10", True),
    ("javascript:alert(1)", False),
    ("data:image/png;base64,AAAA", False),
    ("ftp://example.com/x.jpg", False),
    ("https://user:pass@example.com/x.jpg", False),
    ("", False),
    (None, False),
    ("not a url", False),
])
def test_validate_media_url(url, ok):
    result = validate_media_url(url)
    assert (result is not None) is ok
    if ok and url and "#" in url:
        assert "#" not in result  # fragment stripped


def test_guess_media_type():
    assert guess_media_type("https://e.com/a.jpg") == "image"
    assert guess_media_type("https://e.com/a.mp4") == "video"
    assert guess_media_type("https://e.com/a.mp3") == "audio"
    assert guess_media_type("https://e.com/watch?v=1") == "link"
    assert guess_media_type("https://e.com/x", "image/png") == "image"
    assert guess_media_type("https://e.com/x.jpg", "video/mp4") == "video"


# ---------------- bounded retry ----------------

class _Flaky(BaseConnector):
    def __init__(self, failures: int):
        super().__init__(ConnectorConfig(name="flaky", type="flaky"))
        self.failures = failures
        self.calls = 0

    async def fetch(self):
        self.calls += 1
        if self.calls <= self.failures:
            req = httpx.Request("GET", "https://example.com")
            resp = httpx.Response(503, request=req)
            raise httpx.HTTPStatusError("503", request=req, response=resp)
        return [{"ok": True}]

    async def normalize(self, raw_data):
        return raw_data

    async def health_check(self):
        return True


def test_retry_recovers_and_is_bounded():
    c = _Flaky(failures=2)
    assert asyncio.run(c.collect()) == [{"ok": True}]
    assert c.calls == 3

    c2 = _Flaky(failures=99)
    with pytest.raises(httpx.HTTPStatusError):
        asyncio.run(c2.collect())
    assert c2.calls == 3  # MAX_FETCH_ATTEMPTS, never infinite


# ---------------- persistence + dedup (real DB, cleaned up) ----------------

def _social_item(url: str) -> dict:
    return {
        "kind": "social", "platform": "x", "platform_id": f"pid-{MARK}",
        "account_name": MARK, "account_id": "acc-1", "post_text": "hello #News",
        "url": url, "published_at": datetime.now(timezone.utc), "language": "en",
        "country_code": None, "engagement": {"like_count": 1},
        "hashtags": ["News"], "media_urls": [f"https://example.com/{MARK}.jpg"],
    }


def test_persist_social_dedup_by_url():
    url = f"https://x.com/{MARK}/status/1"

    async def run():
        async with AsyncSessionLocal() as session:
            first = await persist_social_items(session, [_social_item(url)])
            await session.commit()
            second = await persist_social_items(session, [_social_item(url)])
            await session.commit()
            count = (await session.execute(select(SocialPost).where(
                SocialPost.url == url))).scalars().all()
            assert first == (1, 0, 1), first
            assert second == (0, 1, 0), second
            assert len(count) == 1
            # cleanup: media_assets cascade via social_post_id FK
            await session.execute(delete(SocialPost).where(SocialPost.url == url))
            await session.commit()

    asyncio.run(run())


# ---------------- monitoring helpers ----------------

def test_rule_platform_config():
    rule = MonitoringRule(name="r", keywords=["election"], hashtags=["news"],
                          platforms=["x", "reddit", "youtube"], languages=["ar"])
    xcfg = rule_platform_config(rule, "x")
    assert "election" in xcfg["query"] and "#news" in xcfg["query"]
    assert xcfg["language"] == "ar"
    rcfg = rule_platform_config(rule, "reddit")
    assert rcfg["query"] == "election news"
    ycfg = rule_platform_config(rule, "youtube")
    assert ycfg["query"] == "election news"


def test_is_rule_due():
    now = datetime.now(timezone.utc)
    never = MonitoringRule(is_enabled=True, last_run_at=None, interval_minutes=60)
    assert asyncio.run(is_rule_due(never, now)) is True
    recent = MonitoringRule(is_enabled=True, last_run_at=now - timedelta(minutes=10), interval_minutes=60)
    assert asyncio.run(is_rule_due(recent, now)) is False
    old = MonitoringRule(is_enabled=True, last_run_at=now - timedelta(minutes=61), interval_minutes=60)
    assert asyncio.run(is_rule_due(old, now)) is True
    disabled = MonitoringRule(is_enabled=False, last_run_at=None, interval_minutes=60)
    assert asyncio.run(is_rule_due(disabled, now)) is False


# ---------------- websocket hub ----------------

class _FakeWS:
    def __init__(self):
        self.sent = []

    async def send_json(self, message):
        self.sent.append(message)


def test_websocket_hub_broadcast():
    async def run():
        ws = _FakeWS()
        await news_hub.register(ws)  # type: ignore[arg-type]
        try:
            await news_hub.broadcast({"type": "collection_completed", "inserted": 3})
            assert ws.sent == [{"type": "collection_completed", "inserted": 3}]
        finally:
            await news_hub.unregister(ws)  # type: ignore[arg-type]
        assert news_hub.connection_count >= 0
    asyncio.run(run())


def test_websocket_endpoint_connects():
    with client.websocket_connect("/ws/news") as ws:
        ws.send_text("ping")


# ---------------- public APIs ----------------

def test_social_platforms_status_shape():
    r = client.get("/api/v1/social/platforms", headers=_pub())
    assert r.status_code == 200
    platforms = {p["platform"]: p for p in r.json()["platforms"]}
    assert set(platforms) >= {"x", "reddit", "youtube", "telegram", "meta", "tiktok"}
    for p in platforms.values():
        assert "configured" in p and "env_var" in p and "notes" in p
    assert platforms["meta"]["permission_required"] is True
    assert platforms["tiktok"]["permission_required"] is True


def test_social_and_media_list_shapes():
    r = client.get("/api/v1/social", headers=_pub(), params={"size": 5})
    assert r.status_code == 200
    d = r.json()
    assert set(d) == {"items", "total", "page", "size"}
    r = client.get("/api/v1/social", headers=_pub(), params={"platform": "x", "hashtag": "News", "sort": "date_asc"})
    assert r.status_code == 200
    r = client.get("/api/v1/social/stats", headers=_pub())
    assert r.status_code == 200 and "by_platform" in r.json()
    r = client.get("/api/v1/media", headers=_pub(), params={"size": 5})
    assert r.status_code == 200
    assert set(r.json()) == {"items", "total", "page", "size"}
    r = client.get("/api/v1/media/stats", headers=_pub())
    assert r.status_code == 200 and "total_assets" in r.json()
    assert client.get("/api/v1/social/999999999", headers=_pub()).status_code == 404
    assert client.get("/api/v1/media/999999999", headers=_pub()).status_code == 404


def test_mutations_require_auth():
    assert client.get("/api/v1/monitoring/rules").status_code == 401
    assert client.post("/api/v1/monitoring/rules", json={"name": "x"}).status_code == 401
    assert client.post("/api/v1/social/collect", json={"platform": "x", "query": "news"}).status_code == 401


# ---------------- authenticated monitoring CRUD + owner isolation ----------------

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


def test_monitoring_rules_crud_owner_scoped():
    suffix = uuid.uuid4().hex[:8]
    uid1 = _make_user(f"p4a-{suffix}@example.com")
    uid2 = _make_user(f"p4b-{suffix}@example.com")
    h1 = {"Authorization": f"Bearer {create_access_token({'sub': str(uid1)})}"}
    h2 = {"Authorization": f"Bearer {create_access_token({'sub': str(uid2)})}"}
    try:
        # create + validation
        r = client.post("/api/v1/monitoring/rules", headers=h1, json={
            "name": f"{MARK} rule", "keywords": ["election"], "hashtags": ["news"],
            "platforms": ["x"], "languages": ["ar"], "interval_minutes": 30})
        assert r.status_code == 201, r.text
        rule_id = r.json()["id"]
        assert r.json()["is_enabled"] is True

        r = client.post("/api/v1/monitoring/rules", headers=h1, json={
            "name": "bad", "platforms": ["myspace"]})
        assert r.status_code == 422

        # list owner-only
        r = client.get("/api/v1/monitoring/rules", headers=h1)
        assert r.status_code == 200 and any(x["id"] == rule_id for x in r.json())
        r = client.get("/api/v1/monitoring/rules", headers=h2)
        assert all(x["id"] != rule_id for x in r.json())

        # other owner cannot patch/delete/run (404)
        assert client.patch(f"/api/v1/monitoring/rules/{rule_id}", headers=h2,
                            json={"is_enabled": False}).status_code == 404
        assert client.delete(f"/api/v1/monitoring/rules/{rule_id}", headers=h2).status_code == 404
        assert client.post(f"/api/v1/monitoring/rules/{rule_id}/run", headers=h2).status_code == 404

        # owner patch toggle
        r = client.patch(f"/api/v1/monitoring/rules/{rule_id}", headers=h1, json={"is_enabled": False})
        assert r.status_code == 200 and r.json()["is_enabled"] is False

        # owner run: x unconfigured -> failed summary with error, not fabricated data
        r = client.post(f"/api/v1/monitoring/rules/{rule_id}/run", headers=h1)
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["monitoring_rule_id"] == rule_id
        assert body["inserted"] == 0

        # delete
        r = client.delete(f"/api/v1/monitoring/rules/{rule_id}", headers=h1)
        assert r.status_code == 200 and r.json()["deleted"] is True
        assert client.delete(f"/api/v1/monitoring/rules/{rule_id}", headers=h1).status_code == 404
    finally:
        _delete_user(uid1)
        _delete_user(uid2)


def test_social_collect_unknown_platform_422():
    suffix = uuid.uuid4().hex[:8]
    uid = _make_user(f"p4c-{suffix}@example.com")
    h = {"Authorization": f"Bearer {create_access_token({'sub': str(uid)})}"}
    try:
        r = client.post("/api/v1/social/collect", headers=h, json={"platform": "myspace", "query": "x"})
        assert r.status_code == 422
        # telegram without credentials: recorded failed job, inserted=0 (never fabricated)
        r = client.post("/api/v1/social/collect", headers=h, json={"platform": "telegram"})
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["status"] == "failed" and body["inserted"] == 0
        assert "not configured" in (body.get("error") or "").lower()
    finally:
        _delete_user(uid)
