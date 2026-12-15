# PART53 — Regression Test Results (Mandatory Suite 1-11 + Additional)

## Summary

All 11 mandatory regression tests pass after applying FIX A and FIX B. Additional OA-01/OA-02, JS leakage, and volume checks also pass. One pre-existing note: Redis readiness detail reports `"Failed to connect"` due to a pre-existing AUTH mismatch (Redis has no requirepass configured while backend sends REDIS_PASSWORD) — this predates FIX B and the HTTP 200 readiness contract still holds.

## Mandatory Regression Tests (1-11)

| # | Test | Expected | Actual | Status |
|---|------|----------|--------|--------|
| 1 | Frontend homepage `GET http://localhost:3000/` | 200 | 200 | ✅ PASS |
| 2 | Frontend login `GET http://localhost:3000/login` | 200 | 200 | ✅ PASS |
| 3 | Rewrite proxy `/api/v1/meta` (with token) via `http://localhost:3000/api/v1/meta` | 200 | 200 | ✅ PASS |
| 4 | Rewrite proxy `/api/v1/news` (with token) via `http://localhost:3000/api/v1/news` | 200 | 200 | ✅ PASS |
| 5 | `GET /api/v1/health/ready` (no auth) | 200 | 200 | ✅ PASS |
| 6 | Readiness response sanitized | No secrets in payload | Keys `status, checks, version`; check keys `name, healthy, detail` — no credentials/DSNs/hosts | ✅ PASS |
| 7 | Protected endpoint `/api/v1/meta` (no auth) | 401 | 401 | ✅ PASS |
| 8 | OA-01 read `/api/v1/json-sources` (no auth) | 401 | 401 | ✅ PASS |
| 9 | OA-02 mutate `POST /api/v1/json-sources` (with valid token) | 403 | 403 | ✅ PASS |
| 10 | Login works `POST /api/v1/auth/login` | Token returned | `access_token` present | ✅ PASS |
| 11 | PostgreSQL healthy (backend `/api/v1/health`) | 200 | 200, `status: ok` | ✅ PASS |

## Additional Verification

| Check | Result | Status |
|-------|--------|--------|
| OA-01 read with valid token `GET /api/v1/json-sources` | 200 | ✅ PASS |
| OA-02 mutate with valid token `POST /api/v1/json-sources` | 403 | ✅ PASS |
| Frontend HTML contains `localhost:8000` | False | ✅ PASS |
| Frontend JS bundle contains `localhost:8000` | False | ✅ PASS |
| Volumes present (`newsintel_postgres_data`, `newsintel_redis_data`) | Preserved | ✅ PASS |
| Backend `/api/v1/health` status | `ok` | ✅ PASS |

## Pre-Existing Note: Redis AUTH Mismatch

`check_redis_connection()` in `backend/app/core/redis_client.py` returns `False` because the backend sends `AUTH <password>` but Redis 7 has no password configured for the default user:
```
AuthenticationError('AUTH <password> called without any password configured for the default user. Are you sure your configuration is correct?')
```
This configuration mismatch is **pre-existing** (Redis container started without `--requirepass` while backend env includes `REDIS_PASSWORD`). It predates FIX A/FIX B and does not break the HTTP 200 readiness contract — `status` reports `"not_ready"` with sanitized `detail: "Failed to connect"`. Remediation (align Redis `--requirepass` or remove backend password) is out of scope for PART53 and tracked as a follow-up.

## Test Execution

- Executed via Python `requests` harness against live containers on host ports 3000 (frontend) and 8000 (backend)
- Authentication via `POST /api/v1/auth/login` with `john123` credentials; `Authorization: Bearer <token>` header for protected/rewrite tests
- Rewrite proxy tests hit `http://localhost:3000/api/v1/...` (browser path) to prove FIX A end-to-end

## Rollback-readiness

Previous images retained for rollback:
- `newsintel-frontend:oa06-candidate-20261212` (sha256:1a65b5ead39e...)
- `newsintel-backend:oa06-candidate-20261212` (sha256:9d602834064e...)