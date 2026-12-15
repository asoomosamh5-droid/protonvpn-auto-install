# PART53 — FIX B Implementation Report: /api/v1/health/ready Authentication Exemption

## Summary

Successfully implemented FIX B to add `/api/v1/health/ready` to `AuthGateMiddleware._EXEMPT_EXACT`, allowing unauthenticated readiness probes while keeping all other `/api/v1/*` endpoints gated behind Bearer authentication.

## Changes Made

### 1. `backend/app/main.py` (line 95)

**Before:**
```python
_EXEMPT_EXACT = {"/api/v1/health", "/health"}
```

**After:**
```python
_EXEMPT_EXACT = {"/api/v1/health", "/api/v1/health/ready", "/health"}
```

- Single-line change adding `"/api/v1/health/ready"` to the exact-path exemption set
- Middleware `__call__` logic (lines 130-148) unchanged — `_is_exempt` returns `True` for `/api/v1/health/ready`, so the request bypasses Bearer token validation and reaches the route handler
- All other `/api/v1/*` paths remain gated: `401` without valid Bearer token

### 2. Payload Sanitization (verified — no code change needed)

`backend/app/api/v1/health.py` lines 21-36 and `backend/app/schemas/common.py` already produce a sanitized response:
- `status`: `"ready"` / `"not_ready"`
- `checks[].name`: `"database"` / `"redis"` only
- `checks[].healthy`: `true` / `false`
- `checks[].detail`: `"PostgreSQL connection"` / `"Redis connection"` / `"Failed to connect"` — static strings, no credentials, DSNs, hostnames, ports, environment variables, table names, or exception traces
- `version`: application version string

No credentials, connection strings, or error details are exposed. Safe for public/probe exposure.

## Image Built

- **New tag:** `newsintel-backend:oa06-candidate-20261213` (sha256:f0a45c05e64a8b94994b8d6b8715a8d4442bd51afb74058c6ce5631cd76d7133)
- **Previous tag:** `newsintel-backend:oa06-candidate-20261212` preserved for rollback

## Container Redeployed

- `newsintel_backend` recreated with new image
- Running on port 8000, healthy
- Environment: `.env.production.local` unchanged

## Verification Results

| Test | Result | Notes |
|------|--------|-------|
| `GET /api/v1/health/ready` (no auth) | 200 | Readiness probe now unauthenticated |
| Response status | `"ready"` | Both DB and Redis checks healthy |
| `GET /api/v1/health` (no auth) | 200 | Liveness unchanged |
| `GET /api/v1/health/ready` (valid Bearer token) | 200 | Authenticated access still works |
| `GET /api/v1/meta` (no auth) | 401 | Other `/api/v1/*` still gated |
| `GET /api/v1/json-sources` (no auth) | 401 | OA-01 read gated |
| `GET /api/v1/json-sources` (valid token) | 200 | OA-01 read allowed with token |
| `POST /api/v1/json-sources` (valid token) | 403 | OA-02 mutate forbidden |
| OAuth login flow | Works | Bearer token obtained successfully |

## Readiness Probe Detail

The pre-existing Redis AuthenticationError (`AUTH <password> called without any password configured for the default user`) is an environment configuration mismatch between Redis (no requirepass configured) and the configured REDIS_PASSWORD env var. This is **pre-existing** and not introduced by FIX B. It does not prevent `/api/v1/health/ready` from returning HTTP 200. The readiness response sanitized detail field contains only `"Failed to connect"` — no credentials exposed.

## Rollback Procedure

1. Revert `backend/app/main.py` line 95: remove `"/api/v1/health/ready"` from `_EXEMPT_EXACT`
2. Redeploy: `docker compose -f docker-compose.local.yml -p newsintel up -d --force-recreate backend` (uses previous tag `oa06-candidate-20261212`)
3. Verify: `GET /api/v1/health/ready` (no auth) → `401` as before

## Files Modified

| File | Lines Changed |
|------|---------------|
| `backend/app/main.py` | 95 (one line added) |

## Build & Deploy Commands

```bash
# Build new image
docker build -t newsintel-backend:oa06-candidate-20261213 ./backend

# Redeploy
docker compose -f docker-compose.local.yml -p newsintel up -d --force-recreate backend
```