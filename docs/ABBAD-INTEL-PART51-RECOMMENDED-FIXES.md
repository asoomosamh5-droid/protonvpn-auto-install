# PART51 — Recommended Fixes (diagnosis/planning only — no implementation)

## Strict Restatement

This document proposes fixes for Issue A and Issue B as described in PART51. **No source code, compose, Dockerfile, or image changes are applied** in this session. All changes require separate operator approval, a rebuild/redeploy of the affected image(s), and testing in a non-production environment first.

---

## Fix 1 — Issue A: Next.js SSR/ISR Backend URL

### Root Cause (from PART51-SSR-ROOT-CAUSE.md)

The Dockerfile `ARG NEXT_PUBLIC_API_URL=http://localhost:8000` captures a build-time default that gets inlined into Next.js `routes-manifest.json` (rewrite destinations) and browser bundles via Webpack's `DefinePlugin`. Because the value is compiled at `next build` time, setting `NEXT_PUBLIC_API_URL=http://backend:8000` at compose runtime has no effect on already-baked artifacts. Inside the frontend container, `localhost:8000` resolves to the frontend itself (not the backend), causing SSR/ISR proxy calls to fail with `ECONNREFUSED`.

### Proposed Fix — Three interdependent sub-changes

All three are required for a complete fix. Any one alone is insufficient.

#### (1A) `frontend/Dockerfile` — Change build-arg default

**File**: `frontend/Dockerfile` (line 10)

**Change**: Replace the build-arg default from `http://localhost:8000` to empty string, or remove the arg entirely.

```dockerfile
# Before:
ARG NEXT_PUBLIC_API_URL=http://localhost:8000
ENV NEXT_PUBLIC_API_URL=$NEXT_PUBLIC_API_URL

# After (empty default — same-origin /api/v1 at runtime):
ARG NEXT_PUBLIC_API_URL
ENV NEXT_PUBLIC_API_URL=$NEXT_PUBLIC_API_URL
```

**Effect**: Browser bundles compile `API_BASE` to `"/api/v1"` (relative). Client-side calls go to the same origin (`localhost:3000`), which Next.js rewrites server-side to the backend via the rewrite proxy in `next.config.js`. The rewrite destination is now *also* derived from the same env var — see (1B) below.

#### (1B) `frontend/next.config.js` — Split rewrite destination from public URL

**File**: `frontend/next.config.js`

**Change**: Introduce a server-only build arg for the rewrite destination, kept separate from `NEXT_PUBLIC_API_URL`:

```js
// Before (line ~3):
const apiBase = (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000")
  .replace(/\/api\/v1\/?$/, "")
  .replace(/\/$/, "");

// After:
const apiInternalUrl = process.env.NEXT_PUBLIC_API_URL_INTERNAL || "http://localhost:8000";
const apiBase = (process.env.NEXT_PUBLIC_API_URL || "")
  .replace(/\/api\/v1\/?$/, "")
  .replace(/\/$/, "");

const nextConfig = {
  reactStrictMode: true,
  eslint: { ignoreDuringBuilds: true },
  async rewrites() {
    return [
      {
        source: "/api/:path*",
        destination: `${apiInternalUrl}/api/:path*`,
      },
    ];
  },
};
```

And in the Dockerfile, add the new build arg:

```dockerfile
ARG NEXT_PUBLIC_API_URL_INTERNAL=http://backend:8000
ENV NEXT_PUBLIC_API_URL_INTERNAL=$NEXT_PUBLIC_API_URL_INTERNAL
```

