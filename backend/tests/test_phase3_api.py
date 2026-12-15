"""Phase 1-3 smoke tests against the real (local docker) database.

These hit seeded/collected data; they assert API contracts, not live feeds.
Run: .venv/bin/python -m pytest tests -q

Part 22: content reads now require authentication (login-first platform).
A dedicated get-or-create reader account supplies the token for the
200-expecting calls; the 401-expecting mutation calls stay anonymous.
"""
import asyncio

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.core.security import create_access_token, get_password_hash
from app.db.models import User
from app.main import app

client = TestClient(app, raise_server_exceptions=False)

_READER_EMAIL = "p3-reader@example.com"
_READER_TOKEN: str | None = None


def _auth() -> dict:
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


def test_health():
    r = client.get("/api/v1/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_stats_shape():
    r = client.get("/api/v1/stats/dashboard", headers=_auth())
    assert r.status_code == 200
    d = r.json()
    for key in ("total_articles", "breaking_articles", "latest_24h", "active_sources",
                "total_sources", "by_country", "by_category", "by_language",
                "sources", "recent_jobs", "last_successful_collection"):
        assert key in d, key


def test_meta_shape():
    r = client.get("/api/v1/meta", headers=_auth())
    assert r.status_code == 200
    d = r.json()
    assert len(d["countries"]) >= 30
    assert len(d["categories"]) >= 9
    assert isinstance(d["languages"], list)
    assert isinstance(d["sources"], list)


def test_news_list_and_search():
    r = client.get("/api/v1/news", headers=_auth(), params={"size": 5})
    assert r.status_code == 200
    d = r.json()
    assert d["total"] >= 1
    assert len(d["items"]) <= 5

    # search: pick a word guaranteed in a stored title if any exist
    title_word = d["items"][0]["title"].split()[0]
    r2 = client.get("/api/v1/news", headers=_auth(), params={"q": title_word, "size": 5})
    assert r2.status_code == 200
    assert r2.json()["total"] >= 1


def test_news_pagination_and_filters():
    r = client.get("/api/v1/news", headers=_auth(), params={"size": 1, "page": 2})
    assert r.status_code == 200
    assert r.json()["page"] == 2
    r2 = client.get("/api/v1/news", headers=_auth(), params={"sort": "date_asc", "size": 1})
    assert r2.status_code == 200
    r3 = client.get("/api/v1/news", headers=_auth(), params={"is_breaking": "true"})
    assert r3.status_code == 200
    for item in r3.json()["items"]:
        assert item["is_breaking"] is True


def test_news_detail():
    items = client.get("/api/v1/news", headers=_auth(), params={"size": 1}).json()["items"]
    assert items, "need at least one collected article"
    r = client.get(f"/api/v1/news/{items[0]['id']}", headers=_auth())
    assert r.status_code == 200
    assert "article" in r.json() and "related" in r.json()
    assert client.get("/api/v1/news/999999", headers=_auth()).status_code == 404


def test_sources_public_read_and_auth_guard():
    assert client.get("/api/v1/sources", headers=_auth()).status_code == 200
    assert client.get("/api/v1/sources/connectors", headers=_auth()).status_code == 200
    # mutations require authentication (kept anonymous on purpose)
    assert client.post("/api/v1/sources/1/collect").status_code == 401
    assert client.post("/api/v1/sources", json={
        "name": "x", "type": "rss", "url": "https://example.com/f.xml"}).status_code == 401
    assert client.patch("/api/v1/sources/1", json={"is_active": False}).status_code == 401
    assert client.delete("/api/v1/sources/1").status_code == 401
