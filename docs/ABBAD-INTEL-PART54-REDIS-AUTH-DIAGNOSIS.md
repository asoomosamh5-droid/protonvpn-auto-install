# PART54 — Redis AUTH Mismatch: Read-Only Diagnosis Report

## Executive Summary

**Root cause:** Redis server (`newsintel_redis`) is configured with **no authentication required** (`requirepass` empty, ACL default user `on nopass`), but the backend container (`newsintel_backend`) is configured with a `REDIS_PASSWORD` via `.env.production.local` and attempts to authenticate on every connection. The Redis server rejects the `AUTH` command, causing `check_redis_connection()` to return `False` and the readiness probe to report `Redis: not_ready`.

**Impact:** Readiness probe reports `"status": "not_ready"` (HTTP 200 contract maintained). No functional impact on other backend features confirmed — Redis may be used for caching/sessions/rate-limiting but those code paths were not tested in this read-only phase.

---

## 1. Evidence Collection

### 1.1 Redis Server Configuration (inside `newsintel_redis`)

| Setting | Value | Source |
|---------|-------|--------|
| `requirepass` | *(empty)* | `redis-cli CONFIG GET requirepass` |
| ACL default user | `user default on nopass sanitize-payload ~* &* +@all` | `redis-cli ACL LIST` |
| Config file | None (default config) | `redis-server` startup log: `no config file specified` |
| Authentication mechanism | **None** — no password, no ACL auth for default user | — |

**Conclusion:** Redis does **not** require authentication. Any `AUTH` command sent by a client will fail with:
```
AuthenticationError('AUTH <password> called without any password configured for the default user. Are you sure your configuration is correct?')
```

### 1.2 Backend Redis Connection Configuration

| Component | Value | Source |
|-----------|-------|--------|
| `settings.redis_host` | `redis` (from compose override `REDIS_HOST=redis`) | `docker exec env \| grep REDIS_HOST` |
| `settings.redis_port` | `6379` (from compose override `REDIS_PORT=6379`) | `docker exec env \| grep REDIS_PORT` |
| `settings.redis_password` | `ccab1aff2d68b6fe205b4af839bce560e23d39b9d03a6b8e` (from `.env.production.local`) | `docker exec env \| grep REDIS_PASSWORD` |
| `settings.redis_url` (computed property) | `redis://:ccab1aff2d68b6fe205b4af839bce560e23d39b9d03a6b8e@redis:6379/0` | `python -c "from app.core.config import settings; print(settings.redis_url)"` |
| Redis client init | `redis.from_url(settings.redis_url, encoding="utf-8", decode_responses=True)` | `backend/app/core/redis_client.py:13` |
| Actual client connection kwargs | `{'host': 'redis', 'port': 6379, 'db': 0, 'password': 'ccab1aff...', ...}` | `docker exec python -c "from app.core.redis_client import get_redis; ..."` |

**Conclusion:** Backend constructs a Redis URL **with password** and the `redis-py` client sends `AUTH <password>` on connection.

### 1.3 Docker Compose & Environment Files

| File / Location | Redis-relevant Configuration |
|-----------------|------------------------------|
| `docker-compose.local.yml` (backend service) | `env_file: .env.production.local` + `environment: REDIS_HOST=redis, REDIS_PORT=6379` |
| `.env.production.local` (loaded via `env_file`) | `REDIS_PASSWORD=ccab1aff2d68b6fe205b4af839bce560e23d39b9d03a6b8e` |
| `.env` (project root, loaded by `Settings` default) | `REDIS_PASSWORD=` (empty) |

**Key observation:** The backend container receives `REDIS_PASSWORD` from **`.env.production.local`** via the `env_file` directive. The `.env` file in the project root has `REDIS_PASSWORD=` empty, but the container env shows the password from `.env.production.local` — confirming the compose `env_file` override takes precedence.

### 1.4 Redis Container History

- Redis container (`newsintel_redis`) started with **no config file** and **no `requirepass`** (default Redis 7 behavior).
- No `docker run --requirepass` or `redis.conf` with `requirepass` was used.
- The Redis data volume (`newsintel_redis_data`) is external and was created in a prior phase (OA-07) — Redis was never configured with authentication in its current lifecycle.
- The `.env.production.local` file was created with a generated `REDIS_PASSWORD` (template instructs `openssl rand -hex 24`) but Redis itself was never configured to use it.

### 1.5 Network Topology

- Redis (`newsintel_redis`) is on external network `newsintel_data`.
- Backend (`newsintel_backend`) is also on `newsintel_data`.
- No other services on `newsintel_data` besides backend, db, redis.
- Frontend is **not** on `newsintel_data` (only on `newsintel_newsintel_net`).
- Only the backend connects to Redis.

### 1.6 Readiness Probe Behavior

- `GET /api/v1/health/ready` → calls `check_redis_connection()` → `await client.ping()` → sends `AUTH` → fails → returns `False`.
- Response: `{"status": "not_ready", "checks": [{"name": "database", "healthy": true, ...}, {"name": "redis", "healthy": false, "detail": "Failed to connect"}], "version": "0.1.0"}` — HTTP 200, payload sanitized (no secrets exposed).

