import asyncio
import logging
import os  # Batch 79: keep-alive self-ping
import time  # Batch 87: auth-gate cache clock
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator, Set

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.core.logging import configure_logging, get_logger

configure_logging()

logger = get_logger("newsintel")


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    from app.core.config import validate_runtime_settings
    for problem in validate_runtime_settings():
        logger.warning("insecure setting: %s", problem)
    # Batch 44: starter cameras (HK snapshots + Caltrans HLS video)
    # seed idempotently on every boot, so a deploy never needs a
    # manual seed step. Lazy import avoids cycles; any failure is
    # non-fatal and the API still serves.
    try:
        from app.core.database import AsyncSessionLocal, check_db_connection

        if await check_db_connection():
            from seed_sources import _seed_cameras

            async with AsyncSessionLocal() as session:
                await _seed_cameras(session)
                await session.commit()
            # Batch 45: one-time ARGUS world-camera import runs in the
            # background (streams the 229k dataset once, priority
            # countries only); a no-op once the source has cameras.
            async def _argus_bg() -> None:
                try:
                    from argus_import import import_argus_cameras

                    async with AsyncSessionLocal() as session:
                        inserted = await import_argus_cameras(session)
                    logger.info("argus import inserted %s cameras", inserted)
                except Exception:
                    logger.warning("argus import failed; continuing", exc_info=True)

            _app.state.argus_import_task = asyncio.create_task(_argus_bg())

            # Batch 68: managed news/social sources reconcile on boot
            # (insert-if-absent only), so new outlets/channels appear
            # on deploy without a manual seed step.
            async def _managed_bg() -> None:
                try:
                    from seed_sources import _seed_managed_sources

                    async with AsyncSessionLocal() as session:
                        await _seed_managed_sources(session)
                        await session.commit()
                    logger.info("managed news/social sources reconciled")
                except Exception:
                    logger.warning("managed source seed failed; continuing", exc_info=True)

            _app.state.managed_seed_task = asyncio.create_task(_managed_bg())

            # Batch 68: one-time Digitraffic (Finland) weather-camera
            # import in the background; a no-op once the source has
            # cameras (see digitraffic_import.py).
            async def _digitraffic_bg() -> None:
                # Batch 70: up to 3 rounds 5 minutes apart — a cold-start
                # or network-transient failure must not lose the import
                # for the whole deployment lifetime. The importer itself
                # no-ops once the source has cameras, so retrying is safe.
                for _round in range(3):
                    try:
                        from digitraffic_import import import_digitraffic_cameras

                        async with AsyncSessionLocal() as session:
                            inserted_dt = await import_digitraffic_cameras(session)
                        logger.info("digitraffic import inserted %s cameras (round %s)",
                                    inserted_dt, _round + 1)
                        if inserted_dt:
                            break
                    except Exception:
                        logger.warning("digitraffic import round %s failed; continuing",
                                       _round + 1, exc_info=True)
                    if _round < 2:
                        await asyncio.sleep(300)

            _app.state.digitraffic_task = asyncio.create_task(_digitraffic_bg())
    except Exception:
        logger.warning("starter camera seed on boot failed; continuing", exc_info=True)
    # Batch 79: keep-alive self-ping — Render free web services spin down
    # after 15 minutes without inbound HTTP traffic. Every 9 minutes we
    # GET our own public /api/v1/health (RENDER_EXTERNAL_URL is injected
    # by Render; absent locally = no-op), and the frontend URL when
    # FRONTEND_PUBLIC_URL is set, so neither service ever sleeps.
    async def _keepalive_bg() -> None:
        base = os.environ.get("RENDER_EXTERNAL_URL", "").rstrip("/")
        targets = [f"{base}/api/v1/health"] if base else []
        frontend_url = os.environ.get("FRONTEND_PUBLIC_URL", "").rstrip("/")
        if frontend_url:
            targets.append(f"{frontend_url}/api/v1/health")
        if not targets:
            return
        import httpx

        while True:
            await asyncio.sleep(540)
            for url in targets:
                try:
                    async with httpx.AsyncClient(timeout=30) as client:
                        await client.get(url)
                except Exception:
                    pass

    _app.state.keepalive_task = asyncio.create_task(_keepalive_bg())

    scheduler_started = False
    if settings.enable_scheduler:
        from app.services.scheduler import start_scheduler, stop_scheduler
        start_scheduler()
        scheduler_started = True
    try:
        yield
    finally:
        _ka_task = getattr(_app.state, "keepalive_task", None)  # Batch 79
        if _ka_task:
            _ka_task.cancel()
        if scheduler_started:
            await stop_scheduler()
        # Return pooled connections explicitly at shutdown — otherwise the
        # GC reaps them and logs SAWarning noise on every redeploy.
        from app.core.database import engine
        await engine.dispose()


