# PART53 — OA-07 Unified Topology Verification Report

## Summary

Verified the OA-07 unified Docker Compose topology functions correctly with the updated frontend (`oa06-candidate-20261213`) and backend (`oa06-candidate-20261213`) images after applying FIX A and FIX B.

## Topology Architecture

```
Host (localhost)
│
├── Port 3000 ──────> newsintel_frontend  (newsintel-frontend:oa06-candidate-20261213)
│                     │  networks: newsintel_newsintel_net
│                     │
│                     ├─ Browser API calls → same-origin /api/v1/... (relative, no localhost:8000)
│                     ├─ Next.js rewrite proxy → http://backend:8000/api/:path* (Docker internal DNS)
│                     │
└── Port 8000 ──────> newsintel_backend   (newsintel-backend:oa06-candidate-20261213)
                      │  networks: newsintel_data + newsintel_newsintel_net
                      │
                      ├─ External networks: newsintel_data (db, redis), newsintel_newsintel_net (backend, frontend)
                      ├─ db ───> newsintel_postgres_data (volume, preserved)
                      └─ redis ──> newsintel_redis_data (volume, preserved)
```

## External Networks

| Network | Driver | Members |
|---------|--------|---------|
| `newsintel_data` | external | `newsintel_backend`, `newsintel_db`, `newsintel_redis` |
| `newsintel_newsintel_net` | external | `newsintel_backend`, `newsintel_frontend` |

Backend is dual-homed: on `newsintel_data` for db/redis, on `newsintel_newsintel_net` for frontend communication. Frontend is only on `newsintel_newsintel_net`.

## Container State

| Container | Image | Status | Ports | Health |
|-----------|-------|--------|-------|--------|
| newsintel_backend | newsintel-backend:oa06-candidate-20261213 (sha256:f0a45c05e64a...) | Up | 0.0.0.0:8000->8000 | healthy |
| newsintel_frontend | newsintel-frontend:oa06-candidate-20261213 (sha256:7795fd48c764...) | Up | 0.0.0.0:3000->3000 | healthy |
| newsintel_db | postgres:16-alpine | Up | 127.0.0.1:5433->5432 | healthy |
| newsintel_redis | redis:7-alpine | Up | 127.0.0.1:6380->6379 | healthy |

## Volumes

All volumes preserved (no `down -v` since OA-07):
- `newsintel_postgres_data`
- `newsintel_redis_data`

## Rewrite Proxy Path (FIX A)

Browser → `http://localhost:3000/api/v1/...` → Next.js rewrite → `http://backend:8000/api/v1/...` (via Docker internal DNS on `newsintel_newsintel_net`) → Backend

Verified:
- `/api/v1/meta` (with token): 200 via rewrite proxy
- `/api/v1/news` (with token): 200 via rewrite proxy
- `/api/v1/json-sources` (with token): 200 via rewrite proxy
- No `localhost:8000` in frontend HTML or JS bundles

## Readiness Probe (FIX B)

`GET /api/v1/health/ready` (no auth): 200 — readiness probe now unauthenticated. Endpoint resides on backend reachable via host port 8000.

## CORS

Backend `BACKEND_CORS_ORIGINS` includes `http://localhost:3000` for direct browser→backend CORS fallback. Rewrite path (same-origin → Next.js → backend internal) does not require CORS.

## Regression Verification

All mandatory tests (1-11) and additional OA-01/OA-02 checks pass. See `ABBAD-INTEL-PART53-REGRESSION-TEST-RESULTS.md`.

## Files Referenced

| File | Role |
|------|------|
| `docker-compose.local.yml` | Unified compose topology (newsintel project) |
| `frontend/Dockerfile` | FIX A build args |
| `frontend/next.config.js` | FIX A rewrite configuration |
| `backend/app/main.py` | FIX B auth exemption |
| `.env.production.local` | Backend/runtime credentials (unchanged) |
| `.env` | NEXT_PUBLIC_API_URL empty (FIX A) |