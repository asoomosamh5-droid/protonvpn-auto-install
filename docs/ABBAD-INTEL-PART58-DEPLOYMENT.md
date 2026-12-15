# PART58 — Deployment Report

## Deployment Command

```bash
docker compose -f docker-compose.local.yml -p newsintel up -d --force-recreate backend
```

## Deployed Services

| Service | Image | Status |
|---------|-------|--------|
| `newsintel_backend` | `newsintel-backend:oa06-candidate-20261213-part58` | healthy (Up ~2 min) |
| `newsintel_frontend` | `newsintel-frontend:oa06-candidate-20261213` | healthy (unchanged) |
| `newsintel_db` | `postgres:16-alpine` | healthy (unchanged) |
| `newsintel_redis` | `redis:7-alpine` | healthy (unchanged) |

## Minimal Compose Change

One change to `docker-compose.local.yml`:

```diff
-    image: newsintel-backend:oa06-candidate-20261213
+    image: newsintel-backend:oa06-candidate-20261213-part58
```

This was the minimum required change (backend image reference update) to deploy the new backend image. Frontend image reference unchanged.

## Container Recreation Scope

Only `newsintel_backend` was recreated:
- `docker compose -f docker-compose.local.yml -p newsintel up -d --force-recreate backend`
- `--force-recreate backend` limits recreation to the backend service only

## What Was NOT Restarted
- `newsintel_frontend` — untouched
- `newsintel_db` — untouched
- `newsintel_redis` — untouched
- No `docker compose down -v` executed

## Database & Volumes
- All volumes preserved: `newsintel_postgres_data`, `newsintel_redis_data`, `newsintel-pro_postgres_data`, `newsintel-pro_redis_data`
- No schema changes, no migrations, no data modifications

## Runtime Verification (post-deploy)

| Check | Result |
|-------|--------|
| Backend container healthy | ✅ |
| Backend health `200, status: ok` | ✅ |
| Redis readiness `status: ready`, `redis.healthy: true` | ✅ |
| `check_redis_connection()` → `True` | ✅ |
| `/api/v1/map/events` → `200` (with token) | ✅ |
| `/api/v1/map/events` → `401` (no token) | ✅ |
| `/api/v1/map/news` → `200` | ✅ |
| `/api/v1/map/overview` → `200` | ✅ |
| `/api/v1/correlation/sources-to-events` → `200` | ✅ |
| Frontend `/map` page → `200` | ✅ |
| Frontend `/news` page → `200` | ✅ |

## Verification Summary
All containers healthy; the map fix is deployed; no regressions detected. See PART58 final report for full test results.