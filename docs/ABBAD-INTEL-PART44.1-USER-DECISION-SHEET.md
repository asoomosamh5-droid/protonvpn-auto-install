# ABBAD INTEL — PART44.1: User Decision Sheet

## 1. Purpose

Read-only, text-only decision interface for the user (operator). For each OA-01 to OA-10, present: the problem, why the action is needed, what will change, risks, what will not change, previous and subsequent tests, and a recommendation (APPROVE / REJECT / DEFER) with justification. **This phase does not implement anything.** All items remain PENDING.

---

## 2. OA-01 — Protect Public GET Endpoints

**What is the problem?**
`GET /json-sources` and `GET /json-sources/{id}` have no authentication or permission checks. Any unauthenticated caller can enumerate all JSON Source records (names, endpoints, method, record_path, field_mappings, `auth_configured`).

**Why is this action needed?**
Source metadata enumeration exposes internal configuration structure. The endpoint has no functional need for public access (frontend is behind auth).

**What will change?**
- `backend/app/api/deps.py`: add `json-sources:read` to `ROLE_PERMISSIONS`
- `backend/app/api/v1/json_sources.py`: add `require_permission("json-sources:read")` to the two GET endpoints

**What are the risks?**
- Frontend JSON Sources page may require login for read operations; operators without the permission lose read access (mitigated by granting the permission to roles).
- No data loss; access control only.

**What will NOT change?**
- POST/PATCH/DELETE/test/preview behavior.
- All existing source redaction (already done, SA-01 to SA-05).
- Database data.

**Tests (previous):**
- 13/13 PART43 security regression tests pass (source-level; redaction, enum validation, SSRF, input validation).
- Frontend tsc 0 errors.

**Tests (subsequent, if approved):**
- Anonymous GET /json-sources → 401/403
- Authenticated without permission → 403
- Authenticated with `json-sources:read` → 200, no `auth_config` in response

**Recommendation:** APPROVE (justification: confirmed exposure of source metadata to unauthenticated callers; low risk; aligns with least-privilege RBAC; evidence-based).

---

## 3. OA-02 — Granular Create/Update/Delete Permissions

**What is the problem?**
`ROLE_PERMISSIONS` contains no `json-sources` permissions. All mutating endpoints (POST, PATCH, DELETE, /test, /preview) return 403 for every role, including ADMIN. Frontend JSON Source mutations are non-functional.

**Why is this action needed?**
RBAC gap: least-privilege permission model requires granular per-action permissions; current state breaks the product for all users and grants no path to enforce least privilege.

**What will change?**
- `backend/app/api/deps.py`: add `json-sources:create`, `json-sources:update`, `json-sources:delete`, `json-sources:test`, `json-sources:preview`
- `backend/app/api/deps.py`: assign least-privilege roles
- `backend/app/api/v1/json_sources.py`: apply `require_permission(...)` to mutating endpoints

**What are the risks?**
- Role assignment choices could over-grant; mitigated by documented least-privilege matrix in RBAC Approval Readiness report.

**What will NOT change?**
- Read endpoint access control (OA-01).
- Source redaction, enum validation (already done).
- Database data.

**Tests (previous):**
- 13/13 PART43 regression tests; RBAC audit reports document "all mutations 403 for all roles incl. ADMIN".

**Tests (subsequent, if approved):**
- Per-role matrix: ADMIN (all 5), OPERATOR (create/update/test/preview, not delete), ANALYST (test/preview), VIEWER (read only).

**Recommendation:** APPROVE (justification: RBAC gap confirmed by source review; product broken without it; least-privilege design documented).

---

## 4. OA-03 — Wildcard `json-sources:*` Support

**What is the problem?**
`has_permission()` uses exact match only; no wildcard support exists.

**Why is this action needed?**
Convenience for roles that should implicitly hold all `json-sources:*` permissions. Optional; not required for correctness.

**What will change?**
- `backend/app/api/deps.py`: `has_permission()` gains wildcard check: `permission == "json-sources:*"` or permission endswith(":*").

**What are the risks?**
- Could weaken exact-match security if implemented carelessly (e.g., accepting any permission when wildcard). Mitigated by exact-match-first logic.

**What will NOT change?**
- No permission grants are added unless operator assigns the wildcard to a role.

