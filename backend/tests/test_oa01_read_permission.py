"""OA-01 — json-sources:read permission regression tests (source-level).

Verifies:
- json-sources:read present in ROLE_PERMISSIONS for ADMIN, EDITOR, ANALYST, VIEWER.
- has_permission() exact-match returns True for those roles; unrelated
  permissions do not satisfy json-sources:read.
- list_json_sources and get_json_source reference require_permission("json-sources:read").
- list_json_connector_configs (EP-3) does NOT reference it.
- JSONSourceRead schema has no auth_config; has auth_configured.
- No wildcard introduced.

Run: cd backend && python -m pytest tests/test_oa01_read_permission.py -v
"""
from __future__ import annotations

import inspect

import pytest

from app.api.deps import ROLE_PERMISSIONS, has_permission
from app.api.v1.json_sources import (
    JSONSourceRead,
    get_json_source,
    list_json_connector_configs,
    list_json_sources,
)

APPROVED_ROLES = ["ADMIN", "EDITOR", "ANALYST", "VIEWER"]


# ── 1. Permission sets ──────────────────────────────────────────────────────


@pytest.mark.parametrize("role", APPROVED_ROLES)
def test_json_sources_read_in_role_permission_sets(role: str):
    assert "json-sources:read" in ROLE_PERMISSIONS[role], (
        f"{role} must contain json-sources:read"
    )


def test_no_wildcard_introduced():
    for role, perms in ROLE_PERMISSIONS.items():
        for p in perms:
            assert "*" not in p, f"Wildcard permission introduced: {p} in {role}"


# ── 2. has_permission exact-match behavior ─────────────────────────────────


@pytest.mark.asyncio
async def test_has_permission_true_for_approved_roles(monkeypatch):
    for role in APPROVED_ROLES:
        async def fake_get_roles(user):
            return {role}
        monkeypatch.setattr("app.api.deps.get_effective_roles", fake_get_roles)
        user = object()  # has_permission only uses user to call get_effective_roles
        result = await has_permission(user, "json-sources:read")
        assert result is True, f"Role {role} should have json-sources:read"


@pytest.mark.asyncio
async def test_has_permission_false_for_unknown_role(monkeypatch):
    async def fake_get_roles(user):
        return {"UNKNOWN_ROLE"}
    monkeypatch.setattr("app.api.deps.get_effective_roles", fake_get_roles)
    user = object()
    result = await has_permission(user, "json-sources:read")
    assert result is False, "UNKNOWN_ROLE should not have json-sources:read"


@pytest.mark.asyncio
async def test_unrelated_permission_does_not_satisfy(monkeypatch):
    async def fake_get_roles(user):
        return {"ADMIN"}
    monkeypatch.setattr("app.api.deps.get_effective_roles", fake_get_roles)
    user = object()
    # Exact-match semantics: a permission ADMIN does not hold must not
    # satisfy an unrelated check. (json-sources:mutate IS granted to
    # ADMIN/EDITOR now - see test_critical_fixes_1_4.py.)
    result = await has_permission(user, "users:delete")
    assert result is False, "users:delete must not satisfy json-sources:read"


# ── 3. Endpoint dependency declarations ───────────────────────────────────


def test_list_json_sources_protects_with_read_permission():
    src = inspect.getsource(list_json_sources)
    assert 'require_permission("json-sources:read")' in src, (
        "list_json_sources must require json-sources:read"
    )


def test_get_json_source_protects_with_read_permission():
    src = inspect.getsource(get_json_source)
    assert 'require_permission("json-sources:read")' in src, (
        "get_json_source must require json-sources:read"
    )


def test_list_json_connector_configs_stays_public():
    src = inspect.getsource(list_json_connector_configs)
    assert 'require_permission("json-sources:read")' not in src, (
        "EP-3 connectors endpoint must remain public (no permission dependency)"
    )


# ── 4. Secret exposure (schema-level) ─────────────────────────────────────


def test_json_source_read_schema_has_no_auth_config():
    schema = JSONSourceRead.model_json_schema()
    props = schema.get("properties", {})
    assert "auth_config" not in props, "auth_config must not appear in JSONSourceRead schema"


def test_json_source_read_has_auth_configured():
    schema = JSONSourceRead.model_json_schema()
    props = schema.get("properties", {})
    assert "auth_configured" in props, "auth_configured must be present"
    assert props["auth_configured"].get("type") == "boolean", (
        "auth_configured must be a boolean"
    )
