"""Batch-3 security regression tests (isolated, no DB / no network).

1. POST /cameras/{id}/touch was a write endpoint with NO permission
   check and NO commit (the repository only flushes), so any
   authenticated user could call it and every touch was silently
   rolled back. It now requires cameras:mutate and commits.
2. Cameras GET endpoints relied solely on AuthGateMiddleware despite
   the module documenting cameras:read enforcement; they now declare
   the permission (granted to every role, preserving prior access).
3. SecurityMiddleware capped bodies by Content-Length only — chunked
   requests (no Content-Length) bypassed the cap entirely. The cap is
   now enforced on the actual streamed bytes.
4. backend/Dockerfile swallowed seed/bootstrap failures with
   `|| true`; startup must warn loudly instead.

Run: cd backend && python -m pytest tests/test_batch3_security.py -q
"""
from __future__ import annotations

import asyncio
from pathlib import Path

from fastapi.routing import APIRoute

import app.api.v1.cameras as cameras_module
from app.api.deps import ROLE_PERMISSIONS
from app.core.config import settings
from app.main import SecurityMiddleware


# ── 1+2. cameras route permissions (introspection) ──────────────────────────


def _route_permissions(method: str, path: str) -> set[str]:
    """Permission strings captured by require_permission closures."""
    found: set[str] = set()
    for route in cameras_module.router.routes:
        if not isinstance(route, APIRoute):
            continue
        if route.path != path or method not in route.methods:
            continue
        stack = [route.dependant]
        while stack:
            dep = stack.pop()
            call = getattr(dep, "call", None)
            for cell in getattr(call, "__closure__", None) or []:
                try:
                    value = cell.cell_contents
                except ValueError:
                    continue
                if isinstance(value, str):
                    found.add(value)
            stack.extend(getattr(dep, "dependencies", []) or [])
    return found


def test_touch_requires_cameras_mutate():
    assert "cameras:mutate" in _route_permissions("POST", "/cameras/{camera_id}/touch")


def test_camera_gets_require_cameras_read():
    for path in ("/cameras", "/cameras/sources",
                 "/cameras/sources/{source_id}", "/cameras/{camera_id}"):
        perms = _route_permissions("GET", path)
        assert "cameras:read" in perms, (path, perms)


def test_cameras_read_granted_to_all_roles_preserving_access():
    # GETs were previously reachable by every approved account via the
    # AuthGate; granting read to all roles keeps that effective access
    # while making enforcement explicit.
    for role in ("ADMIN", "EDITOR", "ANALYST", "VIEWER"):
        assert "cameras:read" in ROLE_PERMISSIONS[role], role


# ── 3. SecurityMiddleware body cap (ASGI-level, fake app) ───────────────────


class _EchoApp:
    def __init__(self):
        self.called = False
        self.body: bytes | None = None

    async def __call__(self, scope, receive, send):
        self.called = True
        chunks = []
        while True:
            message = await receive()
            if message["type"] != "http.request":
                break
            chunks.append(message.get("body", b""))
            if not message.get("more_body"):
                break
        self.body = b"".join(chunks)
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"ok"})


def _drive(coro_factory):
    return asyncio.run(coro_factory())


def _run_case(messages, headers, cap, monkeypatch):
    monkeypatch.setattr(settings, "max_request_body_bytes", cap)
    app = _EchoApp()
    middleware = SecurityMiddleware(app)
    sent = []
    queue = list(messages)

    async def receive():
        if queue:
            return queue.pop(0)
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        sent.append(message)

    scope = {"type": "http", "method": "POST", "path": "/x", "headers": headers}
    _drive(lambda: middleware(scope, receive, send))
    status = sent[0]["status"] if sent else None
    return app, status, sent


def test_chunked_body_over_cap_rejected(monkeypatch):
    app, status, _ = _run_case(
        [{"type": "http.request", "body": b"123456", "more_body": True},
         {"type": "http.request", "body": b"789012", "more_body": False}],
        headers=[],  # chunked: no Content-Length at all
        cap=10, monkeypatch=monkeypatch)
    assert status == 413
    assert not app.called


def test_lying_content_length_still_capped_by_actual_bytes(monkeypatch):
    app, status, _ = _run_case(
        [{"type": "http.request", "body": b"0123456789X", "more_body": False}],
        headers=[(b"content-length", b"2")],  # claims 2, sends 11
        cap=10, monkeypatch=monkeypatch)
    assert status == 413
    assert not app.called


def test_content_length_fast_path_rejected(monkeypatch):
    app, status, _ = _run_case(
        [{"type": "http.request", "body": b"", "more_body": False}],
        headers=[(b"content-length", b"99999")],
        cap=10, monkeypatch=monkeypatch)
    assert status == 413
    assert not app.called


def test_chunked_body_under_cap_replayed_intact(monkeypatch):
    app, status, sent = _run_case(
        [{"type": "http.request", "body": b"ab", "more_body": True},
         {"type": "http.request", "body": b"cd", "more_body": False}],
        headers=[], cap=10, monkeypatch=monkeypatch)
    assert status == 200
    assert app.called and app.body == b"abcd"
    # hardening headers still applied on the way out
    header_names = {k.lower() for k, _ in sent[0].get("headers", [])}
    assert b"x-content-type-options" in header_names


def test_empty_body_passes_through(monkeypatch):
    app, status, _ = _run_case(
        [{"type": "http.request", "body": b"", "more_body": False}],
        headers=[], cap=10, monkeypatch=monkeypatch)
    assert status == 200
    assert app.called and app.body == b""


# ── 4. Dockerfile failures are loud, not swallowed ──────────────────────────


def test_dockerfile_does_not_swallow_startup_failures():
    dockerfile = Path(__file__).resolve().parents[2] / "backend" / "Dockerfile"
    text = dockerfile.read_text(encoding="utf-8")
    cmd_lines = [ln for ln in text.splitlines() if ln.startswith("CMD")]
    assert cmd_lines, "backend Dockerfile must define a startup CMD"
    # (comments may mention the old pattern; the executed CMD must not)
    assert all("|| true" not in ln for ln in cmd_lines), cmd_lines
    assert "WARNING" in text
