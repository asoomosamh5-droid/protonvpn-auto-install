# ABBAD INTEL — PART44.1: Approval Review Report (OA-01 to OA-10)

## 1. Purpose

Detailed review of all 10 Operator Approval items (OA-01 through OA-10) extracted from PART43 and PART44 reports. Each item is analyzed with required fields. No implementation or approval execution — review only.

Source documents:
- `ABBAD-INTEL-PART43-OPERATOR-APPROVAL-REGISTER.md`
- `ABBAD-INTEL-PART44-OPERATOR-DECISION-PACKAGE.md`
- `ABBAD-INTEL-PART44-OA-01-TO-OA-10-RECONCILIATION.md`
- `ABBAD-INTEL-PART44-MASTER-COMPLIANCE-MATRIX.md` (v3.2)

---

## 2. OA-01: Add `json-sources:read` Permission

| Field | Value |
|---|---|
| **Approval ID** | OA-01 |
| **Original Description** | Add `json-sources:read` permission to `ROLE_PERMISSIONS` in `backend/app/api/deps.py` to restrict public GET endpoints |
| **Security Priority** | HIGH |
| **Current Status** | PENDING |
| **Problem** | `GET /json-sources` and `GET /json-sources/{id}` are currently public (no auth, no permission check). Any unauthenticated caller can enumerate all JSON Source configurations (names, endpoints, method, record_path, field_mappings, `auth_configured` flag). Source metadata exposure risk. |
| **Recommended Action** | 1. Add `"json-sources:read"` to `ROLE_PERMISSIONS` for appropriate roles (ADMIN, OPERATOR, ANALYST per RBAC matrix). 2. Add `require_permission("json-sources:read")` dependency to `GET /json-sources` and `GET /json-sources/{id}` endpoints in `backend/app/api/v1/json_sources.py`. |
| **Files/Services Affected** | `backend/app/api/deps.py` (ROLE_PERMISSIONS), `backend/app/api/v1/json_sources.py` (GET endpoints), `backend/app/api/deps.py` (require_permission) |
| **Database Impact** | NO — permission is code-defined in `ROLE_PERMISSIONS` dict; no schema change |
| **Runtime Impact** | YES — requires image rebuild (OA-06) + container restart (OA-07) to take effect in production |
| **Permission Impact** | YES — adds new permission `json-sources:read`; modifies authorization behavior for GET endpoints |
| **Credential Impact** | NO |
| **Dependencies** | Prerequisite for: OA-02 (granular perms depend on read permission existing), OA-09 (auth requirement on GET depends on OA-01 permission) |
| **Rollback** | Revert image to previous tag; no data changes; RBAC code revert removes permission |
| **Verification** | 1. Anonymous `GET /json-sources` → 401/403. 2. Authenticated without `json-sources:read` → 403. 3. Authenticated with `json-sources:read` → 200. 4. Response contains no `auth_config`. |

---

## 3. OA-02: Add Granular Create/Update/Delete Permissions

| Field | Value |
|---|---|
| **Approval ID** | OA-02 |
| **Original Description** | Add granular permissions `json-sources:create`, `json-sources:update`, `json-sources:delete`, `json-sources:test`, `json-sources:preview` to `ROLE_PERMISSIONS`; assign least-privilege roles |
| **Security Priority** | HIGH |
| **Current Status** | PENDING |
| **Problem** | Current `ROLE_PERMISSIONS` has no `json-sources:*` permissions. All mutating endpoints (POST, PATCH, DELETE, /test, /preview) return 403 for ALL roles including ADMIN. Frontend UI mutations are non-functional for all users. |
| **Recommended Action** | 1. Add 5 granular permissions to `ROLE_PERMISSIONS` dict in `backend/app/api/deps.py`. 2. Assign per role: ADMIN gets all 5; OPERATOR gets create/update/test/preview; ANALYST gets read/test/preview; VIEWER gets read only. 3. Apply `require_permission(...)` to each mutating endpoint in `json_sources.py`. |
| **Files/Services Affected** | `backend/app/api/deps.py` (ROLE_PERMISSIONS, has_permission), `backend/app/api/v1/json_sources.py` (POST/PATCH/DELETE/test/preview endpoints) |
| **Database Impact** | NO — permissions are code-defined |
| **Runtime Impact** | YES — requires image rebuild (OA-06) + container restart (OA-07) |
| **Permission Impact** | YES — adds 5 new permissions; enables UI mutations for authorized roles |
| **Credential Impact** | NO |
| **Dependencies** | DEPENDS ON OA-01 — granular permissions require `json-sources:read` to exist first (RBAC design coherence) |
| **Rollback** | Revert image; no data changes |
| **Verification** | Per-role matrix: ADMIN (all 5 → 200), OPERATOR (create/update/test/preview → 200, delete → 403), ANALYST (test/preview → 200, create/update/delete → 403), VIEWER (all 5 → 403). Unit tests for `has_permission` with each role. |