---

## 2. Root Cause Classification

| Category | Assessment |
|----------|------------|
| **Password mismatch** | ❌ No — Redis has **no password configured**; backend sends one anyway. |
| **ACL username mismatch** | ❌ No — default user is `default` with `nopass`. |
| **Missing authentication (server-side)** | ✅ **Yes** — Redis requires no auth; backend assumes it does. |
| **Wrong hostname/port** | ❌ No — `redis:6379` resolves correctly; connection establishes but AUTH fails. |
| **Configuration drift** | ✅ **Yes** — `.env.production.local` defines `REDIS_PASSWORD` but Redis was never configured to require it. |

**Primary root cause:** **Redis server authentication is disabled (default `nopass`), but backend is configured with `REDIS_PASSWORD` and attempts authentication.** This is a **server-side missing authentication** configuration drift.

---

## 3. Affected Service & Configuration Location

| Service | Config Location | Issue |
|---------|----------------|-------|
| `newsintel_redis` | No config file; started with defaults | Missing `requirepass` or ACL user with password |
| `newsintel_backend` | `.env.production.local` → `REDIS_PASSWORD=...` → `Settings.redis_password` → `Settings.redis_url` → `redis.from_url()` | Sends `AUTH` to a server that doesn't require it |

---

## 4. Impact Assessment

| Feature | Uses Redis? | Impact |
|---------|-------------|--------|
| Readiness probe (`/api/v1/health/ready`) | Yes — `check_redis_connection()` | Reports `not_ready` (cosmetic; HTTP 200 maintained) |
| Caching (if any) | Unknown — not investigated in read-only phase | Likely broken if code uses `get_redis()` |
| Session storage (if any) | Unknown | Likely broken |
| Rate limiting (config has `rate_limit_enabled: true`, `Redis-backed when available`) | Yes — `rate_limit_enabled: true` in settings | Likely non-functional; may fall back to in-memory |
| Celery / task queues (if any) | Unknown | Not investigated |

**Confirmed impact:** Readiness probe reports Redis unhealthy. Other Redis-dependent features **likely degraded or non-functional** but not verified in this read-only phase.

---

## 5. Smallest Safe Proposed Correction

Two options (choose one — both resolve the mismatch):

### Option A: Remove password from backend (preferred — minimal change, no Redis restart)

1. Edit `.env.production.local`: set `REDIS_PASSWORD=` (empty).
2. Redeploy backend: `docker compose -f docker-compose.local.yml -p newsintel up -d --force-recreate backend`
3. Backend `redis_url` becomes `redis://:@redis:6379/0` (no password in URL) → `redis-py` will **not** send `AUTH` → connection succeeds.

**Why this works:** `redis-py` only sends `AUTH` when a password is present in the URL. Empty password = no AUTH sent = matches Redis `nopass` config.

### Option B: Enable Redis password (requires Redis restart + data reload)

1. Create `redis.conf` with `requirepass <password>` matching `.env.production.local` value.
2. Mount config into Redis container and restart Redis (requires `docker compose down/up` or `docker restart` on external Redis).
3. Backend already sends correct password — no backend change needed.

**Why Option A is preferred:** Redis is an external container with preserved volume; restarting it risks data loss or cutover complexity. Option A changes only the backend env (already managed by compose) and avoids touching the external Redis container.

---

## 6. Required Validation (Post-Correction)

| Test | Expected Result |
|------|-----------------|
| `GET /api/v1/health/ready` | `200`, `"status": "ready"`, `redis.healthy: true` |
| `GET /api/v1/health` | `200`, `"status": "ok"` (unchanged) |
| Backend logs | No `AuthenticationError` on Redis connect |
| Rate limiting / caching (if tested) | Functional (out of scope for PART54) |

---

## 7. Rollback Plan

If Option A causes regression:

1. Restore `.env.production.local` original `REDIS_PASSWORD=ccab1aff...`
2. Redeploy backend: `docker compose ... up -d --force-recreate backend`
3. Readiness returns to `not_ready` (current state) — no data loss, no other service affected.

---

## 8. Uncertainty / Missing Evidence

| Area | Uncertainty |
|------|-------------|
| Other Redis-dependent features (caching, sessions, rate-limiting) | Not tested in read-only phase; likely broken but unconfirmed. |
| Whether any other service (external) connects to this Redis | Network inspection shows only `newsintel_backend` on `newsintel_data`; none found. |
| Historical intent — was Redis meant to have auth? | `.env.production.local` template suggests yes (`openssl rand -hex 24`), but Redis was never configured. Likely an incomplete setup from an earlier phase. |
| Whether Redis ACL could be used instead of `requirepass` | Possible but requires Redis restart; Option A is simpler. |

---

## 9. Conclusion

The Redis AUTH mismatch is a **configuration drift**: the backend is configured with a password (from `.env.production.local`), but the Redis server was started without authentication. The fix is **one line in `.env.production.local`** (empty `REDIS_PASSWORD`) followed by a backend redeploy. No Redis restart, no data migration, no credential rotation required.

This report is **read-only**. No changes were made. Awaiting explicit authorization to implement Option A.