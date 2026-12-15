"""Rate limiting (Phase 7, Task 4).

Fixed-window limits keyed by client IP and operation category.
Redis-backed when Redis is reachable (works across workers); falls back
to a process-local in-memory limiter otherwise, so limits still apply
in single-process deployments. Client IP comes from the connection
peer unless `trust_proxy_headers` is enabled (only then is
X-Forwarded-For honored, for deployments behind a trusted proxy).
"""
import time

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)

_mem: dict[str, tuple[int, float]] = {}


def client_ip(scope) -> str:
    if settings.trust_proxy_headers:
        for key, value in scope.get("headers", []):
            if key.lower() == b"x-forwarded-for":
                ip = value.decode("latin-1").split(",")[0].strip()
                if ip:
                    return ip
    client = scope.get("client")
    return client[0] if client else "unknown"


def categorize(method: str, path: str) -> tuple[str, int, int] | None:
    """Return (category, limit, window_seconds) or None to skip."""
    if path.startswith(("/health", "/api/v1/health")) or method == "OPTIONS":
        return None
    if path.endswith("/auth/login"):
        return "login", settings.rate_limit_login_per_minute, 60
    if path.endswith("/auth/register"):
        return "register", settings.rate_limit_register_per_hour, 3600
    expensive_prefixes = (
        "/api/v1/ai/process", "/api/v1/ai/chat", "/api/v1/ai/summarize",
        "/api/v1/ai/translate", "/api/v1/ai/analyze",
        "/api/v1/social/collect", "/api/v1/reports/generate",
    )
    if method == "POST" and (path.startswith(expensive_prefixes)
                             or (path.startswith("/api/v1/sources/")
                                 and path.endswith("/collect"))
                             or (path.startswith("/api/v1/monitoring/")
                                 and path.endswith("/run"))):
        return "expensive", settings.rate_limit_expensive_per_minute, 60
    if "/export/" in path and method == "GET":
        return "expensive", settings.rate_limit_expensive_per_minute, 60
    return "default", settings.rate_limit_default_per_minute, 60


async def _hit_redis(key: str, limit: int, window: int) -> int | None:
    """Returns count after increment, or None when Redis is unavailable."""
    try:
        from app.core.redis_client import get_redis
        client = await get_redis()
        pipe = client.pipeline()
        pipe.incr(key)
        pipe.expire(key, window, nx=True)
        count, _ = await pipe.execute()
        return int(count)
    except Exception:
        return None


def _hit_memory(key: str, limit: int, window: int) -> int:
    now = time.time()
    count, reset_at = _mem.get(key, (0, now + window))
    if now >= reset_at:
        count, reset_at = 0, now + window
    count += 1
    if len(_mem) > 10000:  # lazy bound on growth
        for stale in [k for k, (_, exp) in _mem.items() if exp <= now]:
            _mem.pop(stale, None)
    _mem[key] = (count, reset_at)
    return count


async def check(scope) -> int | None:
    """Return Retry-After seconds when limited, else None."""
    if not settings.rate_limit_enabled:
        return None
    method = scope.get("method", "GET")
    path = scope.get("path", "")
    cat = categorize(method, path)
    if cat is None:
        return None
    category, limit, window = cat
    if limit <= 0:
        return None
    key = f"rl:{category}:{client_ip(scope)}"
    count = await _hit_redis(key, limit, window)
    if count is None:
        count = _hit_memory(key, limit, window)
    if count > limit:
        return window
    return None


class RateLimitMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        retry_after = await check(scope)
        if retry_after is not None:
            body = b'{"detail":"Too many requests"}'
            await send({"type": "http.response.start", "status": 429,
                        "headers": [(b"content-type", b"application/json"),
                                    (b"content-length", str(len(body)).encode()),
                                    (b"retry-after", str(retry_after).encode())]})
            await send({"type": "http.response.body", "body": body})
            return
        await self.app(scope, receive, send)