---

## 4. OA-03: Add Wildcard `json-sources:*` Support

| Field | Value |
|---|---|
| **Approval ID** | OA-03 |
| **Original Description** | Modify `has_permission()` in `backend/app/api/deps.py` to support wildcard `json-sources:*` matching all granular permissions |
| **Security Priority** | MEDIUM |
| **Current Status** | PENDING |
| **Problem** | Current `has_permission()` does exact string match only. No wildcard support. Convenience for admin roles who need all permissions. |
| **Recommended Action** | Add wildcard check in `has_permission(current_user, "json-sources:*")` that returns True if user has any `json-sources:*` permission granted. Implement as suffix match on permission string. |
| **Files/Services Affected** | `backend/app/api/deps.py` (has_permission function) |
| **Database Impact** | NO |
| **Runtime Impact** | YES — requires image rebuild (OA-06) + restart (OA-07) |
| **Permission Impact** | YES — changes authorization logic; enables wildcard assignment |
| **Credential Impact** | NO |
| **Dependencies** | DEPENDS ON OA-01 and OA-02 — wildcard only meaningful if granular permissions exist |
| **Rollback** | Revert `has_permission()` to exact-match only; no data changes |
| **Verification** | Unit test: user with `json-sources:*` → all granular checks pass; user without wildcard but with specific perms → specific pass only. |

---

## 5. OA-04: Add Rate Limiting Middleware

| Field | Value |
|---|---|
| **Approval ID** | OA-04 |
| **Original Description** | Add rate limiting middleware (e.g., FastAPI-Limiter / slowapi) to `/json-sources/*` endpoints |
| **Security Priority** | MEDIUM |
| **Current Status** | PENDING |
| **Problem** | No rate limiting on any `/json-sources/*` endpoints. Risk of DoS, brute-force enumeration, credential stuffing on test/preview endpoints. |
| **Recommended Action** | 1. Add rate limiting dependency (e.g., `slowapi` with Redis backend). 2. Configure per-IP limits: read endpoints 60/min, write endpoints 10/min, test/preview 5/min. 3. Apply as FastAPI dependency on router or individual endpoints. 4. Return 429 with `Retry-After` header. |
| **Files/Services Affected** | `backend/app/api/v1/json_sources.py` (router/endpoints), new middleware file, `requirements.txt` (slowapi, redis), `docker-compose.yml` (if Redis not already present for limiter) |
| **Database Impact** | NO — uses Redis for counters (already present) |
| **Runtime Impact** | YES — requires image rebuild (OA-06) + restart (OA-07) |
| **Permission Impact** | NO — independent of RBAC |
| **Credential Impact** | NO |
| **Dependencies** | Independent of OA-01/OA-02; DEPENDS ON OA-10 (Nginx rate limit headers) if Nginx-level limiting also desired |
| **Rollback** | Revert image; remove middleware; no data changes |
| **Verification** | 1. Burst requests to `/json-sources` → 429 after threshold. 2. Legitimate spaced requests → 200. 3. Different IPs independent. 4. Authenticated users tracked by user ID if available. |

---

## 6. OA-05: Add CSRF Protection

| Field | Value |
|---|---|
| **Approval ID** | OA-05 |
| **Original Description** | Add CSRF token validation for browser state-changing requests (POST/PATCH/DELETE on JSON Source) |
| **Security Priority** | MEDIUM |
| **Current Status** | PENDING |
| **Problem** | Browser-based mutations (create/update/delete/test/preview via UI) lack CSRF tokens. Vulnerable to cross-site request forgery if user authenticated. |
| **Recommended Action** | 1. Generate CSRF token on login/session (store in secure HttpOnly cookie + expose via meta tag/header). 2. Require `X-CSRF-Token` header on all state-changing JSON API endpoints. 3. Validate token matches session. 4. Frontend: include token in all mutating fetch calls. |
| **Files/Services Affected** | Backend: new CSRF middleware, session handling. Frontend: `src/lib/api.ts` (add token to mutating requests), login/page components (token retrieval). `requirements.txt` (csrf library if needed). |
| **Database Impact** | POSSIBLE — may need token store table/column if not using signed cookies |
| **Runtime Impact** | YES — requires image rebuild (OA-06) + restart (OA-07); frontend rebuild also |
| **Permission Impact** | NO |
| **Credential Impact** | NO |
| **Dependencies** | Independent of OA-01/OA-02; but requires authenticated sessions (OA-01/OA-09 for GET auth helps) |
| **Rollback** | Revert images; remove CSRF checks; no data changes if using signed cookies |
| **Verification** | 1. Form POST without token → 403. 2. Form POST with valid token → 200. 3. Token rejected after logout/session expiry. 4. Cross-origin form submission blocked. |

