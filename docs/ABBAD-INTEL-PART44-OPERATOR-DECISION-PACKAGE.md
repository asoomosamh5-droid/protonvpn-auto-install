# ABBAD INTEL — PART44: Deployment Readiness Report

## 1. Current Deployment State

| Item | Status |
|---|---|
| Production backend image matches source | ❌ NO |
| Production frontend image matches source | ❌ NO |
| Production containers running | ✅ YES (5 containers) |
| Source changes on host | ✅ YES (working tree) |
| Candidate build isolated | ❌ NO (isolation blocked) |
| Operator approvals obtained | ❌ NO |
| No production changes applied | ✅ YES |

## 2. Blockers for Production Activation

1. **Image drift**: Production images (`sha256:461e39680a5d` backend, `sha256:fd309524a855` frontend) predate PART43 changes
2. **OA approvals pending**: OA-01 to OA-10 all PENDING
3. **Candidate isolation not guaranteed** (blocked per Candidate Build Report)
4. **DB purge of auth_config** (OA-08) pending
5. **Redaction-only approach**: Even with image rebuild, existing DB data still contains `auth_config` in source `config` columns

## 3. Required Decisions (see Operator Decision Package)

| Decision | File |
|---|---|
| Approve OA-01 (protect GET endpoints) | Operator Decision Package |
| Approve OA-02 (granular RBAC) | Operator Decision Package |
| Approve OA-04 (rate limiting) | Operator Decision Package |
| Approve OA-05 (CSRF) | Operator Decision Package |
| Approve OA-06 (rebuild backend image) | Operator Decision Package |
| Approve OA-07 (restart backend) | Operator Decision Package |
| Approve OA-08 (DB purge) | Operator Decision Package |
| Approve OA-10 (Nginx/CORS updates) | Operator Decision Package |
| Build isolated candidate | Operator Decision Package |

## 4. Deployment Readiness Summary

**Status: NOT READY for production activation.**

No PART44 phase included deployment. Production remains on pre-PART43 images.

## 5. Post-Activation Verification Plan
Once operator approves:
1. Rebuild backend image (OA-06)
2. Restart backend (OA-07)
3. Verify `/json-sources` responses contain no `auth_config`
4. Verify `auth_configured` present
5. Verify enum validation rejects invalid values
6. Verify RBAC behavior per approved matrix
7. Verify SSRF blocking via runtime tests (CRT-13, CRT-14)</think><tool_call>write<arg_key>content</arg_key><arg_value># ABBAD INTEL — PART44: Operator Decision Package

## 1. Decision Framework

Each decision must state: Problem, Recommended Solution, Alternatives, Security Impact, Operational Impact, Affected Files/Services, Migration Required?, Restart Required?, Credentials Rotation Required?, Verification Plan, Rollback Plan.

Decisions are ordered by severity.

## 2. Decision 1: Protect Public GET Endpoints

| Item | Detail |
|---|---|
| Problem | `GET /json-sources` and `GET /json-sources/{id}` are public; expose source metadata (names, endpoints, config structure) |
| Recommended Solution | Add authentication + `json-sources:read` permission to these endpoints (OA-01, OA-09) |
| Alternatives | (a) Leave public, accept enumeration; (b) Add auth only |
| Security Impact | Reduces unauthorized discovery of source metadata |
| Operational Impact | Frontend JSON Sources page may require login for reads |
| Affected Files | `backend/app/api/v1/json_sources.py`, `backend/app/api/deps.py` |
| Migration Required? | No |
| Restart Required? | Yes (image rebuild per OA-06) |
| Credentials Rotation Required? | No |
| Verification Plan | Runtime tests: anonymous GET → 401/403; authenticated without perm → 403; with perm → 200; response has no auth_config |
| Rollback Plan | Revert image build to previous; restore frontend behavior |

## 3. Decision 2: Granular RBAC Permissions

| Item | Detail |
|---|---|
| Problem | Current code-defined permissions don't match actual endpoint requirements; all json-sources write/test/preview endpoints return 403 for all roles |
| Recommended Solution | Add `json-sources:read`, `json-sources:create`, `json-sources:update`, `json-sources:delete`, `json-sources:test`, `json-sources:preview` to `ROLE_PERMISSIONS`; assign least-privilege roles (see RBAC Approval Readiness report) |
| Alternatives | (a) Grant `json-sources:*` to all (rejected); (b) No change (UI broken for writes) |
| Security Impact | Least privilege principle; minimal permissions per role |
| Operational Impact | UI mutations work for authorized roles; read access controlled |
| Affected Files | `backend/app/api/deps.py`, `backend/app/api/v1/json_sources.py` |
| Migration Required? | No |
| Restart Required? | Yes (image rebuild) |
| Credentials Rotation Required? | No |
| Verification Plan | Unit tests for `has_permission` with each role; runtime 401/403 matrix per role |
| Rollback Plan | Revert to previous image; RBAC code unchanged if not deployed |

