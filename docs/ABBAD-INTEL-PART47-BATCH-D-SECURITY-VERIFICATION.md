# ABBAD INTEL — PART47: Batch D — Security Verification

## Purpose

Verify login, authentication, RBAC, and secret-redaction behavior after Batch A+B+C (runtime active with OA-01 source changes). **Not executed in PART47** — preparation only.

---

## Preconditions

- Batch A+B+C executed: unified runtime with OA-01 changes active in production image.
- Backend API reachable at `localhost:8000/api/v1/*`; frontend at `localhost:3000`.
- Test user credentials exist in DB (or will be created via operator action outside this batch).
- Frontend session-token mechanism unchanged (`api.ts:103-108`).

## Required Approvals

| Approval | Status | Why Needed Here |
|---|---|---|
| OA-01 | SOURCE-IMPLEMENTED | Runtime active via OA-06/OA-07; verification only |
| None additional | — | Read-only verification |

## Exact Files / Services Affected

| Area | Files / Endpoints | Check |
|---|---|---|
| AuthGate | `backend/app/api/middleware/auth_gate.py` | Bearer required on `/api/v1/*` |
| OA-01 read perm | `deps.py` lines 86/92/96/99; `json_sources.py` lines 139/238 | GET `/json-sources` & `/{id}` require `json-sources:read` |
| Mutations | `json_sources.py` lines 178/253/320/338/358 | POST/PATCH/DELETE/test/preview require `json-sources:mutate`/`test`/`preview` (403 for all roles until OA-02) |
| Redaction | `json_sources.py` `JSONSourceRead` model, `_from_source` | `auth_config` never in response; `auth_configured: boolean` only |
| Frontend token | `frontend/src/lib/api.ts:103-108` | Bearer auto-attached when session token exists |

## Commands to Execute Later (read-only verification)

```bash
# D0. Preflight: verify OA-01 source still in place
grep -c "json-sources:read" backend/app/api/deps.py
grep -n 'require_permission("json-sources:read")' backend/app/api/v1/json_sources.py

# D1. Anonymous access to protected endpoints (should be 401)
curl -s -o /dev/null -w "%{http_code}\n" http://localhost:8000/api/v1/json-sources
curl -s -o /dev/null -w "%{http_code}\n" http://localhost:8000/api/v1/json-sources/1
# Expected: 401 (no Bearer token) — AuthGate enforces auth first

# D2. Invalid/expired token (should be 401)
curl -s -o /dev/null -w "%{http_code}\n" -H "Authorization: Bearer invalid" http://localhost:8000/api/v1/json-sources
# Expected: 401

# D3. Valid token BUT missing json-sources:read permission (should be 403)
# Requires a test user with VIEWER role (which has json-sources:read via OA-01)
# If no such user exists, operator creates one; then:
TOKEN=<valid_viewer_token>
curl -s -o /dev/null -w "%{http_code}\n" -H "Authorization: Bearer $TOKEN" http://localhost:8000/api/v1/json-sources
# Expected: 200 (VIEWER has json-sources:read via OA-01)
# For a user WITHOUT json-sources:read (e.g., custom role without it): 403

# D4. Mutation endpoints (POST/PATCH/DELETE/test/preview) — all roles should get 403 (OA-02 not active)
TOKEN=<valid_admin_token>
curl -s -o /dev/null -w "%{http_code}\n" -X POST http://localhost:8000/api/v1/json-sources -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" -d '{"name":"x","url":"http://x","config":{}}'
curl -s -o /dev/null -w "%{http_code}\n" -X PATCH http://localhost:8000/api/v1/json-sources/1 -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" -d '{"name":"y"}'
curl -s -o /dev/null -w "%{http_code}\n" -X DELETE http://localhost:8000/api/v1/json-sources/1 -H "Authorization: Bearer $TOKEN"
curl -s -o /dev/null -w "%{http_code}\n" -X POST http://localhost:8000/api/v1/json-sources/1/test -H "Authorization: Bearer $TOKEN"
curl -s -o /dev/null -w "%{http_code}\n" -X POST http://localhost:8000/api/v1/json-sources/1/preview -H "Authorization: Bearer $TOKEN"
# Expected: ALL 403 (json-sources:mutate/test/preview not in any role)

# D5. Redaction verification — GET /json-sources/{id} response schema
TOKEN=<valid_token>
curl -s -H "Authorization: Bearer $TOKEN" http://localhost:8000/api/v1/json-sources/1 | jq .
# Expected: response has 'auth_configured: boolean'; NO 'auth_config' field

# D6. Connector configs endpoint (EP-3 — public exception)
curl -s -o /dev/null -w "%{http_code}\n" http://localhost:8000/api/v1/json-sources/connectors
# Expected: 200 (public, no auth dependency — per PART44 PUBLIC-ENDPOINT-DECISIONS)

# D7. Frontend token attach (manual browser test or integration)
# 1. Login via UI → token stored in localStorage/cookies
# 2. Visit JSON Sources page → network tab shows Bearer token on /json-sources requests
# Expected: Authorization header present when user logged in

# D8. Source test re-run (if host pytest available)
cd /home/null/التنزيلات/عباد/backend
python -m pytest tests/test_oa01_read_permission.py tests/test_part43_security.py -v
# Expected: 13/13 + 13/13 PASS
```

## Expected Results

| Check | Expected | Verifies |
|---|---|---|
| Anonymous GET /json-sources | 401 | AuthGate active |
| Authenticated + has `json-sources:read` | 200 | OA-01 runtime active |
| Authenticated without perm | 403 | RBAC enforced |
| All mutations (any role) | 403 | OA-02 not active (correct) |
| GET response schema | `auth_configured` present; NO `auth_config` | Redaction |
| `/connectors` public | 200 | EP-3 exception |
| Frontend sends Bearer | Observed in network tab | Token attach works |
| PART43 + OA-01 tests | 26/26 PASS | No regression |

## Rollback

N/A — read-only. If OA-01 behavior broken, Batch A rollback (restore previous image).

## Verification Evidence (at execution time)

- [ ] `curl` outputs for D1–D6 recorded (HTTP codes + response bodies)
- [ ] Frontend network tab screenshot or log showing `Authorization: Bearer <token>`
- [ ] `pytest` output: 26 tests PASS
- [ ] Redaction: JSON response schema shown with `auth_configured`, no `auth_config`

## Notes

- Test user creation/credentials are **operator actions outside this batch**.
- OA-02 (mutations) is intentionally NOT active; 403 for all roles is correct behavior for this batch.
- No credentials or passwords displayed in any output.

---

*Batch D prepared, not executed. No commands run in PART47.*
