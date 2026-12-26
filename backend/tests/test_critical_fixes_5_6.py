"""Critical fixes 5-6 regression tests (isolated, no DB / no network).

5. Refresh tokens are revocable server-side sessions:
   - create_refresh_token always embeds a unique ``jti``;
   - a session is valid only while registered in Redis for its owner;
   - revoking one session (logout/rotation) or all of a user's sessions
     (password change/reset/suspension) makes refresh fail;
   - issuing a pair fails closed (503) when the session store is down,
     instead of falling back to stateless, irrevocable tokens.

6. JSON-source auth contract unified on the backend form
   ``auth_type="api_key"`` + ``auth_config={header, value}``, while the
   legacy frontend form (``"apikey"`` + ``{<header-name>: <value>}``)
   is still accepted and normalized — at the API schemas, on read, and
   in the connector/healthcheck header builders.

Run: cd backend && python -m pytest tests/test_critical_fixes_5_6.py -q
"""
from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

import app.core.refresh_sessions as refresh_sessions
from app.api.v1.auth import _issue_token_pair
from app.api.v1.json_sources import JSONSourceCreate, JSONSourceRead, JSONSourceUpdate
from app.connectors.base import ConnectorConfig
from app.connectors.json import JSONConnector, normalize_api_key_auth
from app.core.security import create_refresh_token, decode_token
from app.db.models import NewsSource


# ── 5a. refresh tokens always carry a unique jti ────────────────────────────


def test_refresh_token_always_has_unique_jti():
    t1 = create_refresh_token({"sub": "1"})
    t2 = create_refresh_token({"sub": "1"})
    d1, d2 = decode_token(t1), decode_token(t2)
    assert d1 and d1.get("type") == "refresh"
    assert d1.get("jti") and d2.get("jti")
    assert d1["jti"] != d2["jti"]


def test_refresh_token_preserves_explicit_jti():
    token = create_refresh_token({"sub": "1", "jti": "fixed-id"})
    assert decode_token(token)["jti"] == "fixed-id"


# ── 5b. Redis session lifecycle (in-memory fake, no server needed) ──────────


class FakeRedis:
    """Minimal async stand-in for the subset refresh_sessions uses."""

    def __init__(self):
        self.kv: dict[str, str] = {}
        self.sets: dict[str, set[str]] = {}
        self.ttls: dict[str, int] = {}

    async def set(self, key, value, ex=None):
        self.kv[key] = value
        if ex is not None:
            self.ttls[key] = ex

    async def get(self, key):
        return self.kv.get(key)

    async def delete(self, *keys):
        removed = 0
        for key in keys:
            removed += int(self.kv.pop(key, None) is not None)
            removed += int(self.sets.pop(key, None) is not None)
        return removed

    async def sadd(self, key, member):
        self.sets.setdefault(key, set()).add(member)

    async def srem(self, key, member):
        if key in self.sets:
            self.sets[key].discard(member)

    async def smembers(self, key):
        return set(self.sets.get(key, set()))

    async def expire(self, key, ttl):
        self.ttls[key] = ttl


def _install_fake_redis(monkeypatch) -> FakeRedis:
    fake = FakeRedis()

    async def _get_redis():
        return fake

    monkeypatch.setattr(refresh_sessions, "get_redis", _get_redis)
    return fake


def test_session_register_validate_revoke(monkeypatch):
    fake = _install_fake_redis(monkeypatch)

    async def scenario():
        await refresh_sessions.register_refresh_session(7, "jti-a")
        assert await refresh_sessions.is_refresh_session_valid(7, "jti-a")
        # another user's id must not validate against someone else's jti
        assert not await refresh_sessions.is_refresh_session_valid(8, "jti-a")
        assert not await refresh_sessions.is_refresh_session_valid(7, "")
        assert not await refresh_sessions.is_refresh_session_valid(7, "nope")
        # TTL was recorded on the session key
        assert fake.ttls.get("refresh:jti-a", 0) > 0

        await refresh_sessions.revoke_refresh_session("jti-a")
        assert not await refresh_sessions.is_refresh_session_valid(7, "jti-a")

    asyncio.run(scenario())


def test_revoke_all_sessions(monkeypatch):
    _install_fake_redis(monkeypatch)

    async def scenario():
        await refresh_sessions.register_refresh_session(9, "jti-1")
        await refresh_sessions.register_refresh_session(9, "jti-2")
        await refresh_sessions.register_refresh_session(10, "jti-other")
        revoked = await refresh_sessions.revoke_all_refresh_sessions(9)
        assert revoked == 2
        assert not await refresh_sessions.is_refresh_session_valid(9, "jti-1")
        assert not await refresh_sessions.is_refresh_session_valid(9, "jti-2")
        # other users untouched
        assert await refresh_sessions.is_refresh_session_valid(10, "jti-other")

    asyncio.run(scenario())


def test_issue_token_pair_registers_session(monkeypatch):
    _install_fake_redis(monkeypatch)

    async def scenario():
        access, refresh = await _issue_token_pair(42)
        assert decode_token(access)["type"] == "access"
        jti = decode_token(refresh)["jti"]
        assert await refresh_sessions.is_refresh_session_valid(42, jti)

    asyncio.run(scenario())


def test_issue_token_pair_fails_closed_when_redis_down(monkeypatch):
    async def _boom():
        raise ConnectionError("redis down")

    monkeypatch.setattr(refresh_sessions, "get_redis", _boom)

    with pytest.raises(HTTPException) as exc:
        asyncio.run(_issue_token_pair(42))
    assert exc.value.status_code == 503