app = FastAPI(title=settings.project_name, version=settings.version, lifespan=lifespan)


class SecurityMiddleware:
    """ASGI middleware (HTTP only): response hardening headers + body-size cap.

    WebSocket scopes pass through untouched. Authentication is Bearer-header
    based (no cookies), so no CSRF token machinery is required.

    The body cap is enforced on the actual streamed bytes, not only on the
    Content-Length header: chunked requests carry no Content-Length and
    previously bypassed the cap entirely (unbounded body -> memory DoS).
    Bodies up to the cap are buffered once and replayed to the app.
    """

    def __init__(self, app):
        self.app = app

    @staticmethod
    async def _reject_too_large(send) -> None:
        body = b'{"detail":"Request body too large"}'
        await send({"type": "http.response.start", "status": 413,
                    "headers": [(b"content-type", b"application/json"),
                                (b"content-length", str(len(body)).encode())]})
        await send({"type": "http.response.body", "body": body})

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = {k.lower(): v for k, v in scope.get("headers", [])}
        length = headers.get(b"content-length")
        if length is not None:
            try:
                if int(length) > settings.max_request_body_bytes:
                    await self._reject_too_large(send)
                    return
            except ValueError:
                pass  # fall through to counted buffering below

        async def send_with_headers(message):
            if message["type"] == "http.response.start":
                hdrs = [(k.lower(), v) for k, v in message.get("headers", [])]
                present = {k for k, _ in hdrs}
                extra = [
                    (b"x-content-type-options", b"nosniff"),
                    (b"referrer-policy", b"no-referrer"),
                    (b"x-frame-options", b"DENY"),
                    (b"content-security-policy", b"default-src 'none'; frame-ancestors 'none'; base-uri 'none'"),
                ]
                if settings.hsts_enabled:
                    extra.append((b"strict-transport-security", b"max-age=31536000; includeSubDomains"))
                hdrs.extend((k, v) for k, v in extra if k not in present)
                message = {**message, "headers": hdrs}
            await send(message)

        # Count the real bytes: chunked transfer encoding has no
        # Content-Length, and a Content-Length under the cap can lie.
        max_bytes = settings.max_request_body_bytes
        chunks: list[bytes] = []
        total = 0
        pending: list[dict] = []
        buffered_body: bytes | None = None
        while True:
            message = await receive()
            if message["type"] != "http.request":
                # e.g. http.disconnect mid-body: replay this message to
                # the app first, then delegate to the real receive.
                pending.append(message)
                break
            chunk = message.get("body", b"")
            total += len(chunk)
            if total > max_bytes:
                await self._reject_too_large(send)
                return
            chunks.append(chunk)
            if not message.get("more_body"):
                buffered_body = b"".join(chunks)
                break

        replayed_body = False

        async def receive_with_replay():
            nonlocal replayed_body
            if pending:
                return pending.pop(0)
            if buffered_body is not None and not replayed_body:
                replayed_body = True
                return {"type": "http.request", "body": buffered_body,
                        "more_body": False}
            return await receive()

        await self.app(scope, receive_with_replay, send_with_headers)


