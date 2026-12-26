"""Batch-4 completion tests (isolated, no DB / no network).

1. Every GET route (except health) now declares an explicit permission
   or the authenticated-user dependency — the former middleware-only
   GET surface is an enforced invariant, not a hope. Read permissions
   are granted to all roles, preserving prior access.
2. Scheduler ticks hold a Redis leader lock (SET NX + token-checked
   release) so multiple backend replicas cannot duplicate work;
   Redis outages fail open (single instance keeps collecting).
3. DB engine uses a real QueuePool sized from settings (was NullPool:
   a fresh connect/handshake per session in a long-lived process).
4. Production env examples enable the scheduler; compose usage is
   documented in docs/COMPOSE.md.

Run: cd backend && python -m pytest tests/test_batch4_completion.py -q
"""
from __future__ import annotations

import asyncio
import importlib
from pathlib import Path

from fastapi.routing import APIRoute

import app.core.redis_client as redis_client_module
from app.api.deps import ROLE_PERMISSIONS, _READ_PERMS
from app.core.config import settings
from app.services import scheduler

ROUTER_MODULES = [
    "ai", "alerts", "auth", "cameras", "correlation", "entities",
    "events", "health", "json_sources", "map", "media", "meta",
    "monitoring", "news", "reports", "satellites", "social",
    "sources", "stats",
]

# GETs exempt by design: liveness/readiness probes are unauthenticated.
_EXEMPT_GET_PATHS = {"/health", "/health/ready"}


def _dependant_strings(route) -> set[str]:
    """Closure strings + callable names across a route's dependant tree."""
    found: set[str] = set()
    stack = [route.dependant]
    seen: set[int] = set()
    while stack:
        dep = stack.pop()
        if id(dep) in seen:
            continue
        seen.add(id(dep))
        call = getattr(dep, "call", None)
        if call is not None:
            found.add(getattr(call, "__name__", ""))
            for cell in getattr(call, "__closure__", None) or []:
                try:
                    value = cell.cell_contents
                except ValueError:
                    continue
                if isinstance(value, str):
                    found.add(value)
        stack.extend(getattr(dep, "dependencies", []) or [])
    return found


def _get_route_level(router_module: str):
    module = importlib.import_module(f"app.api.v1.{router_module}")
    return [r for r in module.router.routes if isinstance(r, APIRoute)]


# ── 1. GET authorization invariant ──────────────────────────────────────────


def test_all_gets_have_explicit_permission_or_user_dependency():
    uncovered = []
    for name in ROUTER_MODULES:
        for route in _get_route_level(name):
            if "GET" not in route.methods or route.path in _EXEMPT_GET_PATHS:
                continue
            strings = _dependant_strings(route)
            has_permission = any(":" in s for s in strings)
            has_user_dep = any("current" in s.lower() for s in strings)
            if not (has_permission or has_user_dep):
                uncovered.append(f"GET {route.path} [{name}]")
    assert uncovered == [], uncovered


def test_read_permissions_granted_to_every_role():
    for role, perms in ROLE_PERMISSIONS.items():
        missing = _READ_PERMS - perms
        assert not missing, (role, missing)


def test_ai_read_distinct_from_write_capability():
    # VIEWERs may read AI surfaces (as before via AuthGate) but ai:use
    # (chat/compute actions) stays out of VIEWER, unchanged.
    assert "ai:read" in ROLE_PERMISSIONS["VIEWER"]
    assert "ai:use" not in ROLE_PERMISSIONS["VIEWER"]
    assert "ai:use" in ROLE_PERMISSIONS["ANALYST"]


# ── 2. Scheduler leader lock ────────────────────────────────────────────────


class FakeRedis:
    def __init__(self):
        self.kv: dict[str, str] = {}

    async def set(self, key, value, nx=False, ex=None):
        if nx and key in self.kv:
            return None
        self.kv[key] = value
        return True

    async def get(self, key):
        return self.kv.get(key)

    async def delete(self, *keys):
        removed = 0
        for key in keys:
            removed += int(self.kv.pop(key, None) is not None)
        return removed

    async def eval(self, script, numkeys, key, token):
        if self.kv.get(key) == token:
            del self.kv[key]
            return 1
        return 0


def _install_fake_redis(monkeypatch, fake: FakeRedis) -> None:
    async def _get_redis():
        return fake

    monkeypatch.setattr(redis_client_module, "get_redis", _get_redis)


def test_leader_lock_excludes_other_instances(monkeypatch):
    fake = FakeRedis()
    _install_fake_redis(monkeypatch, fake)

    async def scenario():
        first = await scheduler._acquire_leader_lock(600)
        assert first and first != "unlocked"
        # second instance cannot take the lock while held
        assert await scheduler._acquire_leader_lock(600) is None
        # wrong-token release must not free someone else's lock
        await scheduler._release_leader_lock("bogus-token")
        assert await scheduler._acquire_leader_lock(600) is None
        # rightful release frees it
        await scheduler._release_leader_lock(first)
        again = await scheduler._acquire_leader_lock(600)
        assert again
        await scheduler._release_leader_lock(again)

    asyncio.run(scenario())


def test_leader_lock_fails_open_when_redis_down(monkeypatch):
    async def _boom():
        raise ConnectionError("redis down")

    monkeypatch.setattr(redis_client_module, "get_redis", _boom)
    token = asyncio.run(scheduler._acquire_leader_lock(600))
    assert token == "unlocked"
    # release of the sentinel is a silent no-op
    asyncio.run(scheduler._release_leader_lock(token))


# ── 3. DB pool ──────────────────────────────────────────────────────────────


def test_db_engine_uses_queue_pool_with_settings_sizes():
    from sqlalchemy.pool import AsyncAdaptedQueuePool

    from app.core.database import engine

    assert isinstance(engine.pool, AsyncAdaptedQueuePool)
    assert settings.db_pool_size > 0
    assert settings.db_max_overflow >= 0
    assert settings.db_pool_recycle > 0


# ── 4. Deployment defaults ──────────────────────────────────────────────────


def _repo_file(rel: str) -> str:
    return (Path(__file__).resolve().parents[2] / rel).read_text(encoding="utf-8")


def test_production_env_examples_enable_scheduler():
    for env_file in (".env.production.example", ".env.local-prod.example"):
        assert "ENABLE_SCHEDULER=true" in _repo_file(env_file), env_file


def test_compose_canonical_doc_exists():
    doc = _repo_file("docs/COMPOSE.md")
    for compose in ("docker-compose.yml", "docker-compose.local-prod.yml",
                    "docker-compose.prod.yml", "docker-compose.production.yml",
                    "docker-compose.local.yml"):
        assert compose in doc