---

## 7. OA-06: Rebuild Production Backend Image

| Field | Value |
|---|---|
| **Approval ID** | OA-06 |
| **Original Description** | Rebuild `newsintel_backend:latest` Docker image from current source code (includes all PART43 source changes) |
| **Security Priority** | HIGH |
| **Current Status** | PENDING |
| **Problem** | Production backend image `sha256:461e39680a5d` predates all PART43 source changes. Source fixes (secret redaction, enum validation, `auth_configured`) exist only in working tree. Production runtime lacks all security fixes. |
| **Recommended Action** | Build new image: `docker build -t newsintel-backend:latest ./backend` (or via compose). Use existing `backend/Dockerfile`. Tag and push if registry used. |
| **Files/Services Affected** | `backend/Dockerfile`, `backend/app/` (all source), `docker-compose.prod.yml` (image tag reference) |
| **Database Impact** | NO |
| **Runtime Impact** | YES — image rebuild is prerequisite for OA-07 (container restart) |
| **Permission Impact** | NO — but activates OA-01/OA-02/OA-03/OA-04/OA-05 code changes |
| **Credential Impact** | NO |
| **Dependencies** | GATES OA-07 (restart). Should include all approved OA-01 through OA-05 code changes in the built image. |
| **Rollback** | Restore previous image tag (`docker tag newsintel-backend:previous newsintel-backend:latest`); restart container with old image |
| **Verification** | 1. Image hash changed from `461e39680a5d`. 2. `docker run --rm newsintel-backend:latest grep -r auth_config /app/app/api/v1/json_sources.py` confirms absence. 3. Unit tests pass in image. 4. PART44 runtime security tests (CRT-01 to CRT-17) if candidate available. |

---

## 8. OA-07: Restart Production Backend Container

| Field | Value |
|---|---|
| **Approval ID** | OA-07 |
| **Original Description** | Restart `newsintel_backend` container with new image built in OA-06 |
| **Security Priority** | HIGH |
| **Current Status** | PENDING |
| **Problem** | New image (OA-06) not activated until container restarted. |
| **Recommended Action** | `docker compose -f docker-compose.prod.yml restart backend` (or `docker compose up -d --force-recreate backend`). Verify health check passes. |
| **Files/Services Affected** | `docker-compose.prod.yml`, running container `newsintel_backend` |
| **Database Impact** | NO |
| **Runtime Impact** | YES — brief downtime during restart (~5-10s) |
| **Permission Impact** | NO — activates permission changes from OA-01/OA-02/OA-03 |
| **Credential Impact** | NO |
| **Dependencies** | BLOCKED BY OA-06 — cannot restart with new image until built |
| **Rollback** | `docker compose -f docker-compose.prod.yml restart backend` with previous image tag (restored in OA-06 rollback) |
| **Verification** | 1. Container status `Up` with new image hash. 2. Health endpoint `GET /api/v1/health` → 200. 3. PART44 runtime verification: secret redaction, enum validation, RBAC, SSRF, rate limiting (if OA-04), CSRF (if OA-05). |

---

## 9. OA-08: Purge `auth_config` from Database

| Field | Value |
|---|---|
| **Approval ID** | OA-08 |
| **Original Description** | Database migration to remove `auth_config` key from existing JSON Source `config` JSON columns |
| **Security Priority** | MEDIUM |
| **Current Status** | PENDING |
| **Problem** | API response redaction (PART43) removes `auth_config` from READ responses, but `auth_config` values may still exist in DB `config` column for sources created before PART43. Residual data risk. |
| **Recommended Action** | 1. Create Alembic migration: `UPDATE news_sources SET config = config - 'auth_config' WHERE config ? 'auth_config';` (PostgreSQL JSONB). 2. Run migration on production DB. 3. Verify no `auth_config` keys remain. |
| **Files/Services Affected** | New Alembic migration file, production PostgreSQL database |
| **Database Impact** | **YES** — modifies data in `news_sources.config` column |
| **Runtime Impact** | NO — DB migration only; no container restart needed |
| **Permission Impact** | NO |
| **Credential Impact** | RELATED — if secrets purged, rotation (OA-08/rotation plan) may be needed for affected sources |
| **Dependencies** | Independent of OA-01/OA-02/OA-06/OA-07; but RELATED to credential rotation plan. Requires DB access (not available in sandbox). |
| **Rollback** | Restore DB from backup taken before migration; migration is reversible (add key back) |
| **Verification** | 1. Query: `SELECT id, config FROM news_sources WHERE config ? 'auth_config';` → 0 rows. 2. API responses still redact (no regression). 3. Source test/preview still works (auth_config used only for outbound requests). |