# ── 6a. normalize_api_key_auth ──────────────────────────────────────────────


def test_normalize_canonical_passthrough():
    auth_type, cfg = normalize_api_key_auth(
        "api_key", {"header": "X-Api-Key", "value": "s3cr3t"})
    assert auth_type == "api_key"
    assert cfg == {"header": "X-Api-Key", "value": "s3cr3t"}


def test_normalize_legacy_apikey_dynamic_key():
    auth_type, cfg = normalize_api_key_auth("apikey", {"X-Api-Key": "s3cr3t"})
    assert auth_type == "api_key"
    assert cfg == {"header": "X-Api-Key", "value": "s3cr3t"}


def test_normalize_legacy_apikey_canonical_config():
    auth_type, cfg = normalize_api_key_auth("apikey", {"header": "H", "value": "v"})
    assert auth_type == "api_key"
    assert cfg == {"header": "H", "value": "v"}


def test_normalize_leaves_other_types_and_empty_alone():
    assert normalize_api_key_auth("bearer", {"token": "t"}) == ("bearer", {"token": "t"})
    assert normalize_api_key_auth(None, {}) == (None, {})
    assert normalize_api_key_auth("api_key", {}) == ("api_key", {})
    # multi-key non-canonical config is not guessable — left untouched
    auth_type, cfg = normalize_api_key_auth("api_key", {"a": "1", "b": "2"})
    assert cfg == {"a": "1", "b": "2"}


# ── 6b. API schemas accept legacy and store canonical ───────────────────────


def _create_payload(**overrides):
    payload = {
        "name": "feed",
        "category": "news",
        "endpoint": "https://example.com/feed",
    }
    payload.update(overrides)
    return payload


def test_create_accepts_legacy_apikey_and_normalizes():
    created = JSONSourceCreate(**_create_payload(
        auth_type="apikey", auth_config={"X-Api-Key": "s3cr3t"}))
    assert created.auth_type == "api_key"
    assert created.auth_config == {"header": "X-Api-Key", "value": "s3cr3t"}


def test_create_accepts_canonical_api_key():
    created = JSONSourceCreate(**_create_payload(
        auth_type="api_key", auth_config={"header": "X-Key", "value": "v"}))
    assert created.auth_type == "api_key"
    assert created.auth_config == {"header": "X-Key", "value": "v"}


def test_create_rejects_unknown_auth_type():
    with pytest.raises(ValidationError):
        JSONSourceCreate(**_create_payload(auth_type="oauth", auth_config={}))


def test_update_accepts_legacy_apikey_and_normalizes():
    updated = JSONSourceUpdate(auth_type="apikey", auth_config={"X-Trace": "abc"})
    assert updated.auth_type == "api_key"
    assert updated.auth_config == {"header": "X-Trace", "value": "abc"}


def test_update_without_auth_type_untouched():
    updated = JSONSourceUpdate(name="renamed")
    assert updated.auth_type is None
    assert updated.auth_config is None


# ── 6c. read model: canonical on the wire, secret never exposed ─────────────


def _fake_source(config: dict):
    return SimpleNamespace(
        id=1, name="legacy-feed", config=config,
        last_sync_at=None, sync_status=None, error_count=0, last_error=None,
        last_checked_at=None, collect_interval_seconds=None,
    )


def test_read_normalizes_legacy_row_and_hides_secret():
    source = _fake_source({
        "category": "news", "endpoint": "https://example.com/feed",
        "auth_type": "apikey", "auth_config": {"X-Api-Key": "s3cr3t-value"},
    })
    read = JSONSourceRead._from_source(source)  # type: ignore[arg-type]
    assert read.auth_type == "api_key"
    assert read.auth_header_name == "X-Api-Key"
    assert read.auth_configured is True
    assert "s3cr3t-value" not in json.dumps(read.model_dump())


def test_read_canonical_row():
    source = _fake_source({
        "endpoint": "https://example.com/feed",
        "auth_type": "api_key",
        "auth_config": {"header": "Authorization", "value": "Token abc"},
    })
    read = JSONSourceRead._from_source(source)  # type: ignore[arg-type]
    assert read.auth_header_name == "Authorization"
    assert read.auth_configured is True
    assert "Token abc" not in json.dumps(read.model_dump())


def test_read_bearer_row_has_no_header_name():
    source = _fake_source({
        "endpoint": "https://example.com/feed",
        "auth_type": "bearer",
        "auth_config": {"token": "zzz"},
    })
    read = JSONSourceRead._from_source(source)  # type: ignore[arg-type]
    assert read.auth_type == "bearer"
    assert read.auth_header_name is None
    assert read.auth_configured is True


# ── 6d. connector sends the header for legacy stored configs ────────────────


def _connector_headers(config: dict) -> dict:
    connector = JSONConnector(ConnectorConfig(
        name="t", type="json",
        config={"endpoint": "https://example.com/feed", **config}))
    return connector._build_headers()


def test_connector_sends_legacy_api_key_header():
    headers = _connector_headers(
        {"auth_type": "apikey", "auth_config": {"X-Api-Key": "k123"}})
    assert headers.get("X-Api-Key") == "k123"


def test_connector_sends_canonical_api_key_header():
    headers = _connector_headers(
        {"auth_type": "api_key", "auth_config": {"header": "X-Key", "value": "v9"}})
    assert headers.get("X-Key") == "v9"


def test_connector_bearer_unchanged():
    headers = _connector_headers(
        {"auth_type": "bearer", "auth_config": {"token": "tok"}})
    assert headers.get("Authorization") == "Bearer tok"
