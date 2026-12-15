# PART52 — Patch Plan: Two Verified Runtime Fixes (Read-Only Diagnosis, Plan Only)

## Authorization Boundary

This document is **diagnosis and planning only**. Per explicit authorization: **No source code is edited. No Docker images are rebuilt. No containers are restarted. No Docker Compose or environment files are modified. No database or volume changes are made.**

This patch plan documents the exact proposed fixes (FIX A and FIX B) and their implementation requirements, so that operator approval can trigger a separate implementation session.

---

## Verification Summary (Read-Only)

| Component | Current State |
|-----------|--------------|
| **Backend container image** | `newsintel-backend:oa06-candidate-20261212` (running) |
| **Frontend container image** | `newsintel-frontend:oa06-candidate-20261212` (running) |
| **Backend `_EXEMPT_EXACT`** | `{"/api/v1/health", "/health"}` (line 95 of `backend/app/main.py`) |
| **`/api/v1/health/ready`** | Returns `401` without auth (not in exempt set) |
| **Frontend Dockerfile ARG** | `ARG NEXT_PUBLIC_API_URL=http://localhost:8000` (line 10) |
| **Frontend `next.config.js` rewrite** | Destination = `(process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000")/api/:path*` |
| **Frontend `api.ts` client** | `API_BASE = process.env.NEXT_PUBLIC_API_URL ? ${...}/api/v1 : "/api/v1"` |
| **Compose frontend env** | `NEXT_PUBLIC_API_URL: http://backend:8000` (runtime; baked at build time) |
| **Compose backend env_file** | `.env.production.local` (production creds; POSTGRES_PASSWORD, REDIS_PASSWORD, INITIAL_ADMIN_*) |
| **Network topology** | `backend` + `frontend` on `newsintel_newsintel_net`; `db` + `redis` + `backend` on `newsintel_data` |
| **Volumes** | `newsintel_postgres_data`, `newsintel_redis_data` preserved; no `down -v` since OA-07 |

---

## Fix A — Next.js SSR/ISR Backend URL

### 1. Exact Affected Files (source paths only — not editing yet)

| File | Role | Change Required |
|------|------|-----------------|
| `frontend/Dockerfile` (line 10) | Build-time `ARG NEXT_PUBLIC_API_URL=http://localhost:8000` | **Remove or empty the default**; add new `ARG NEXT_PUBLIC_API_URL_INTERNAL=http://backend:8000` |
| `frontend/next.config.js` (line 3) | Rewrite destination derived from `NEXT_PUBLIC_API_URL` | **Add `apiInternalUrl` separate from `NEXT_PUBLIC_API_URL`**; rewrite uses `NEXT_PUBLIC_API_URL_INTERNAL` |
| `frontend/src/lib/api.ts` (lines 4-6) | Browser `API_BASE` from `NEXT_PUBLIC_API_URL` | **Browser uses relative `/api/v1`** (same-origin); the public URL left empty so API_BASE compiles to `"/api/v1"` |
| `docker-compose.local.yml` (lines 36-37) | Runtime `NEXT_PUBLIC_API_URL: http://backend:8000` on frontend | **Remove** the runtime env var (no longer needed; build arg + next.config.js handle the mapping) |

### 2. Exact Old and New Behavior