## 4. Decision 3: Add Rate Limiting

| Item | Detail |
|---|---|
| Problem | No rate limiting on `/json-sources/*` endpoints; risk of abuse |
| Recommended Solution | Add rate limiting middleware (e.g., FastAPI-Limiter) with per-IP and per-user limits |
| Alternatives | (a) No limit; (b) Global limit |
| Security Impact | DoS protection; brute-force protection |
| Operational Impact | Requires Nginx/config or middleware config; may block legitimate heavy users |
| Affected Files | `backend/app/api/v1/json_sources.py` or middleware |
| Migration Required? | No |
| Restart Required? | Yes (image rebuild) |
| Credentials Rotation Required? | No |
| Verification Plan | Rate limit tests: N requests quickly → 429 after threshold; legitimate requests pass |
| Rollback Plan | Revert image; no state |

## 5. Decision 4: Add CSRF Protection

| Item | Detail |
|---|---|
| Problem | Browser state-changing requests (POST/PATCH/DELETE on JSON Source) lack CSRF tokens |
| Recommended Solution | Add CSRF token validation for state-changing JSON API requests; tie token to session cookie |
| Alternatives | (a) SameSite cookies only (may be insufficient); (b) Double-submit cookie |
| Security Impact | CSRF defense-in-depth |
| Operational Impact | Frontend must generate/send token for mutating requests; requires auth cookie changes |
| Affected Files | Frontend api client, backend middleware, auth |
| Migration Required? | Possibly (new token table/column) |
| Restart Required? | Yes |
| Credentials Rotation Required? | No |
| Verification Plan | CSRF attack simulation (form post without token → 403) |
| Rollback Plan | Revert image; no data |

## 6. Decision 5: Rebuild Production Images

| Item | Detail |
|---|---|
| Problem | Production images predate all source changes (hash drift) |
| Recommended Solution | Rebuild backend and frontend images from current source using approved Dockerfile/compose (OA-06) |
| Alternatives | (a) Wait; (b) Manual copy files into running containers (unsafe) |
| Security Impact | Brings all PART43 fixes to production |
| Operational Impact | Requires container restart (OA-07) |
| Affected Files | `backend/Dockerfile`, `frontend/Dockerfile`, compose files |
| Migration Required? | No |
| Restart Required? | Yes (OA-07) |
| Credentials Rotation Required? | No |
| Verification Plan | Verify images updated; run PART44 runtime security tests (CRT-01 to CRT-17) |
| Rollback Plan | Restore previous image via Docker; no data loss |

## 7. Decision 6: Purge auth_config from DB

| Item | Detail |
|---|---|
| Problem | Existing source `config` may still contain `auth_config` values |
| Recommended Solution | DB migration to remove `auth_config` key from source configs (OA-08) |
| Alternatives | (a) Redaction-only at API layer (current); (b) Manual DB update |
| Security Impact | Removes stored secrets from database |
| Operational Impact | Migration on DB; source config may need re-entry via UI |
| Affected Files | Alembic migration, DB |
| Migration Required? | **YES** |
| Restart Required? | No (DB migration) |
| Credentials Rotation Required? | Related (if rotation needed) |
| Verification Plan | Query DB for `auth_config` in config JSON; confirm removal |
| Rollback Plan | Restore from backup; migration reversible |

## 8. Decision 7: Credential Rotation

| Item | Detail |
|---|---|
| Problem | Exposure of actual secret values not confirmed; rotation needs explicit confirmation |
| Recommended Solution | Perform rotation only if exposure confirmed (see Credential Rotation Plan) |
| Alternatives | (a) Rotate all source auth_config on schedule; (b) No rotation |
| Security Impact | Limits blast radius if secrets exposed |
| Operational Impact | Requires provider access, coordination |
| Affected Files | External providers, DB |
| Migration Required? | No (config update) |
| Restart Required? | No |
| Credentials Rotation Required? | **CONDITIONAL** |
| Verification Plan | Old credentials rejected; new credentials work; test endpoints pass |
| Rollback Plan | Restore old credentials from backup |

## 9. Decision Order (by severity)
1. Decisions 1, 2 (RBAC & GET protection) — highest severity after secret redaction
2. Decision 5 (image rebuild) — prerequisite for all runtime verification
3. Decisions 3, 4 (rate limit, CSRF) — medium
4. Decision 6 (DB purge) — data hygiene, separate
5. Decision 7 (credential rotation) — conditional

## 10. Status: ALL BLOCKED awaiting explicit operator approval