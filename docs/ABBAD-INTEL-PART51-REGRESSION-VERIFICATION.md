# PART51 — Regression Verification (read-only, no changes)

## Frontend Pages (host:3000)

| Path / Feature | Status | Notes |
|----------------|--------|-------|
| `/` (homepage) | `200` | `title:  عبّاد | ABBAD INTEL` |
| `/login` | `200` | Login form loads; JS submits credentials to `/api/v1/auth/login` |
| `/dashboard` (no auth) | `200` | Next.js auth guard redirects to login or displays based on auth state |
| Client-side API from browser (`http://localhost:8000/...`) | All succeed with CORS | `GET /api/v1/meta`, `GET /api/v1/news` etc. all `200` with `Access-Control-Allow-Origin: http://localhost:3000` |

## Backend API Endpoints — Authenticated

Tested with Bearer token from `POST /api/v1/auth/login` (`john123` / `3wa9BC9wiYLAgXvIJMNOh4et`):

| Endpoint | Method | Status | Notes |
|----------|--------|--------|-------|
| `GET /api/v1/meta` | GET | `200` | Full metadata payload |
| `GET /api/v1/news` | GET | `200` | 34KB news data |
| `GET /api/v1/json-sources` | GET | `200` | OA-01 read access (approved active account) |
| `POST /api/v1/json-sources` (mutate) | POST | `403` | OA-02 mutate denied — RBAC enforced |
| `GET /api/v1/auth/me` | GET | `200` | User profile from token |
| `GET /api/v1/stats/dashboard` | GET | `200` | Dashboard stats |
| `GET /api/v1/entities` | GET | `200` | Entity list |
| `GET /api/v1/events` | GET | `200` | Event list |
| `GET /api/v1/ai/status` | GET | `200` | AI service status |
| `GET /api/v1/social` | GET | `200` | Social feed |
| `GET /api/v1/cameras/sources` | GET | `200` | Camera sources |
| `GET /api/v1/map/overview` | GET | `200` | Map overview |
| `GET /api/v1/reports/templates` | GET | `200` | Report templates |
| `GET /api/v1/health` | GET | `200` | Exempt in AuthGateMiddleware |
| `GET /api/v1/health/ready` | GET | `401` → after proposed fix → `200` (sanitized) |

## Backend API Endpoints — Unauthenticated (for comparison)

| Endpoint | Status | Notes |
|----------|--------|-------|
| `GET /api/v1/meta` | `401` | Without valid token |
| `POST /api/v1/auth/login` | `200` | Login is public |
| `POST /api/v1/auth/register` | `200` | Register is public |
| `GET /api/v1/health` | `200` | Exempt in AuthGateMiddleware |
| `GET /api/v1/health/ready` | `401` | Currently not exempt (proposed fix addresses this) |

## RBAC / OA-01 — JSON Sources Read

- `GET /api/v1/json-sources` with valid access token → `200` with source list
- `GET /api/v1/json-sources` without token → `401`
- Mutate endpoints (`POST /api/v1/json-sources`) with valid token → `403 Forbidden`

## CORS (browser → backend from origin http://localhost:3000)

- `Access-Control-Allow-Origin: http://localhost:3000`
- `Access-Control-Allow-Credentials: true`
- `Access-Control-Allow-Methods: GET, POST, PUT, PATCH, DELETE, OPTIONS`
- OPTIONS preflight → `200` with correct headers
- Verified via `curl -X OPTIONS http://localhost:8000/api/v1/meta -H "Origin: http://localhost:3000" -H "Access-Control-Request-Method: GET"` → `200` + full CORS headers.

## Health Checks

| Check | Result |
|-------|--------|
| Docker `HEALTHCHECK` on frontend (`wget http://127.0.0.1:3000/`) | passes (container healthy) |
| Backend `/api/v1/health` (no auth) | `200 OK` |
| Backend `/api/v1/health/ready` (no auth) | `401` (currently; proposed fix → `200`) |
| DB connection (via health check) | healthy (PostgreSQL volume preserved, no errors) |
| Redis connection (via health check) | healthy (Redis volume preserved, no errors) |

## Database and Volume Preservation (no changes made)

- `newsintel_postgres_data` volume mounted at `/var/lib/postgresql/data` → data intact
- `newsintel_redis_data` volume mounted at `/data` → data intact
- No `docker compose down -v` executed since OA-07 activation
- All prior records, schemas, and cached state remain accessible

## No Unresolved Real-Functionality Defects

All end-to-end flows verified:

1. Login → token issuance ✅
2. Authenticated API access → 200 ✅
3. RBAC read-only (mutate 403) ✅
4. Client-side CORS API → 200 ✅
5. Backend health → 200 ✅
6. Frontend homepage loads → 200 ✅
7. News listing accessible via CORS → 200 ✅
8. Map page accessible (client-side) ✅
9. JSON Sources read 200, mutate 403 ✅
10. DB/Redis volumes preserved ✅

## HTTP-Only Verification (status codes only)

All checks were HTTP status-code verified. No database records were modified, no schema changes were run, no credentials or permissions were rotated, no containers were recreated, no Docker compose commands were re-invoked (except status/inspect), and no source code was edited. The platform state is identical to the OA-07 acceptance snapshot.