**Tests (previous):**
- None specific (RBAC unit tests not yet written for has_permission).

**Tests (subsequent, if approved):**
- User with `json-sources:*` → all granular checks pass.
- User with specific perms only → specific pass only.

**Recommendation:** DEFER (justification: optional convenience; not required for security; confirmed no bug — exact match works for explicit permissions).

---

## 5. OA-04 — Add Rate Limiting Middleware

**What is the problem?**
No rate limiting on `/json-sources/*` endpoints.

**Why is this action needed?**
DoS protection; prevents brute-force enumeration and abuse of test/preview endpoints.

**What will change?**
- Add limiter (e.g., slowapi) to `/json-sources/*` endpoints with per-IP limits: reads 60/min, writes 10/min, test/preview 5/min. Returns 429 with `Retry-After`.

**What are the risks?**
- Legitimate heavy users may be blocked; must choose limits carefully.

**What will NOT change?**
- Auth/RBAC behavior (OA-01/OA-02 unaffected).
- Response contract for successful requests.

**Tests (previous):**
- Source search: no limiter found.

**Tests (subsequent, if approved):**
- Burst requests → 429 after threshold; spaced requests → 200; per-IP independent.

**Recommendation:** APPROVE (justification: DoS surface confirmed by absence of any limiting; MEDIUM priority; standard mitigation).

---

## 6. OA-05 — Add CSRF Protection

**What is the problem?**
Browser state-changing requests (POST/PATCH/DELETE on JSON Source) lack CSRF token validation.

**Why is this action needed?**
CSRF defense for authenticated browser mutations.

**What will change?**
- Backend CSRF middleware + token generation; frontend includes token in mutating fetch calls (header `X-CSRF-Token`).
- May require token storage (DB table/column) if not using signed cookies.

**What are the risks?**
- Frontend changes required; if token scheme is wrong, UI mutations break. Requires auth sessions to exist first (login flow).

**What will NOT change?**
- GET endpoints; non-browser clients unaffected (they just need no token or token).

**Tests (previous):**
- Source search: no CSRF found.

**Tests (subsequent, if approved):**
- POST without token → 403; POST with valid token → 200.

**Recommendation:** DEFER (justification: optional defense-in-depth; MEDIUM priority; requires frontend coordination; can be added after OA-01/OA-02 since mutations only usable for authorized roles).

---

## 7. OA-06 — Rebuild Production Backend Image

**What is the problem?**
Production backend image (`sha256:461e39680a5d`) predates all PART43 source changes. Source fixes (secret redaction, enum validation) are not in production runtime.

**Why is this action needed?**
Source-level verification passed but production would not reflect fixes; deployment readiness requires image match.

**What will change?**
- New backend Docker image built from current source (includes SA-01 to SA-05 fixes plus any approved OA-01/OA-02/OA-03/OA-04/OA-05 code changes).
- Image tag may change (e.g., `newsintel-backend:latest`).

**What are the risks?**
- Image rebuild failure could leave production without the fixes (rollback plan exists: restore previous tag).
- Restart downtime (~5-10s) for OA-07.

**What will NOT change?**
- Database data; source code files; compose files (if image rebuild via existing Dockerfile, compose may need image reference update if tag changes — check).

**Tests (previous):**
- 13/13 tests pass in source; runtime tests 0/17 (candidate unavailable).

**Tests (subsequent, if approved):**
- Image hash differs; source grep confirms redaction code in image.
- PART44 runtime security tests (CRT-01 to CRT-17) if candidate available.

**Recommendation:** APPROVE (justification: image drift confirmed; without rebuild, no source fix reaches production; HIGH priority).

---

## 8. OA-07 — Restart Production Backend Container

**What is the problem?**
New image (OA-06) not activated; container still runs old image.

**Why is this action needed?**
To activate OA-06 image and any approved source changes (OA-01, OA-02, OA-04, OA-05) in production.

**What will change?**
- Container `newsintel_backend` restarted with new image. ~5-10s downtime.

**What are the risks?**
- Brief downtime; if new image fails health check, rollback to previous image possible (OA-06 rollback plan).

**What will NOT change?**
- Database; frontend; nginx.

**Tests (previous):**
- None.

**Tests (subsequent, if approved):**
- Container `Up` with new image hash; health endpoint 200; PART44 runtime verification suite.

