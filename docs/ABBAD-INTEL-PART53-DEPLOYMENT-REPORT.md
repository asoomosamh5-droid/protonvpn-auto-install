# PART53 — Deployment Report

## Summary

Deployed `newsintel-frontend:oa06-candidate-20261213` (FIX A) and `newsintel-backend:oa06-candidate-20261213` (FIX B) into the OA-07 unified topology. Both containers healthy. Volumes and database preserved. Rollback images retained.

## Deploy Procedure Executed

1. **FIX A edits** (frontend):
   - `frontend/Dockerfile`: removed `ARG NEXT_PUBLIC_API_URL=http://localhost:8000` default; added `ARG NEXT_PUBLIC_API_URL_INTERNAL=http://backend:8000`
   - `frontend/next.config.js`: split browser `apiBase` (relative `/api/v1`) from server-side `apiInternalUrl` (`http://backend:8000`); rewrite destination uses `apiInternalUrl`
   - `docker-compose.local.yml`: removed runtime `NEXT_PUBLIC_API_URL` from frontend; updated image tag to `oa06-candidate-20261213`
   - `.env`: set `NEXT_PUBLIC_API_URL=` (empty)
2. **FIX B edit** (backend):
   - `backend/app/main.py` line 95: `_EXEMPT_EXACT = {"/api/v1/health", "/api/v1/health/ready", "/health"}`
3. **Build frontend image:**
   `docker build -t newsintel-frontend:oa06-candidate-20261213 ./frontend`
4. **Build backend image:**
   `docker build -t newsintel-backend:oa06-candidate-20261213 ./backend`
5. **Redeploy containers:**
   `docker compose -f docker-compose.local.yml -p newsintel up -d --force-recreate frontend backend`
6. **Verify:**
   - `docker inspect` confirmed new image IDs running
   - Containers healthy: `newsintel_backend:8000`, `newsintel_frontend:3000`
   - Rewrite proxy, readiness probe, OA-01/OA-02 checks all pass

## Runtime State

| Container | Image | Ports | Health |
|-----------|-------|-------|--------|
| newsintel_backend | newsintel-backend:oa06-candidate-20261213 | 8000 | healthy |
| newsintel_frontend | newsintel-frontend:oa06-candidate-20261213 | 3000 | healthy |
| newsintel_db | postgres:16-alpine | 5433 (host) → 5432 | healthy |
| newsintel_redis | redis:7-alpine | 6380 (host) → 6379 | healthy |

## Environment / Config

- Backend: `env_file: .env.production.local` + compose overrides (`POSTGRES_HOST=db`, `REDIS_HOST=redis`, `BACKEND_CORS_ORIGINS` extended with `:3000` origins)
- Frontend: no runtime `NEXT_PUBLIC_API_URL`; build-time `NEXT_PUBLIC_API_URL_INTERNAL=http://backend:8000` baked into rewrite manifest; browser `NEXT_PUBLIC_API_URL` empty → relative `/api/v1`
- Networks: `newsintel_data` (external, db/redis/backend), `newsintel_newsintel_net` (external, backend/frontend) — both preserved

## Data Preservation

- Volumes `newsintel_postgres_data` and `newsintel_redis_data` preserved; no `down -v` executed
- PostgreSQL and Redis containers untouched (not recreated)
- No credential changes; `.env.production.local` unchanged
- Database data intact; OA-01/OA-02 regression checks pass

## Rollback

**Frontend:** revert Dockerfile/next.config.js/compose/.env per `ABBAD-INTEL-PART53-FIX-A-IMPLEMENTATION.md`, then `docker compose ... up -d --force-recreate frontend` on `oa06-candidate-20261212`.

**Backend:** revert `main.py` line 95, redeploy `newsintel-backend:oa06-candidate-20261212`.

Previous image tags retained:
- `newsintel-frontend:oa06-candidate-20261212`
- `newsintel-backend:oa06-candidate-20261212`

## Follow-ups (out of scope for PART53)

1. **Redis AUTH mismatch** (pre-existing): align Redis `--requirepass` with backend `REDIS_PASSWORD` (or remove password from backend env) so `/api/v1/health/ready` reports `status: ready`. FIX B's HTTP 200 contract already satisfied.
2. Confirm `docker-compose.local.yml` frontend `NEXT_PUBLIC_API_URL_INTERNAL` is build-arg only (already correct — not runtime env; compose preserves build default via Dockerfile ARG). No further wiring needed.
3. Consider removing `localhost:8000` CORS fallback once rewrite path is sole browser path (optional hardening; CORS remains functional).

## Verification

See `ABBAD-INTEL-PART53-REGRESSION-TEST-RESULTS.md` — all 11 mandatory tests pass.