---

## 10. OA-09: Add Authentication Requirement to Public GET Endpoints

| Field | Value |
|---|---|
| **Approval ID** | OA-09 |
| **Original Description** | If OA-01 approved, add `require_permission("json-sources:read")` dependency to `GET /json-sources` and `GET /json-sources/{id}` endpoints |
| **Security Priority** | HIGH (conditional on OA-01) |
| **Current Status** | PENDING |
| **Problem** | Even with `json-sources:read` permission defined (OA-01), GET endpoints remain public unless the permission dependency is explicitly added. |
| **Recommended Action** | Add `require_permission("json-sources:read")` as FastAPI dependency to both GET endpoints in `json_sources.py`. |
| **Files/Services Affected** | `backend/app/api/v1/json_sources.py` (GET endpoints) |
| **Database Impact** | NO |
| **Runtime Impact** | YES — requires image rebuild (OA-06) + restart (OA-07) |
| **Permission Impact** | YES — enforces OA-01 permission on GET endpoints |
| **Credential Impact** | NO |
| **Dependencies** | **DEPENDS ON OA-01** — cannot enforce permission that doesn't exist |
| **Rollback** | Revert dependency addition; image rollback via OA-06/OA-07 |
| **Verification** | Same as OA-01 verification: anonymous → 401/403; without perm → 403; with perm → 200. |

---

## 11. OA-10: Update Nginx/CORS/Security Headers

| Field | Value |
|---|---|
| **Approval ID** | OA-10 |
| **Original Description** | Update Nginx configuration for rate limiting support, CORS headers, security headers if OA-04 approved |
| **Security Priority** | LOW-MEDIUM (conditional on OA-04) |
| **Current Status** | PENDING |
| **Problem** | If rate limiting (OA-04) is implemented at application layer, Nginx may need config for: rate limit zones, `Retry-After` header passthrough, security headers (`X-Frame-Options`, `Content-Security-Policy`, `Referrer-Policy`). |
| **Recommended Action** | 1. Add `limit_req_zone` for `/json-sources` if Nginx-level limiting desired. 2. Ensure security headers in Nginx `server` block. 3. CORS: verify `Access-Control-Allow-Origin` matches frontend origin. |
| **Files/Services Affected** | Nginx config (typically `/etc/nginx/nginx.conf` or site config), `docker-compose.prod.yml` (if Nginx config mounted) |
| **Database Impact** | NO |
| **Runtime Impact** | YES — Nginx reload/restart required (`nginx -s reload`) |
| **Permission Impact** | NO |
| **Credential Impact** | NO |
| **Dependencies** | **DEPENDS ON OA-04** — only needed if rate limiting approved and Nginx-layer limiting desired |
| **Rollback** | Revert Nginx config; `nginx -s reload` |
| **Verification** | 1. Security headers present in responses. 2. Rate limit 429 includes `Retry-After`. 3. CORS preflight works. 4. No mixed content warnings. |

---

## 12. Summary Table

| ID | Priority | Status | DB Impact | Runtime Impact | Perm Impact | Cred Impact | Key Dependency |
|---|---|---|---|---|---|---|---|
| OA-01 | HIGH | PENDING | NO | YES (via OA-06/07) | YES | NO | — |
| OA-02 | HIGH | PENDING | NO | YES (via OA-06/07) | YES | NO | OA-01 |
| OA-03 | MEDIUM | PENDING | NO | YES (via OA-06/07) | YES | NO | OA-01, OA-02 |
| OA-04 | MEDIUM | PENDING | NO | YES (via OA-06/07) | NO | NO | — |
| OA-05 | MEDIUM | PENDING | POSSIBLE | YES (via OA-06/07) | NO | NO | — |
| OA-06 | HIGH | PENDING | NO | YES (build) | NO | NO | OA-01..OA-05 (code inclusion) |
| OA-07 | HIGH | PENDING | NO | YES (restart) | NO | NO | OA-06 |
| OA-08 | MEDIUM | PENDING | **YES** | NO | NO | RELATED | — |
| OA-09 | HIGH | PENDING | NO | YES (via OA-06/07) | YES | NO | OA-01 |
| OA-10 | LOW-MED | PENDING | NO | YES (nginx reload) | NO | NO | OA-04 |

---

## 13. Notes

- **All items remain PENDING** — no operator approvals obtained.
- **No prohibited changes applied** in this review.
- Source-level fixes (SA-01 to SA-05) already implemented and verified; do not require operator approval.
- Runtime activation of any OA-01 through OA-10 requires OA-06 (rebuild) and OA-07 (restart) as minimum deployment chain.