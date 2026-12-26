"""Critical fixes 1-4 regression tests (isolated, no DB / no network).

1. /sources read endpoints must never leak provider secrets stored in
   NewsSource.config (``auth_config`` tokens/passwords/API keys).
2. get_effective_roles must fail closed: a role-less account gets no
   permissions (former legacy fallback silently granted ANALYST).
3. json-sources:mutate/test/preview must be granted to ADMIN and EDITOR
   (they were granted to nobody, so the whole JSON-source admin API 403'd).
4. PATCH/DELETE JSON source must not crash on the nonexistent
   ``NewsSource.endpoint`` attribute, must not overwrite ``type="json"``
   with the category, and must SSRF-validate before mutating anything.

Run: cd backend && python -m pytest tests/test_critical_fixes_1_4.py -q
"""
from __future__ import annotations

import copy
import inspect
import json
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

import app.api.deps as deps_module
import app.api.v1.json_sources as json_sources_module
from app.api.deps import ROLE_PERMISSIONS, get_effective_roles, has_permission
from app.api.v1.json_sources import (
    JSONSourceUpdate,
    delete_json_source,
    update_json_source,
)
from app.api.v1.sources import _preserve_existing_secrets, _to_read, sanitize_config_for_read
from app.connectors.json import JSONSourceCategory
from app.db.models import NewsSource

SECRETS = ["bearer-secret-123", "basic-password-456", "api-key-value-789", "nested-secret-000"]


def _secret_config() -> dict:
    return {
        "endpoint": "https://example.com/feed",
        "method": "GET",
        "auth_type": "bearer",
        "auth_config": {"token": SECRETS[0], "password": SECRETS[1]},
        "headers": {"Authorization": f"Bearer {SECRETS[0]}", "X-Custom": "keep-me"},
        "credentials": {"api_key": SECRETS[2]},
        "nested": {"api_key": SECRETS[3], "keep": 1},
        "record_path": "$.records",
    }


def test_sanitize_config_strips_secrets_keeps_safe_fields():
    sanitized = sanitize_config_for_read(_secret_config())
    blob = json.dumps(sanitized)
    for secret in SECRETS:
        assert secret not in blob
    assert sanitized["endpoint"] == "https://example.com/feed"
    assert sanitized["auth_type"] == "bearer"  # the type is not a secret
    assert sanitized["headers"] == {"X-Custom": "keep-me"}
    assert sanitized["nested"] == {"keep": 1}
    assert sanitized["auth_configured"] is True


def test_sanitize_config_does_not_mutate_original():
    cfg = _secret_config()
    before = copy.deepcopy(cfg)
    sanitize_config_for_read(cfg)
    assert cfg == before  # collector still sees the real credentials


def test_preserve_existing_secrets_on_redacted_roundtrip():
    old = _secret_config()
    roundtripped = sanitize_config_for_read(old)  # what the edit form sends back
    roundtripped["endpoint"] = "https://example.com/new"
    merged = _preserve_existing_secrets(old, roundtripped)
    assert merged["endpoint"] == "https://example.com/new"
    assert merged["auth_config"]["token"] == SECRETS[0]
    assert merged["headers"]["Authorization"] == f"Bearer {SECRETS[0]}"
    # An explicitly sent replacement secret wins over the stored one.
    rotated = _preserve_existing_secrets(old, {"auth_config": {"token": "rotated"}})
    assert rotated["auth_config"] == {"token": "rotated"}


def test_sanitize_config_none_and_empty_auth():
    assert sanitize_config_for_read(None) is None
    out = sanitize_config_for_read({"endpoint": "https://example.com", "auth_config": {}})
    assert "auth_config" not in out
    assert not out.get("auth_configured")


def test_sources_to_read_never_exposes_secrets():
    source = NewsSource(
        id=1, name="json-src", type="json", url="https://example.com/feed",
        language=None, country_id=None, is_active=True,
        config=_secret_config(), sync_status=None, last_sync_at=None,
        error_count=0, last_error=None, last_success_at=None,
        consecutive_failures=0, last_checked_at=None,
        collect_interval_seconds=None,
    )
    out = _to_read(source)
    blob = out.model_dump_json()
    for secret in SECRETS:
        assert secret not in blob
    assert out.config["auth_configured"] is True
    # Stored config untouched by a read.
    assert source.config["auth_config"]["token"] == SECRETS[0]


class _FakeScalars:
    def all(self):
        return []


class _FakeResult:
    def scalars(self):
        return _FakeScalars()


class _FakeSession:
    async def execute(self, stmt):
        return _FakeResult()


class _FakeSessionCM:
    async def __aenter__(self):
        return _FakeSession()

    async def __aexit__(self, *exc):
        return False


@pytest.mark.asyncio
async def test_roleless_user_gets_no_roles_no_permissions(monkeypatch):
    monkeypatch.setattr(deps_module, "AsyncSessionLocal", lambda: _FakeSessionCM())
    user = SimpleNamespace(id=3, is_superuser=False)
    assert await get_effective_roles(user) == set()
    # The exact powers the old ANALYST fallback used to grant silently:
    for perm in ("events:review", "ai:use", "collect:trigger", "json-sources:mutate"):
        assert await has_permission(user, perm) is False