class AuthGateMiddleware:
    """Part 22 login-first gate (ASGI, HTTP only).

    Every /api/v1 route except health + auth-entry (login/register/
    refresh/password-reset) requires a valid access token belonging to an
    APPROVED, ACTIVE account — checked against the DB on each request so
    pending/rejected/suspended accounts lose access immediately, even
    with an unexpired token. Accounts flagged must_change_password may
    only reach the account-self-service endpoints until they rotate
    their password. WebSocket scopes pass through (the WS handler does
    its own optional-token validation for private channels).
    """

    _EXEMPT_EXACT = {"/api/v1/health", "/api/v1/health/ready", "/health"}
    _EXEMPT_PREFIXES = (
        "/api/v1/auth/login",
        "/api/v1/auth/register",
        "/api/v1/auth/registration-policy",  # Batch 85
        "/api/v1/auth/refresh",
        "/api/v1/auth/password-reset",
    )
    _MUST_CHANGE_ALLOWED = (
        "/auth/me",
        "/auth/logout",
        "/auth/change-password",
        "/auth/refresh",
        "/auth/password-reset/confirm",
    )
    _user_cache: dict = {}  # Batch 87: user_id -> (monotonic_expiry, status, is_active, must_change)

    def __init__(self, app):
        self.app = app

    @classmethod
    def _is_exempt(cls, path: str) -> bool:
        if path in cls._EXEMPT_EXACT:
            return True
        return any(path == p or path.startswith(p + "/")
                   for p in cls._EXEMPT_PREFIXES)

    @staticmethod
    async def _reject(send, status_code: int, payload: dict):
        import json as _json
        body = _json.dumps(payload).encode()
        await send({"type": "http.response.start", "status": status_code,
                    "headers": [(b"content-type", b"application/json"),
                                (b"content-length", str(len(body)).encode()),
                                (b"www-authenticate", b"Bearer")]})
        await send({"type": "http.response.body", "body": body})

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        path = scope.get("path", "")
        prefix = settings.api_v1_str.rstrip("/")
        if scope.get("method") == "OPTIONS" or not (
                path == prefix or path.startswith(prefix + "/")):
            await self.app(scope, receive, send)
            return
        if self._is_exempt(path):
            await self.app(scope, receive, send)
            return

        headers = {k.lower(): v for k, v in scope.get("headers", [])}
        auth = headers.get(b"authorization", b"").decode("latin-1")
        token = auth[7:].strip() if auth.lower().startswith("bearer ") else ""
        if not token:
            await self._reject(send, 401, {"detail": "Not authenticated"})
            return
        from app.core.security import decode_token
        payload = decode_token(token)
        if payload is None or payload.get("type") != "access":
            await self._reject(send, 401, {"detail": "Could not validate credentials"})
            return
        try:
            user_id = int(payload.get("sub"))
        except (TypeError, ValueError):
            await self._reject(send, 401, {"detail": "Could not validate credentials"})
            return
        # Batch 87: the gate looked the user up in the DB on EVERY request.
        # Under load/pool pressure that alone surfaced platform-wide as
        # 503 "Authentication unavailable" (chat included) while the user's
        # internet was fine. Now: 30s positive-only cache + one retry.
        # Per-endpoint get_current_user still hits the DB fresh, so real
        # authorization/roles are unaffected — this only smooths the
        # gate's status checks against transient pool exhaustion.
        _now_mono = time.monotonic()
        _cached = AuthGateMiddleware._user_cache.get(user_id)
        account_status, is_active, must_change = None, False, False
        if _cached and _cached[0] > _now_mono:
            _exp, account_status, is_active, must_change = _cached
        else:
            user = None
            _db_ok = False
            for _attempt in range(2):
                try:
                    from sqlalchemy import select

                    from app.core.database import AsyncSessionLocal
                    from app.db.models import User
                    async with AsyncSessionLocal() as session:
                        user = (await session.execute(select(User).where(
                            User.id == user_id))).scalar_one_or_none()
                    _db_ok = True
                    break
                except Exception:
                    logger.warning("auth gate user lookup failed (attempt %s)",
                                   _attempt + 1, exc_info=True)
                    if _attempt == 0:
                        await asyncio.sleep(0.25)
            if not _db_ok:
                await self._reject(send, 503, {"detail": "Authentication unavailable"})
                return
            if user is None:
                AuthGateMiddleware._user_cache.pop(user_id, None)
                await self._reject(send, 401, {"detail": "Could not validate credentials"})
                return
            is_active = bool(user.is_active)
            account_status = getattr(user, "account_status", None) or (
                "active" if is_active else "suspended")
            must_change = bool(getattr(user, "must_change_password", False))
            AuthGateMiddleware._user_cache[user_id] = (
                _now_mono + 30, account_status, is_active, must_change)
        if account_status != "active" or not is_active:
            detail = {
                "pending": "Account pending admin approval",
                "rejected": "Account registration rejected",
                "suspended": "Account suspended",
            }.get(account_status, "Account not active")
            await self._reject(send, 403, {"detail": detail})
            return
        if must_change:  # Batch 87
            suffix = path[len(prefix):] if path.startswith(prefix) else path
            if not any(suffix == s or suffix.startswith(s + "/")
                       for s in self._MUST_CHANGE_ALLOWED):
                await self._reject(send, 403, {
                    "detail": "Password change required",
                    "code": "password_change_required",
                })
                return
        await self.app(scope, receive, send)


app.add_middleware(SecurityMiddleware)

from app.core.rate_limit import RateLimitMiddleware  # noqa: E402

app.add_middleware(RateLimitMiddleware)

# Part 22 gate sits between CORS (outermost, added below) and rate limiting:
# preflight is answered by CORS before the gate ever runs.
app.add_middleware(AuthGateMiddleware)


@app.exception_handler(Exception)
async def unhandled_exception_handler(_request, exc: Exception):
    # Log server-side; never leak internals/stack traces to clients.
    logger.exception("unhandled error: %s", type(exc).__name__)
    from fastapi.responses import JSONResponse
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})


# CORS: explicit origins only (from settings); never wildcard with credentials.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.backend_cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "Accept"],
)

