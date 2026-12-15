# PART51 — Issue B: /health/ready 401 Security Review

## Executive Summary

`GET /api/v1/health/ready` returns `401` without authentication because the `AuthGateMiddleware` exempts only the exact paths `/api/v1/health` and `/health`. The readiness endpoint is not in the exempt list. **The endpoint itself is already sanitized** — it returns only component names, boolean health flags, and static detail strings. It does not expose credentials, connection strings, hostnames, ports, versions of dependencies, or any infrastructure secrets. The safest fix is to **exempt `/api/v1/health/ready` in the AuthGateMiddleware**, matching the treatment of `/api/v1/health`, *because* the response content is non-sensitive. A secondary consideration (least-privilege) is to restrict it to internal callers via network policy or a dedicated healthcheck token, but given the sanitized payload and the local-loopback deployment, public-but-sanitized is acceptable and operationally standard for readiness probes.

## Evidence — AuthGateMiddleware

File: `/backend/app/main.py` (lines 82–194), class `AuthGateMiddleware`.

```python
_EXEMPT_EXACT = {"/api/v1/health", "/health"}
_EXEMPT_PREFIXES = (
    "/api/v1/auth/login",
    "/api/v1/auth/register",
    "/api/v1/auth/refresh",
    "/api/v1/auth/password-reset",
)
```

```python
@classmethod
def _is_exempt(cls, path: str) -> bool:
    if path in cls._EXEMPT_EXACT:
        return True
    return any(path == p or path.startswith(p + "/")
               for p in cls._EXEMPT_PREFIXES)
```

The middleware intercepts every HTTP request whose path is under `settings.api_v1_str` (i.e. `/api/v1/...`). If the path is not exempt, it requires a valid Bearer access token belonging to an APPROVED, ACTIVE account, verified against the DB on each request. Failure → `401 {"detail": "Not authenticated"}` or `{"detail": "Could not validate credentials"}`.

`/api/v1/health/ready`:
- is under `/api/v1/` → intercepted.
- is **not** in `_EXEMPT_EXACT` (only the exact string `/api/v1/health` is).
- is **not** under any `_EXEMPT_PREFIXES` entry.
- therefore requires auth → `401`.

This is an omission, not an intentional security design: the liveness endpoint (`/health`) was explicitly exempted, but its sibling readiness endpoint was not added. Whether that omission was deliberate (readiness considered sensitive) or accidental is indistinguishable from the code alone; the security review below evaluates the payload and recommends the correct treatment.

## Evidence — Health Route Definitions

File: `/backend/app/api/v1/health.py`

```python
router = APIRouter(tags=["health"])

@router.get("/health", response_model=HealthResponse)
async def health_check():
    return HealthResponse(
        status="ok",
        version=settings.version,
        environment=settings.environment,
    )

@router.get("/health/ready", response_model=ReadinessResponse)
async def readiness_check():
    db_healthy = await check_db_connection()
    redis_healthy = await check_redis_connection()

    checks = [
        ReadinessCheck(name="database", healthy=db_healthy,
                       detail="PostgreSQL connection" if db_healthy else "Failed to connect"),
        ReadinessCheck(name="redis", healthy=redis_healthy,
                       detail="Redis connection" if redis_healthy else "Failed to connect"),
    ]

    overall = all(c.healthy for c in checks)

    return ReadinessResponse(
        status="ready" if overall else "not_ready",
        checks=checks,
        version=settings.version,
    )
```

The schemas (`HealthResponse`, `ReadinessCheck`, `ReadinessResponse` in `/backend/app/schemas/common.py`) contain only: `status` (string), `version` (app version), `environment` (liveness only), and per-check `name` / `healthy` (bool) / `detail` (static string). No dependencies beyond `check_db_connection` / `check_redis_connection`, which return booleans (their internal failure handling swallows exceptions; see `/backend/app/core/database.py` and `redis_client.py` — only `True`/`False` propagate to the response).

## Authentication Dependencies

The health router has **no** auth dependency (`Depends`) on either handler. The only gate is the middleware. So the current `401` comes exclusively from `AuthGateMiddleware`, not from a route-level dependency. Exempting the path in the middleware is sufficient and precise; no route change is strictly required (though for defense-in-depth the readiness handler could also be left without auth deps — which it already is).

## Readiness Response Contents — Sensitivity Analysis

| Field | Value | Sensitive? |
|-------|-------|-----------|
| `status` | `"ready"` / `"not_ready"` | No — binary readiness signal; this is the *purpose* of a readiness probe |
| `checks[].name` | `"database"`, `"redis"` | Minimal — reveals that the app uses PostgreSQL and Redis. This is already evident from public docs/architecture and from the `/api/v1/health` environment field. Low sensitivity. |
| `checks[].healthy` | `true` / `false` | No — the probe's intended signal |
| `checks[].detail` | `"PostgreSQL connection"` / `"Failed to connect"` (static strings) | No — no host, port, user, DB name, error text, or stack trace is included |
| `version` | app version string (e.g. `0.1.0`) | Already exposed by the exempt `/api/v1/health` endpoint and by `GET /` |