**Effect**: 
- Browser bundles use `API_BASE = "/api/v1"` (relative, same-origin).
- Next.js rewrite proxy server-side maps `/api/:path*` → `http://backend:8000/api/:path*` using the internal URL read at server start from `process.env.NEXT_PUBLIC_API_URL_INTERNAL`.
- Browser cannot resolve `backend` DNS (it's an internal hostname), so browser calls that use `API_BASE` relative paths are the only safe path from the client.
- SSR / ISR / server components running inside the Docker network read the env var and resolve the rewrite to `backend:8000` successfully.

#### (1C) `docker-compose.local.yml` — Remove or repurpose runtime env

**File**: `docker-compose.local.yml` (lines 36–37)

**Change**: Remove the runtime `NEXT_PUBLIC_API_URL: http://backend:8000` environment variable from the frontend service, OR change it to empty:

```yaml
# Before:
environment:
  NEXT_PUBLIC_API_URL: http://backend:8000

# After:
environment:
  # NEXT_PUBLIC_API_URL deliberately left unset (empty) so browser uses
  # same-origin /api/v1 rewrite proxy to backend:8000 via internal DNS.
  # Do NOT set to http://localhost:8000 — that value is baked at build time
  # and cannot be overridden at runtime.
```

**Effect**: The compose env var is irrelevant once the Dockerfile and next.config.js are changed (the env only matters at build time / before the manifest is frozen). Removing it prevents confusion and documents the intent.

### Image rebuild requirement

- **frontend image** must be rebuilt (Dockerfile + next.config.js change).
- The change touches source code in the image, so the new image tag will have the baked values correct for the target topology.

### Expected behavior after fix

| Path / Context | Before | After |
|----------------|--------|-------|
| Browser: `GET /api/v1/meta` (same-origin / rewrite) | 500 (rewrite → `localhost:8000` inside container → ECONNREFUSED) | 200 (rewrite → `backend:8000` via Docker DNS; server-side proxy) |
| Browser: `GET /api/v1/meta` (direct CORS to localhost:8000) | 200 (works currently because build baked localhost + CORS) | 200 (unchanged — client still uses relative /api/v1, goes through rewrite → backend) |
| SSR / ISR data fetch in server components | 500 (ECONNREFUSED localhost inside container) | 200 (rewrite destination = backend:8000; Docker internal DNS resolves) |
| Browser `fetch('http://localhost:8000/api/v1/meta')` | 200 (CORS, current) | Depends on API_BASE. If API_BASE compiled to relative `/api/v1`, this would be a direct browser call to `localhost:8000` — would work if backend is published on host port 8000, but DNS `backend` in browser would fail. Recommended: keep using relative paths from browser. |
| Frontend homepage load | 200 | 200 |
| `/dashboard` (no auth) | 200 | 200 |

### Security implications

- **No new exposure**: The rewrite destination `http://backend:8000` is an internal Docker network URL. It is only reachable from within the container network (frontend shares `newsintel_newsintel_net` with backend). The browser running on the host cannot resolve `backend`. The `API_BASE` fallback to `"/api/v1"` means all browser calls are same-origin via the Next.js rewrite, which happens server-side and adds no public surface.
- **CORS no longer needed for `/api/v1/*`**: Since the rewrite proxy handles `/api/:path*` → backend internally, browser-origin CORS is no longer the mechanism for backend API access from the browser. This is a cleanup, not a risk. The CORS middleware on the backend remains configured (no change), but it is no longer the primary path.
- **No secrets in env**: `NEXT_PUBLIC_API_URL_INTERNAL` is not prefixed with `NEXT_PUBLIC_` in spirit, but because it is a Docker build arg exposed via `ENV`, it could leak if the image is published. Mitigation: do not publish the backend/frontend images to a public registry; keep them internal. The `NEXT_PUBLIC_` prefix on the other variable explicitly signals "exposed to browser" and should remain empty.

### Rollback approach

1. Restore original `frontend/Dockerfile` (re-add `ARG NEXT_PUBLIC_API_URL=http://localhost:8000`).
2. Restore original `frontend/next.config.js` (revert apiBase derivation to original).
3. Restore original `docker-compose.local.yml` (re-add `NEXT_PUBLIC_API_URL: http://backend:8000`).
4. Redeploy previous backend/frontend image tags.
5. Verify `/api/v1/meta` via rewrite returns 500 (as before) and direct CORS calls to `localhost:8000` work if desired.

### Files involved (Fix 1 only)

| File | Change |
|------|--------|
| `frontend/Dockerfile` | Change/remove `ARG NEXT_PUBLIC_API_URL=http://localhost:8000` |
| `frontend/next.config.js` | Add `apiInternalUrl` separate from `NEXT_PUBLIC_API_URL`; use it in rewrites |
| `docker-compose.local.yml` | Remove/repurpose `NEXT_PUBLIC_API_URL` env on frontend service |
| `backend/app/main.py` / `backend/.env.production.local` | No change required |

---

## Fix 2 — Issue B: /health/ready Returns 401

### Root Cause (from PART51-HEALTH-READY-SECURITY-REVIEW.md)

`AuthGateMiddleware._EXEMPT_EXACT = {"/api/v1/health", "/health"}` does not include `/api/v1/health/ready`. The readiness endpoint performs DB + Redis connectivity checks and returns a sanitized payload (no credentials, no internals), but requires a valid Bearer token. This breaks Docker healthchecks, k8s readiness probes, and operator diagnostics that expect unauthenticated access to readiness/liveness endpoints.

### Proposed Fix — One-line change (not applied)

#### `backend/app/main.py` — Add `/api/v1/health/ready` to exempt set

**File**: `backend/app/main.py` (line 95)

**Change**: 

```python
# Before:
_EXEMPT_EXACT = {"/api/v1/health", "/health"}

# After:
_EXEMPT_EXACT = {"/api/v1/health", "/api/v1/health/ready", "/health"}
```

**Effect**: `GET /api/v1/health/ready` no longer requires authentication. The response model (`ReadinessResponse`) is already sanitized (no credentials, no connection strings, no hostnames/ports beyond "PostgreSQL connection"/"Redis connection" static strings). This matches the existing treatment of `/api/v1/health` and enables Docker healthcheck and k8s readiness probe use.

**Image rebuild requirement**: The `backend/app/main.py` module is loaded at backend container start from the image filesystem. Changing this source file requires a **backend image rebuild** and redeploy (`docker compose up -d --backend` or full `docker compose up -d`).

### Expected behavior after fix

| Request | Before | After |
|---------|--------|-------|
| `GET /api/v1/health/ready` (no auth) | `401` | `200` with `{"status":"ready","checks":[...],"version":"0.1.0"}` |
| `GET /api/v1/health/ready` (valid token) | `200` | `200` (unchanged) |
| `GET /api/v1/health` (no auth) | `200` | `200` (unchanged) |
| Any other `/api/v1/*` (no auth) | `401` | `401` (unchanged) |

### Security implications

- **Payload already sanitized**: The readiness response contains only `status` / `checks[].name` / `checks[].healthy` / `checks[].detail` — all static, non-secret strings. No DB credentials, connection strings, hostnames, IP addresses, port numbers (beyond descriptive "PostgreSQL connection"/"Redis connection"), usernames, or error traces are included.
- **Expected in production**: Every Kubernetes/Docker deployment has liveness and readiness endpoints that are unauthenticated and intentionally public. This project's exempted `/api/v1/health` already serves the same purpose; adding its sibling `/api/v1/health/ready` makes the local topology consistent with industry-standard practice.
- **No weakening of data authentication**: All data-bearing `/api/v1/*` endpoints remain gated. The readiness endpoint provides zero read access to actual data, schemas, or records. It is a pure liveness/readiness signal.
- **Operational benefit**: Docker's `HEALTHCHECK`, k8s `readinessProbe`, and operator `curl` / health-monitoring scripts can run without managing service-account tokens. This reduces operational friction and potential token-exposure incidents.

### Rollback approach

1. Revert the one-line change in `backend/app/main.py` (remove `"/api/v1/health/ready"` from `_EXEMPT_EXACT`).
2. Redeploy the previous backend image tag.
3. Verify `GET /api/v1/health/ready` (no auth) → `401` as before.
4. No other system state is affected.

### Files involved (Fix 2 only)

| File | Change |
|------|--------|
| `backend/app/main.py` | Add `"/api/v1/health/ready"` to `_EXEMPT_EXACT` (line 95) |
| `backend/app/api/v1/health.py` | No change required (response already sanitized) |
| `backend/app/schemas/common.py` | No change required |

---

## Summary — Both Fixes

| Issue | File(s) Changed | Image Rebuild | Difficulty | Risk |
|-------|----------------|---------------|------------|------|
| A (SSR/ISR URL) | `frontend/Dockerfile`, `frontend/next.config.js`, `docker-compose.local.yml` | Frontend image (code + config in image) | Medium — three interdependent changes; requires understanding Next.js build-time vs. runtime env separation | Low — sanitized payload; internal Docker DNS only; no public port changes |
| B (/health/ready 401) | `backend/app/main.py` (1 line) | Backend image (1 Python source file) | Trivial — one line addition to exempt set | Negligible — sanitized payload; already consistent with `/api/v1/health` exemption |

### Combined operator action items (to be approved separately)

1. Approve Fix 1 (frontend rebuild) or accept the current SSR/ISR limitation as a known constraint if the platform's server-side proxy is not critical path.
2. Approve Fix 2 (one-line code change + backend image rebuild) to enable unauthenticated health/ready probes.
3. If Fix 1 is approved, decide on the topology:
   a. **Full**: Rebuild frontend with split URLs (recommended); verify `/api/v1/meta` via `http://localhost:3000/api/v1/meta` → 200; browser CORS calls still work via relative paths.
   b. **Partial**: Only Fix 2 (health/ready) + leave Issue A as-documented (client-side CORS works; SSR/ISR limited; documented in PART50).
4. If Fix 2 is approved, rebuild the backend image and redeploy (`docker compose up -d backend`).
5. After both fixes (or the chosen subset), run the regression verification (PART51-REGRESSION-VERIFICATION.md checks) to confirm all OA-01 through OA-07 endpoints still return expected status codes.

### Non-implementation confirmation

- **No source code edited** in this session (files read only).
- **No Docker images rebuilt**.
- **No containers restarted**.
- **No compose or Nginx modified**.
- **No database changes**.
- **No credentials or permissions changed**.
- **No public exposure**.

All changes are documented as proposed patches requiring operator approval, separate rebuild steps, and testing before deployment.