**Recommendation:** APPROVE (justification: prerequisite for any source fix activation; OA-06 gates it).

---

## 9. OA-08 — Purge `auth_config` from Database

**What is the problem?**
Redaction removes `auth_config` from API READ responses, but existing source `config` rows in DB may still contain `auth_config` values (residual storage; redaction is API-layer only).

**Why is this action needed?**
Remove stored secrets from the database to reduce blast radius; the API redaction does not purge data.

**What will change?**
- New Alembic migration to remove `auth_config` key from `news_sources.config` JSONB.
- DB data modified (config columns).

**What are the risks?**
- Data loss if migration wrong; requires DB access; rollback requires DB backup.
- Sources that use auth_config for outbound tests would need re-entry of credentials.

**What will NOT change?**
- API response redaction (already done).
- No credential rotation is implied by purge.

**Tests (previous):**
- No DB access in sandbox; presence of `auth_config` in DB NOT VERIFIED.

**Tests (subsequent, if approved):**
- Query: no rows with `config ? 'auth_config'`.
- Source test endpoints still function (credentials may need re-entry).

**Recommendation:** DEFER (justification: presence in DB unverified; requires explicit DB access; redaction-only approach is the current safe default; treat as optional cleanup).

---

## 10. OA-09 — Add Authentication Requirement to Public GET Endpoints

**What is the problem?**
Even if OA-01 defines `json-sources:read`, the GET endpoints do not apply the permission dependency; they remain public.

**Why is this action needed?**
Enforce the OA-01 permission on the GET endpoints; without this, the permission definition alone does not protect the endpoints.

**What will change?**
- `backend/app/api/v1/json_sources.py`: add `require_permission("json-sources:read")` to `GET /json-sources` and `GET /json-sources/{id}`.

**What are the risks?**
- Same as OA-01: authenticated users without permission lose read access; frontend must handle 401/403 for reads.

**What will NOT change?**
- Other endpoints; redaction.

**Tests (previous):**
- None.

**Tests (subsequent, if approved):**
- Same as OA-01 verification.

**Recommendation:** APPROVE (justification: required for OA-01 to have effect; confirmed GET endpoints are public; HIGH priority).

---

## 11. OA-10 — Update Nginx/CORS/Security Headers

**What is the problem?**
No Nginx config for rate-limit headers (`Retry-After`), security headers, or CORS policy for the JSON API.

**Why is this action needed?**
If OA-04 (rate limiting) is approved, Nginx should pass through rate-limit responses and enforce security headers. CORS should allow the frontend origin if cross-origin requests exist.

**What will change?**
- Nginx config: security headers, `Retry-After` passthrough, optional rate limit zone for `/json-sources`.
- Then Nginx reload/restart.

**What are the risks?**
- Nginx config errors can break the whole frontend; must test.

**What will NOT change?**
- Application code; DB.

**Tests (previous):**
- PART36 Nginx Investigation documented current config.

**Tests (subsequent, if approved):**
- Security headers present in responses; rate limit 429 includes `Retry-After`; CORS preflight works.

**Recommendation:** DEFER (justification: conditional on OA-04; LOW-MED priority; only needed if rate limiting approved).

---

## 4. Overall Recommendation Summary

| OA ID | Recommendation | Rationale |
|---|---|---|
| OA-01 | APPROVE | Confirmed exposure of source metadata to unauthenticated callers |
| OA-02 | APPROVE | Confirmed RBAC gap; product broken for mutations |
| OA-03 | DEFER | Optional convenience; exact-match already functional |
| OA-04 | APPROVE | DoS/abuse surface confirmed; standard mitigation |
| OA-05 | DEFER | Optional defense-in-depth; requires frontend coordination |
| OA-06 | APPROVE | Image drift confirmed; required for any source fix to reach production |
| OA-07 | APPROVE | Prerequisite for OA-06 activation |
| OA-08 | DEFER | Presence in DB unverified; redaction-only is safe default |
| OA-09 | APPROVE | Required to enforce OA-01 on GET endpoints |
| OA-10 | DEFER | Conditional on OA-04 |

---

## 12. Final Status Declaration

All items remain **PENDING**. None of the above recommendations constitute approval. No implementation will occur in this phase. The operator must issue explicit APPROVE / REJECT / DEFER per item before any execution.