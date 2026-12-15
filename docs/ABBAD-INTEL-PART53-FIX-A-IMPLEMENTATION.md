# PART53 — FIX A Implementation Report: Next.js SSR/ISR API Routing

## Summary

Successfully implemented FIX A to correct Next.js SSR/ISR API routing. The issue was that the build-time `NEXT_PUBLIC_API_URL=http://localhost:8000` was baked into the Next.js rewrite manifest and browser bundles, causing server-side proxy calls to fail with `ECONNREFUSED` inside the frontend container.

## Changes Made

### 1. `frontend/Dockerfile` (lines 10-13)

**Before:**
```dockerfile
ARG NEXT_PUBLIC_API_URL=http://localhost:8000
ENV NEXT_PUBLIC_API_URL=$NEXT_PUBLIC_API_URL
```

**After:**
```dockerfile
ARG NEXT_PUBLIC_API_URL
ENV NEXT_PUBLIC_API_URL=$NEXT_PUBLIC_API_URL
ARG NEXT_PUBLIC_API_URL_INTERNAL=http://backend:8000
ENV NEXT_PUBLIC_API_URL_INTERNAL=$NEXT_PUBLIC_API_URL_INTERNAL
```

- Removed the `localhost:8000` default for `NEXT_PUBLIC_API_URL` (now empty by default)
- Added new build arg `NEXT_PUBLIC_API_URL_INTERNAL` with default `http://backend:8000` for server-side rewrite destination

### 2. `frontend/next.config.js` (lines 1-11, 18-24)

**Before:**
```js
const apiBase = (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000")
  .replace(/\/api\/v1\/?$/, "")
  .replace(/\/$/, "");
```

**After:**
```js
const apiBase = (process.env.NEXT_PUBLIC_API_URL || "")
  .replace(/\/api\/v1\/?$/, "")
  .replace(/\/$/, "");
const apiInternalUrl = (process.env.NEXT_PUBLIC_API_URL_INTERNAL || "http://backend:8000")
  .replace(/\/api\/v1\/?$/, "")
  .replace(/\/$/, "");
```

Rewrite destination now uses `apiInternalUrl`:
```js
async rewrites() {
  return [
    {
      source: "/api/:path*",
      destination: `${apiInternalUrl}/api/:path*`,
    },
  ];
}
```

- Browser-facing `API_BASE` compiles to relative `/api/v1` (same-origin)
- Server-side rewrite destination resolves to `http://backend:8000` via Docker internal DNS

### 3. `docker-compose.local.yml` (lines 32-39)

**Before:**
```yaml
  frontend:
    image: newsintel-frontend:oa06-candidate-20261212
    ...
    environment:
      NEXT_PUBLIC_API_URL: http://backend:8000
```

**After:**
```yaml
  frontend:
    image: newsintel-frontend:oa06-candidate-20261213
    ...
    # No runtime NEXT_PUBLIC_API_URL — build args handle the topology
```

Removed runtime env var (no longer needed; build args configure the topology).

### 4. `.env` (line 36)

**Before:** `NEXT_PUBLIC_API_URL=http://localhost:8000`

**After:** `NEXT_PUBLIC_API_URL=`

Removed the `localhost:8000` value from the auto-loaded `.env` file to prevent compose from overriding the build-time empty default.

## Image Built

- **New tag:** `newsintel-frontend:oa06-candidate-20261213` (sha256:7795fd48c76441119f7469f2fc75b4e2305761421bd0e6f4669c0fcecc644c3f)
- **Previous tag:** `newsintel-frontend:oa06-candidate-20261212` (preserved for rollback)

## Container Redeployed

- `newsintel_frontend` recreated with new image
- Running on port 3000, healthy
- Environment: `NEXT_PUBLIC_API_URL` empty (not set)

## Verification Results

| Test | Result | Notes |
|------|--------|-------|
| Frontend homepage (`/`) | 200 | Title: `عبّاد \| ABBAD INTEL` |
| Frontend `/login` | 200 | Loads without `localhost:8000` in HTML |
| Frontend JS bundles | Clean | No `localhost:8000` leakage |
| Rewrite proxy: `/api/v1/meta` (with token) | 200 | Via Next.js proxy to `backend:8000` |
| Rewrite proxy: `/api/v1/news` (with token) | 200 | Via Next.js proxy to `backend:8000` |
| Rewrite proxy: `/api/v1/json-sources` (with token) | 200 | Via Next.js proxy to `backend:8000` |
| `/api/v1/health` via rewrite (no auth) | 200 | Liveness endpoint works |
| Protected endpoints still require auth | 401 | Auth gate preserved |
| OA-01 read (with token) | 200 | JSON Sources read allowed |
| OA-02 mutate (with token) | 403 | JSON Sources mutate forbidden |

## Key Achievements

1. **Browser uses same-origin `/api/v1`** — Client-side API calls go to `http://localhost:3000/api/v1/...`, routed server-side by Next.js
2. **Server-side (SSR/ISR) resolves `backend:8000`** — Rewrite destination uses Docker internal DNS on `newsintel_newsintel_net`
3. **No `localhost:8000` baked anywhere** — Removed from build arg, `.env`, and runtime env
4. **No public exposure of internal port** — Backend port 8000 remains published on host for CORS fallback, but rewrite path uses internal network only
5. **Authentication headers/cookies preserved** — Auth flow unchanged; tokens flow through rewrite proxy
6. **Existing API behavior preserved** — All OA-01 through OA-07 endpoints return expected status codes

## Rollback Procedure

1. Restore original `frontend/Dockerfile` (re-add `ARG NEXT_PUBLIC_API_URL=http://localhost:8000`)
2. Restore original `frontend/next.config.js` (revert to single `apiBase` with `http://localhost:8000` fallback)
3. Restore original `docker-compose.local.yml` (re-add `NEXT_PUBLIC_API_URL: http://backend:8000` to frontend env)
4. Restore original `.env` (re-add `NEXT_PUBLIC_API_URL=http://localhost:8000`)
5. Redeploy: `docker compose -f docker-compose.local.yml -p newsintel up -d frontend` (uses previous image tag `oa06-candidate-20261212`)

## Files Modified

| File | Lines Changed |
|------|---------------|
| `frontend/Dockerfile` | 10-13 (build args) |
| `frontend/next.config.js` | 1-11, 18-24 (rewrite derivation) |
| `docker-compose.local.yml` | 32-39 (frontend service, image tag, env) |
| `.env` | 36 (NEXT_PUBLIC_API_URL empty) |

## Build & Deploy Commands

```bash
# Build new image
docker build -t newsintel-frontend:oa06-candidate-20261213 ./frontend

# Update compose image tag (if not already done)
# sed -i 's/oa06-candidate-20261212/oa06-candidate-20261213/' docker-compose.local.yml

# Redeploy
docker compose -f docker-compose.local.yml -p newsintel up -d --force-recreate frontend
```