@pytest.mark.asyncio
async def test_superuser_still_resolves_to_admin():
    user = SimpleNamespace(id=1, is_superuser=True)
    assert await get_effective_roles(user) == {"ADMIN"}


@pytest.mark.parametrize("role", ["ADMIN", "EDITOR"])
@pytest.mark.parametrize(
    "perm",
    ["json-sources:read", "json-sources:mutate", "json-sources:test", "json-sources:preview"],
)
def test_admin_and_editor_can_manage_json_sources(role, perm):
    assert perm in ROLE_PERMISSIONS[role]


@pytest.mark.parametrize("role", ["ANALYST", "VIEWER"])
@pytest.mark.parametrize(
    "perm",
    ["json-sources:mutate", "json-sources:test", "json-sources:preview"],
)
def test_analyst_and_viewer_cannot_mutate_json_sources(role, perm):
    assert perm not in ROLE_PERMISSIONS[role]
    assert "json-sources:read" in ROLE_PERMISSIONS[role]


def test_every_json_sources_required_permission_is_granted_to_some_role():
    """Regression guard for the dead-permission bug: each permission the
    router enforces must exist in at least one role's permission set."""
    import re

    import app.api.v1.json_sources as mod

    required = set(re.findall(r'require_permission\("([^"]+)"\)', inspect.getsource(mod)))
    granted = set().union(*ROLE_PERMISSIONS.values())
    assert required <= granted, f"ungranted permissions: {required - granted}"


class _FakeHandlerResult:
    def __init__(self, obj):
        self._obj = obj

    def scalar_one_or_none(self):
        return self._obj


class _FakeHandlerSession:
    def __init__(self, obj):
        self._obj = obj
        self.added = []

    async def execute(self, stmt):
        return _FakeHandlerResult(self._obj)

    def add(self, obj):
        self.added.append(obj)

    async def flush(self):
        pass

    async def commit(self):
        pass

    async def refresh(self, obj):
        pass


class _FakeHandlerSessionCM:
    def __init__(self, obj):
        self._session = _FakeHandlerSession(obj)

    async def __aenter__(self):
        return self._session

    async def __aexit__(self, *exc):
        return False


def _fake_json_source() -> SimpleNamespace:
    return SimpleNamespace(
        id=5, name="Old Name", type="json", url="https://example.com/old",
        config={
            "endpoint": "https://example.com/old", "method": "GET",
            "auth_type": None, "auth_config": {}, "record_path": "$",
            "field_mappings": [], "category": "events", "enabled": True,
        },
        is_active=True, last_sync_at=None, sync_status=None, error_count=0,
        last_error=None, last_success_at=None, consecutive_failures=0,
        last_checked_at=None, collect_interval_seconds=None,
    )


def _request():
    return SimpleNamespace(headers={})


def _admin_user():
    return SimpleNamespace(id=7)


@pytest.mark.asyncio
async def test_patch_json_source_updates_without_overwriting_type(monkeypatch):
    source = _fake_json_source()
    validated = []

    async def fake_validate(url):
        validated.append(url)
        return url

    monkeypatch.setattr(json_sources_module, "validate_public_fetch_url", fake_validate)
    monkeypatch.setattr(
        json_sources_module, "AsyncSessionLocal", lambda: _FakeHandlerSessionCM(source)
    )

    payload = JSONSourceUpdate(
        name="Renamed",
        category=JSONSourceCategory.NEWS,
        endpoint="https://example.com/feed2",
    )
    result = await update_json_source(5, payload, _request(), _admin_user())

    assert validated == ["https://example.com/feed2"]
    assert source.type == "json"  # connector selector preserved
    assert source.name == "Renamed"
    assert source.url == "https://example.com/feed2"
    assert source.config["endpoint"] == "https://example.com/feed2"
    assert source.config["category"] == "news"  # lives in config now
    assert result.category == "news"
    assert result.endpoint == "https://example.com/feed2"


@pytest.mark.asyncio
async def test_patch_json_source_rejected_endpoint_leaves_source_untouched(monkeypatch):
    source = _fake_json_source()
    before_cfg = copy.deepcopy(source.config)

    async def failing_validate(url):
        raise ValueError("blocked")

    monkeypatch.setattr(json_sources_module, "validate_public_fetch_url", failing_validate)
    monkeypatch.setattr(
        json_sources_module, "AsyncSessionLocal", lambda: _FakeHandlerSessionCM(source)
    )

    payload = JSONSourceUpdate(name="Renamed", endpoint="https://example.com/feed2")
    with pytest.raises(HTTPException) as excinfo:
        await update_json_source(5, payload, _request(), _admin_user())
    assert excinfo.value.status_code == 422
    assert source.name == "Old Name"
    assert source.url == "https://example.com/old"
    assert source.config == before_cfg
    assert source.type == "json"


@pytest.mark.asyncio
async def test_delete_json_source_soft_deletes_without_crash(monkeypatch):
    source = _fake_json_source()
    monkeypatch.setattr(
        json_sources_module, "AsyncSessionLocal", lambda: _FakeHandlerSessionCM(source)
    )
    result = await delete_json_source(5, _request(), _admin_user())
    assert source.is_active is False
    assert source.type == "json"
    assert result["is_active"] is False


def test_json_source_handlers_never_touch_source_endpoint_attribute():
    for handler in (update_json_source, delete_json_source):
        assert "source.endpoint" not in inspect.getsource(handler)