# API routers
from app.api.v1 import health as health_router
from app.api.v1 import json_sources as json_sources_router
from app.api.v1 import auth as auth_router
from app.api.v1 import meta as meta_router
from app.api.v1 import news as news_router
from app.api.v1 import sources as sources_router
from app.api.v1 import stats as stats_router
from app.api.v1 import media as media_router
from app.api.v1 import monitoring as monitoring_router
from app.api.v1 import cameras as cameras_router
from app.api.v1 import social as social_router
from app.api.v1 import entities as entities_router
from app.api.v1 import events as events_router
from app.api.v1 import ai as ai_router
from app.api.v1 import map as map_router
from app.api.v1 import alerts as alerts_router
from app.api.v1 import reports as reports_router
from app.api.v1 import satellites as satellites_router
from app.api.v1 import correlation as correlation_router
from app.api.v1 import geo as geo_router
from app.api.v1 import live as live_router
from app.core.ws import news_hub

app.include_router(health_router.router, prefix=settings.api_v1_str)
app.include_router(auth_router.router, prefix=settings.api_v1_str)
app.include_router(news_router.router, prefix=settings.api_v1_str)
app.include_router(sources_router.router, prefix=settings.api_v1_str)
app.include_router(json_sources_router.router, prefix=settings.api_v1_str)
app.include_router(cameras_router.router, prefix=settings.api_v1_str)
app.include_router(satellites_router.router, prefix=settings.api_v1_str)
app.include_router(stats_router.router, prefix=settings.api_v1_str)
app.include_router(social_router.router, prefix=settings.api_v1_str)
app.include_router(media_router.router, prefix=settings.api_v1_str)
app.include_router(monitoring_router.router, prefix=settings.api_v1_str)
app.include_router(meta_router.router, prefix=settings.api_v1_str)
app.include_router(entities_router.router, prefix=settings.api_v1_str)
app.include_router(events_router.router, prefix=settings.api_v1_str)
app.include_router(ai_router.router, prefix=settings.api_v1_str)
app.include_router(map_router.router, prefix=settings.api_v1_str)
app.include_router(alerts_router.router, prefix=settings.api_v1_str)
app.include_router(alerts_router.notif_router, prefix=settings.api_v1_str)
app.include_router(reports_router.router, prefix=settings.api_v1_str)
app.include_router(correlation_router.router, prefix=settings.api_v1_str)
app.include_router(live_router.router, prefix=settings.api_v1_str)
app.include_router(geo_router.router, prefix=settings.api_v1_str)


# --- WebSocket: live activity feed (optional ?token= for user-specific events) ---
@app.websocket("/ws/news")
async def websocket_news(websocket: WebSocket):
    await websocket.accept()
    user_id = None
    token = websocket.query_params.get("token")
    if token:
        from app.core.security import decode_token
        payload = decode_token(token) or {}
        # Only access tokens may subscribe to private channels; the user
        # must still exist and be active (identity from verified token).
        if payload.get("type") == "access":
            sub = payload.get("sub")
            try:
                candidate = int(sub) if sub is not None else None
            except (TypeError, ValueError):
                candidate = None
            if candidate is not None:
                from sqlalchemy import select

                from app.core.database import AsyncSessionLocal
                from app.db.models import User
                async with AsyncSessionLocal() as session:
                    db_user = (await session.execute(select(User).where(
                        User.id == candidate))).scalar_one_or_none()
                if db_user is not None and db_user.is_active:
                    user_id = candidate
    if not await news_hub.register(websocket, user_id=user_id):
        await websocket.close(code=1013)  # try again later (per-user cap)
        return
    logger.info("websocket connected user_id=%s", user_id)
    # Batch 87: application heartbeat. Before this the handler blocked on
    # receive_text() forever and the client sent nothing — proxies/NAT
    # silently drop idle sockets within minutes, the badge strobed
    # live→disconnected→live, and half-open corpses ate the per-user
    # connection cap (5) so reconnects were refused with 1013. Now the
    # server pings every WS_PING_SECONDS; the client answers "pong" and
    # a dead socket is detected (and unregistered) within one cycle.
    import app.core.ws as _wsmod

    _recv_task = asyncio.create_task(websocket.receive_text())
    try:
        while True:
            _done, _pending = await asyncio.wait(
                {_recv_task}, timeout=_wsmod.WS_PING_SECONDS)
            if _recv_task in _done:
                _recv_task.result()  # raises WebSocketDisconnect when closed
                _recv_task = asyncio.create_task(websocket.receive_text())
            else:
                try:  # Batch 90: a stuck send must not stall the heartbeat loop
                    await asyncio.wait_for(
                        websocket.send_json({"type": "ping"}), timeout=15)
                except Exception:
                    break
    except WebSocketDisconnect:
        logger.info("websocket disconnected")
    except Exception:
        logger.info("websocket loop ended", exc_info=True)
    finally:
        _recv_task.cancel()
        await news_hub.unregister(websocket)


@app.get("/")
async def root():
    return {"message": f"{settings.project_name} API", "version": settings.version}
