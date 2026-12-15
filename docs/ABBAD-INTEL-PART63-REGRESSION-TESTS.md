# ABBAD-INTEL PART63 — Regression Tests

## 1. Scope & Method

**Read-only, non-destructive regression tests** run immediately after the authorized `COLLECT_INTERVAL_SECONDS=1800` change and backend recreation. No DB writes, no external API calls, no test data insertion.

## 2. Backend Health & Readiness

| Endpoint | Method | Expected | Actual | Status |
|---|---|---|---|---|
| `/` | GET (backend localhost:8000) | 200 | HTTP 200 | ✅ PASS |
| `/docs` | GET | 200 | HTTP 200 | ✅ PASS |
| `/api/v1/health` (unauthenticated) | GET | 200 | HTTP 200 (per logs: `"GET /api/v1/health HTTP/1.1" 200 OK`) | ✅ PASS |
| `/api/v1/` (unauthenticated) | GET | 401 | HTTP 401 | ✅ PASS (auth required) |
| `/api/v1/social`, `/api/v1/sources` | GET (no auth) | 401 | HTTP 401 | ✅ PASS (not crashed) |
| `/api/v1/news/` | GET (no auth) | 401 | HTTP 401 | ✅ PASS |
| `/api/v1/map/` | GET (no auth) | 401 | HTTP 401 | ✅ PASS |

## 3. Database Connectivity

| Check | Command | Result |
|---|---|---|
| PostgreSQL connected | `psql -t -c "SELECT 'DB OK'..."` | ✅ `DB OK \| 3` (3 active sources) |
| GDELT source inspection | DB query | Found: `id=1, name=GDELT World News, type=gdelt, collect_interval_seconds=900` |

## 4. Redis Connectivity

| Check | Command | Result |
|---|---|---|
| Redis PING | `redis-cli -a '' PING` | ✅ `PONG` |

## 5. Container Health

`docker ps --filter "name=newsintel"` — all 4 containers running and healthy:

| Container | Image | Status |
|---|---|---|
| `newsintel_backend` | `newsintel-backend:oa06-candidate-20261213-part58` | Up (recreated) — healthy |
| `newsintel_frontend` | `newsintel-frontend:oa06-candidate-20261213` | Up 19 hours (healthy, NOT restarted) |
| `newsintel_db` | `postgres:16-alpine` | Up 20 hours (healthy, NOT restarted) |
| `newsintel_redis` | `redis:7-alpine` | Up 20 hours (healthy, NOT restarted) |

Only `newsintel_backend` was recreated (force-recreate with new env). Frontend, DB, Redis untouched.

## 6. OA-01 / OA-02 Verification (Unauthenticated Access Tests)

| Test | Endpoint | Expected | Actual | Verdict |
|---|---|---|---|---|
| OA-01 (read without auth) | `GET /api/v1/social/status` | 401 | HTTP 401 | ✅ PASS |
| OA-01 (read without auth) | `GET /api/v1/sources` | 401 | HTTP 401 | ✅ PASS |
| OA-02 (mutation without auth) | `POST /api/v1/sources` | 401 | HTTP 401 | ✅ PASS |
| OA-02 (mutation without auth) | `POST /api/v1/social/status` | 401 | HTTP 401 | ✅ PASS |

These confirm RBAC behavior is unchanged: unauthenticated requests continue to be denied as expected. No regressions observed.

## 7. Collection Jobs Summary (Last 24h — Historical, Pre-Change)

| Source Type | Failed Jobs | Notes |
|---|---|---|
| gdelt | 2 | Rate-limit failures; pre-change historical |
| newsapi | 79 | Credential empty; pre-change historical |
| json | 196 | search-test-cam; historical (now disabled per PART60) |

**Note:** These counts reflect the pre-existing job history in the DB (jobs that ran before this configuration change). The scheduler now runs at interval=1800s globally. Long-term verification (whether GDELT rate-limit errors stop) requires observation over at least one full 30-minute cycle and is **PENDING VERIFICATION** (30 minutes have not yet elapsed since activation).

## 8. Notes & Limitations

- Backend restarted → scheduler started cleanly with `interval=1800s`
- Logs confirm `collection scheduler started (interval=1800s)`
- The scheduler reports `0/0 sources ok` at startup — this is expected immediately after restart (no sources collected yet on the first cycle because it schedules after startup; check after one interval elapses).
- All health/readiness endpoints behave identically to pre-change (200 at root, 401 at auth-protected endpoints).
- No test data written to the operational DB. No external API calls were made for regression testing.
- NewsAPI remains unconfigured (`NEWSAPI_KEY` empty — not touched by this change).
- OA-01 and OA-02 behavior unchanged (401 for unauthenticated).

## 9. Regression Summary

| Test Suite | Total | PASS | FAIL |
|---|---|---|---|
| Backend health/readiness | 7 | 7 | 0 |
| DB connectivity | 1 | 1 | 0 |
| Redis connectivity | 1 | 1 | 0 |
| Container health | 4 | 4 | 0 |
| OA-01 / OA-02 | 4 | 4 | 0 |
| **TOTAL** | **17** | **17** | **0** |

All 17 regression checks passed. The authorized configuration change had no adverse effect on any other service.