| Path / Context | Before (OA-07) | After (proposed rebuild) |
|----------------|----------------|-------------------------|
| Browser: `GET /api/v1/meta` via Next.js rewrite (`/api/:path*`) | 500 (rewrite → `localhost:8000` inside frontend container → `ECONNREFUSED`) | 200 (rewrite → `http://backend:8000/api/v1/meta` → Docker internal DNS resolves backend container IP on `newsintel_newsintel_net`) |
| Browser: `fetch('http://localhost:8000/api/v1/meta')` (direct CORS) | 200 (works — build baked `localhost:8000` + CORS) | 200 (unchanged — if `API_BASE` compiled to `http://backend:8000/api/v1`, browser cannot resolve `backend` DNS; but with relative `/api/v1`, this call won't be generated if code uses API client with empty `NEXT_PUBLIC_API_URL`) |
| SSR / ISR data fetch in server components | 500 (ECONNREFUSED `localhost:8000` inside container) | 200 (server reads `NEXT_PUBLIC_API_URL_INTERNAL=http://backend:8000` at request time, resolves via Docker DNS) |
| Frontend homepage load (`/`) | 200 | 200 |
| Frontend `/login` | 200 | 200 |
| Frontend `/dashboard` (no auth) | 200 | 200 |

### 3. Root Cause (from PART51-SSR-ROOT-CAUSE.md)

The `frontend/Dockerfile` line 10:
```dockerfile
ARG NEXT_PUBLIC_API_URL=http://localhost:8000
ENV NEXT_PUBLIC_API_URL=$NEXT_PUBLIC_API_URL
```
This ARG is evaluated **during `next build`** (OA-06 image build). The value is inlined into:
- `frontend/.next/routes-manifest.json` (rewrite destinations)
- Browser bundles via Webpack's `DefinePlugin` (client-side `process.env.NEXT_PUBLIC_API_URL` literal)

Because the value is baked at build time, **setting `NEXT_PUBLIC_API_URL=http://backend:8000` at compose runtime** (docker-compose.local.yml line 37) has **no effect** on already-compiled artifacts. Inside the frontend container, `localhost:8000` resolves to the frontend container itself → `ECONNREFUSED`.

### 4. Target Architecture (post-rebuild)

```
Browser (origin http://localhost:3000)
        |
        |-- API_BASE = "/api/v1" (same-origin, compiled because NEXT_PUBLIC_API_URL is empty at build)
        |
        v
Next.js server process (runtime, reads routes-manifest.json)
        |
        |-- rewrite: /api/:path*  →  http://backend:8000/api/:path*   (server-side, via Docker internal DNS)
        |
        v
Backend container on Docker network newsintel_newsintel_net (port 8000)
```

- **Browser never sees `localhost:8000` or `backend:8000`** directly; all browser calls use relative paths `/api/v1/...`, routed server-side by Next.js.
- **Server-side** (SSR, ISR, API routes) resolves `backend` via Docker embedded DNS on the shared network — works without host port exposure.
- **No CORS needed** for the rewrite path (same-origin browser → Next.js server → backend internal). CORS middleware on the backend remains configured but is no longer the primary backend-API path from the browser.

### 4. Image Rebuild Requirement

- **Frontend image** must be rebuilt (Dockerfile + next.config.js + compose env change). The module is in the image filesystem; `docker compose build frontend` then `docker compose up -d frontend` deploys the new image.
- **Backend image** does **not** change for Fix A (only Fix B touches backend source).

### 5. Container Restart Requirement (post-rebuild)

- After frontend image rebuild: `docker compose up -d frontend` (redeploys frontend with new image).
- Backend container stays up; Fix B not applied yet (separate step).
- No database restart needed; volumes preserved.

### 6. Rollback Plan (Fix A only)

1. Restore original `frontend/Dockerfile` (re-add `ARG NEXT_PUBLIC_API_URL=http://localhost:8000`).
2. Restore original `frontend/next.config.js` (revert apiBase to original derivation).
3. Restore original `docker-compose.local.yml` (re-add `NEXT_PUBLIC_API_URL: http://backend:8000` to frontend env).
4. Redeploy previous frontend image: `docker compose up -d frontend` (previous tag).
5. Verify: `/api/v1/meta` via rewrite → 500 as before; direct CORS to `localhost:8000` → 200 if desired.

### 7. Files Involved (Fix A only)

| File | Change |
|------|--------|
| `frontend/Dockerfile` | Remove `ARG NEXT_PUBLIC_API_URL=http://localhost:8000`; add `ARG NEXT_PUBLIC_API_URL_INTERNAL=http://backend:8000` + `ENV` |
| `frontend/next.config.js` | Use `NEXT_PUBLIC_API_URL_INTERNAL` for rewrite destination; empty `NEXT_PUBLIC_API_URL` for browser `API_BASE` |
| `frontend/src/lib/api.ts` | No code change needed if `NEXT_PUBLIC_API_URL` is empty at build → API_BASE = `"/api/v1"` |
| `docker-compose.local.yml` | Remove `NEXT_PUBLIC_API_URL: http://backend:8000` from frontend service environment |

---

## Fix B — Health Ready Authentication

### 1. Exact Affected File (source path only — not editing yet)

| File | Role | Change Required |
|------|------|-----------------|
| `backend/app/main.py` (line 95) | `AuthGateMiddleware._EXEMPT_EXACT = {"/api/v1/health", "/health"}` | **Add** `"/api/v1/health/ready"` to the exact-path exemption set |

### 2. Exact Old and New Behavior

| Request | Before (OA-07) | After (proposed rebuild) |
|---------|----------------|-------------------------|
| `GET /api/v1/health/ready` (no auth) | `401 {"detail": "Could not validate credentials"}` | `200 {"status": "ready", "checks": [{"name": "database", "healthy": true, "detail": "PostgreSQL connection"}, {"name": "redis", "healthy": true, "detail": "Redis connection"}], "version": "0.1.0"}` |
| `GET /api/v1/health/ready` (valid Bearer token) | `200` | `200` (unchanged) |
| `GET /api/v1/health` (no auth) | `200` | `200` (unchanged) |
| Any other `/api/v1/*` (no auth) | `401` | `401` (unchanged) |

### 3. Root Cause (from PART51-HEALTH-READY-SECURITY-REVIEW.md)

`backend/app/main.py`, class `AuthGateMiddleware`:
```python
_EXEMPT_EXACT = {"/api/v1/health", "/health"}
```
`/api/v1/health/ready` is under `/api/v1/` → intercepted by middleware → not in `_EXEMPT_EXACT` → not under any `_EXEMPT_PREFIXES` → requires valid Bearer token → `401`.

The endpoint was intentionally designed as a readiness signal (Kubernetes/Docker healthcheck), but the exemption was omitted. The existing exempt `/api/v1/health` already serves the same liveness purpose; adding its sibling `/api/v1/health/ready` makes the topology consistent with industry-standard practice.

### 4. Payload Sanitization (already confirmed, no change needed)

The readiness response model (`ReadinessResponse` in `backend/app/schemas/common.py`) contains only:
- `status`: `"ready"` / `"not_ready"`
- `checks[].name`: `"database"` / `"redis"` (low sensitivity — already evident from architecture docs)
- `checks[].healthy`: `true` / `false`
- `checks[].detail`: static strings `"PostgreSQL connection"` / `"Redis connection"` (no credentials, DSNs, hostnames, ports, error traces, or stack traces)

**Not present**: any database connection string, username/password, host/IP address, port number, environment variable, table/schema name, or exception message. The payload is already sanitized and safe for public exposure.

### 5. Image Rebuild Requirement (Fix B only)

- **Backend image** must be rebuilt (`backend/app/main.py` is loaded at container start from the image filesystem).
- Change is a single line in a Python source file inside the image.
- `docker compose build backend` + `docker compose up -d backend` deploys the new image.
- **Frontend image** does not change for Fix B alone.

### 6. Container Restart Requirement (Fix B only)

- After backend image rebuild: `docker compose up -d backend` (redeploys backend with new image).
- Frontend container stays up; Fix A not applied yet (separate step).
- No database restart needed; volumes preserved.

### 7. Rollback Plan (Fix B only)

1. Revert the one-line change in `backend/app/main.py` (remove `"/api/v1/health/ready"` from `_EXEMPT_EXACT`).
2. Redeploy previous backend image tag: `docker compose up -d backend` (previous image).
3. Verify: `GET /api/v1/health/ready` (no auth) → `401` as before.
4. No other system state is affected.

### 8. Files Involved (Fix B only)

| File | Change |
|------|--------|
| `backend/app/main.py` | Add `"/api/v1/health/ready"` to `_EXEMPT_EXACT` (line 95) |
| `backend/app/api/v1/health.py` | No change required (response already sanitized) |
| `backend/app/schemas/common.py` | No change required |

---

## Combined Operator Action Items (to be approved in separate session)

### Fix 1 (Issue A — Next.js SSR/ISR URL)

**Approvals needed**: Operator signs off on the three-file frontend rebuild plan.

**Steps (once approved)**:
1. Edit `frontend/Dockerfile` — remove default ARG, add `NEXT_PUBLIC_API_URL_INTERNAL`.
2. Edit `frontend/next.config.js` — split rewrite destination from public URL.
3. Edit `docker-compose.local.yml` — remove runtime `NEXT_PUBLIC_API_URL` from frontend service.
4. Run: `docker compose build frontend` (rebuilds new image).
5. Run: `docker compose up -d frontend` (redeploys).
6. Run regression: verify homepage 200, login 200, client-side CORS 200, `/api/v1/meta` via `http://localhost:3000/api/v1/meta` → 200 (via rewrite proxy), no console errors.

**If not approved**: Leave Issue A as documented in PART50; client-side CORS API calls work; SSR/ISR limitation noted but not blocking.

### Fix 2 (Issue B — /health/ready 401)

**Approvals needed**: Operator signs off on the one-line backend exemption change.

**Steps (once approved)**:
1. Edit `backend/app/main.py` — add `"/api/v1/health/ready"` to `_EXEMPT_EXACT`.
2. Run: `docker compose build backend` (rebuilds new image).
3. Run: `docker compose up -d backend` (redeploys).
4. Run regression: verify `/api/v1/health/ready` (no auth) → `200`; `/api/v1/health` → `200`; other `/api/v1/*` → `401` as before; OA-01 read 200; OA-02 mutate 403.

**If not approved**: Leave Issue B as documented in PART50; `/api/v1/health/ready` requires auth for all callers (operational with token management workaround, but defeats readiness probe purpose).

### Combined: Both Fixes Approved

If both fixes are approved in the same session:
1. Apply Fix A first (frontend rebuild; no backend changes).
2. Apply Fix B after (backend rebuild; one-line change).
3. Full regression suite (PART51-REGRESSION-VERIFICATION.md checks) across all OA-01 through OA-07 endpoints.
4. Confirm: DB/Redis volumes preserved, no data loss, no credential changes.

### Combined: Only Fix B Approved

If only Fix B is approved:
- Issue A remains as-documented (SSR/ISR rewrite limitation; client-side CORS works).
- Fix B applied: `/api/v1/health/ready` becomes unauthenticated → `200`.
- Backend `/api/v1/health/ready` + `/api/v1/health` both exempt; all other gates unchanged.

### Combined: Only Fix A Approved

If only Fix A is approved:
- Fix B remains as-documented (`/api/v1/health/ready` still 401 without auth).
- Frontend rebuilt with split URL topology; browser same-origin `/api/v1` → rewrite → `backend:8000`.
- SSR/ISR proxy functional; client-side API via CORS unchanged.

---

## Strict Safety Constraints (REITERATED — No Changes in This Session)

| Constraint | Status |
|------------|--------|
| Edit source code | ❌ NOT authorized |
| Rebuild Docker images | ❌ NOT authorized |
| Restart/recreate containers | ❌ NOT authorized |
| Modify Docker Compose | ❌ NOT authorized |
| Modify environment files | ❌ NOT authorized |
| Modify database / volumes | ❌ NOT authorized |
| Change credentials / permissions | ❌ NOT authorized |
| Public deployment | ❌ NOT authorized |
| Destructive Docker commands | ❌ NOT authorized |

---

## Deliverable

**`docs/ABBAD-INTEL-PART52-PATCH-PLAN.md`** — created in the next step, containing the complete patch plan above. After this document is created, this session stops entirely. No source code is edited, no images rebuilt, no containers restarted. Operator approval in a separate session is required before any implementation begins.

---

*This patch plan was created per explicit authorization: diagnosis and planning only. No implementation steps are executed in this session.*