**Not present in the response**: database credentials, connection strings (DSN/JDBC URL), hostnames, IP addresses, ports, usernames, table/schema names, Redis host/port/password, exception messages, stack traces, environment variables, or filesystem paths.

**Conclusion**: The readiness payload is **sanitized by construction**. Making it public leaks only (a) that PostgreSQL and Redis are in use (not secret) and (b) their up/down state (the intended probe signal). This is the standard, accepted tradeoff for every readiness/liveness endpoint in Kubernetes, Docker healthchecks, and load balancers.

## Options Analysis

### Option 1 — Public but sanitized (recommended)

Add `"/api/v1/health/ready"` to `_EXEMPT_EXACT` in `AuthGateMiddleware`.

- **Pros**: Enables unauthenticated probes (Docker `HEALTHCHECK`, k8s `readinessProbe`, nginx upstream checks, operator `curl`) without embedding credentials anywhere. Matches the existing treatment of `/api/v1/health`. Payload is already sanitized. No new secrets to manage or rotate.
- **Cons**: An unauthenticated caller learns DB/Redis up/down state. This is information an attacker could use for timing, but it is a minimal signal and is the endpoint's reason to exist. Accepted risk in virtually all production systems.
- **Security impact**: Negligible. No credentials, no internals. Does not weaken authentication for any data-bearing endpoint.

### Option 2 — Authenticated (current behavior)

Keep the middleware gate; probes must present a valid access token.

- **Pros**: Zero information disclosure to unauthenticated callers.
- **Cons**: Operationally broken for its intended purpose. A readiness probe by definition runs before/independent of user auth flows. Requiring a user Bearer token means the probe needs a service account whose token must be stored wherever the probe runs (Docker healthcheck config, k8s secret) — creating a credential-management problem that is *worse* than the disclosure it prevents. It also means Docker/k8s cannot use this endpoint, defeating readiness semantics. The current state functions only because operators call it manually with a user token.

### Option 3 — Internally accessible only (network-restricted)

Exempt the path in the middleware **and** restrict reachability so only internal callers can hit it (e.g., the backend port is not published to the host/LAN in production; only the frontend/nginx on the same Docker network can call it; or bind the health route to a separate internal-only listener).

- **Pros**: Defense-in-depth — combines sanitized payload with network-layer restriction.
- **Cons**: In the current local topology the backend **is** published (`8000:8000`) for direct browser CORS access, so network restriction alone is not currently achievable without topology change. Implementing a separate internal listener is a larger change (new port/app or ASGI scope routing). Proportionality: for a sanitized boolean probe, this is over-engineering.
- **Verdict**: Ideal in a future hardened production topology (backend not published, nginx-only ingress), but not required to safely resolve Issue B now. If the production topology is adopted (backend unpublished), Option 3 is achieved for free by simply exempting the path — the endpoint becomes unreachable externally regardless.

## Recommendation

**Option 1 now, with Option 3 as the production end-state**:

1. Add `"/api/v1/health/ready"` to `AuthGateMiddleware._EXEMPT_EXACT` in `/backend/app/main.py`.
2. Do **not** change the readiness handler or its response model — it is already sanitized. (Optional hardening, not required: keep `detail` strings static as they are; never interpolate exception text.)
3. In the production topology, ensure the backend port is not published to the host/public interface (nginx-only ingress on the internal network). This automatically restricts `/health/ready` to internal callers.
4. Do **not** disable authentication globally, and do not add any prefix exemption broader than the exact path (e.g., do not exempt `/api/v1/health/` as a prefix — only the two exact strings `/api/v1/health` and `/api/v1/health/ready`).

### Minimal patch (proposed, not applied)

```python
# backend/app/main.py, AuthGateMiddleware
_EXEMPT_EXACT = {"/api/v1/health", "/api/v1/health/ready", "/health"}
```

One line. No route, schema, dependency, or config change. No new image necessarily — actually, this is a Python source change inside the backend image, so **a backend image rebuild is required** for the change to take effect in the running container (the module is loaded at container start from the image filesystem). There is no runtime mount in the local topology.

### Expected behavior after fix

| Request | Before | After |
|---------|--------|-------|
| `GET /api/v1/health` (no auth) | `200` | `200` (unchanged) |
| `GET /api/v1/health/ready` (no auth) | `401` | `200` with sanitized checks |
| `GET /api/v1/health/ready` (valid token) | `200` | `200` (unchanged) |
| Any other `/api/v1/*` (no auth) | `401` | `401` (unchanged) |

### Rollback

Revert the one-line change and rebuild/redeploy the backend image. Or, without a rebuild, there is no runtime toggle — the exempt set is a class attribute, not env-configurable. Rollback = previous image tag.

## Files Involved

| File | Change |
|------|--------|
| `backend/app/main.py` | Add `"/api/v1/health/ready"` to `_EXEMPT_EXACT` (line 95) |
| `backend/app/api/v1/health.py` | No change required (already sanitized; no auth dep) |
| `backend/app/schemas/common.py` | No change required |
| `docker-compose.local.yml` / prod compose | No change for Option 1; for Option 3 end-state, unpublish backend port in prod |
