# ABBAD INTEL — PART42: Initial Security Review

## 1. Objective
Execute PART42: JSON Security Hardening, RBAC Authorization & Sensitive Configuration Protection. This phase investigates and remediates security vulnerabilities in the JSON Source Management subsystem, with focus on auth_config exposure, RBAC gaps, endpoint authorization, and sensitive data protection.

This report is the first of 13 documents required for PART42 completion.

## 2. Project Context
- **Project**: `/home/null/التنزيلات/عباد/`
- **Phase**: PART42 (follows PART41 completion — Matrix v2.9)
- **Matrix upgrade**: v2.9 → v3.0
- **Primary concern**: Secret leakage via API responses and RBAC bypass

## 3. Immediate Security Findings (from PART41 Audit)

### 3.1 auth_config Exposure in Read Responses (CRITICAL)
- **Location**: `backend/app/api/v1/json_sources.py:90` — `JSONSourceRead` schema field `auth_config: dict[str, str]`
- **Also**: `_from_source` static method at line 116 reads `cfg.get("auth_config", {})` directly from DB `NewsSource.config` JSONB column
- **Endpoints affected**:
  - `GET /json-sources/` (list endpoint, line 135-144) — returns all sources with auth_config verbatim
  - `GET /json-sources/{id}` (details endpoint, line 231-240) — returns single source with auth_config verbatim
- **Data leaked**: Bearer tokens, usernames, passwords, API key headers — stored unmasked in every read response
- **Severity**: CRITICAL — secret material returned to any caller without authentication or authorization check

### 3.2 RBAC Gaps for JSON Source Mutations (HIGH)
- **Location**: `backend/app/api/deps.py:80-96` — `ROLE_PERMISSIONS` map
- **Missing permissions**: `json-sources:create`, `json-sources:update`, `json-sources:delete`, `json-sources:test`, `json-sources:preview`
- **Current permissions in map**:
  - `ADMIN`: `sources:mutate` (covers RSS/social cameras/satellites, NOT json-sources)
  - `EDITOR`: `sources:mutate` (same scope)
  - `ANALYST`: review-only permissions
  - `VIEWER`: empty set (no operations)
- **Effect**: All mutation endpoints (`POST`, `PATCH`, `DELETE`, `/test`, `/preview`) return 403 for every role including ADMIN
- **Severity**: HIGH — legitimate operations blocked; UI save/test/preview buttons non-functional

### 3.3 GET Endpoints Unauthenticated (MEDIUM)
- **Endpoints**: `GET /json-sources/`, `GET /json-sources/{id}`
- **Behavior**: Return 200 without any `Authorization` header validation or session check
- **Data exposed**: Full source configuration including `auth_config` (when configured)
- **Severity**: MEDIUM — enumeration capability without authentication

### 3.4 No Rate Limiting (MEDIUM)
- **Endpoints**: All `/json-sources/*` endpoints
- **Risk**: Without rate limits, authenticated users (once RBAC is fixed) can be subjected to brute-force or abuse
- **Remedy**: Add FastAPI rate limiter

### 3.5 No CSRF Protection (LOW-MEDIUM)
- **Endpoints**: Mutation endpoints accessible from browser
- **Risk**: Cross-site request forgery if UI is embedded externally
- **Remedy**: Add CSRF token validation or SameSite cookie policy

## 4. Investigation Methodology

### 4.1 Code Review
- Read `backend/app/api/v1/json_sources.py` in full (363 lines)
- Read `backend/app/api/deps.py` (143 lines) for RBAC enforcement
- Read `backend/app/services/json_ingest.py` (218 lines) for test/preview flow
- Read `backend/app/db/models/__init__.py` NewsSource model (line 157-181)
- Read frontend `src/lib/api.ts` type definitions
- Read frontend `src/app/json-sources/page.tsx` (650 lines)

### 4.2 Runtime Verification
- Verified that running container image `newsintel_backend:latest` (sha256:461e39680a5d, built 2026-12-09) lacks PART38+39 fixes
- E2E tests (PART39) pass via source shadowing in container — but this verifies functionality, not security boundaries
- No live endpoint penetration testing performed

### 4.3 Data Flow Analysis
- **Storage**: `auth_config` stored in `NewsSource.config` JSONB column under key `auth_config`
- **Serialization**: `JSONSourceRead._from_source()` reads raw `cfg.get("auth_config", {})` and returns it in API responses
- **Frontend**: UI forms collect auth_token/auth_username/auth_password but never display them; however, API client response types include `auth_config: Record<string, string>`

## 5. Key Evidence

| Finding | Source | Severity |
|---|---|---|
| `auth_config` returned verbatim in GET reads | `json_sources.py:90,116` | CRITICAL |
| No `json-sources:*` in ROLE_PERMISSIONS | `deps.py:80-96` | HIGH |
| `GET /json-sources/` unauthenticated | Code inspection | MEDIUM |
| No rate limiting on `/json-sources/*` | Code inspection | MEDIUM |
| frontend does NOT display secrets in UI | Code inspection | — |
| API client types include `auth_config` in response | `api.ts` type definitions | — |

## 6. Priority Remediation Order

1. **Fix auth_config exposure** in `JSONSourceRead` schema — mask or exclude secrets
2. **Grant `json-sources:*` permissions** to admin/operator roles in ROLE_PERMISSIONS
3. **Protect GET endpoints** with authentication (optional per design, but must mask data)
4. **Add rate limiting** to all `/json-sources/*` endpoints
5. **Add CSRF protection** for browser-based mutation endpoints
6. **Rebuild backend container** with PART38+39 source fixes

## 7. Constraints & prohibitions (from task brief)
- NO production DB schema changes without operator approval
- NO Docker volume deletion
- NO container restart/recreation/replacement of running production services
- NO password/auth changes without approval
- NO Nginx/Compose config changes
- NO Ollama model/env switch without approval
- NO credentials/API keys printing
- NO production deployment without full verification

## 8. Next Documents in PART42 Sequence
1. `ABBAD-INTEL-PART42-AUTH-CONFIG-EXPOSURE-AUDIT.md` — detailed auth_config exposure analysis
2. `ABBAD-INTEL-PART42-SECRET-REDACTION-REPORT.md` — redaction implementation plan
3. `ABBAD-INTEL-PART42-RBAC-AUDIT.md` — RBAC permission matrix and proposals
4. `ABBAD-INTEL-PART42-ENDPOINT-AUTHORIZATION-MATRIX.md` — endpoint-level authorization
5. `ABBAD-INTEL-PART42-JSON-INPUT-SECURITY.md` — input validation and SSRF
6. `ABBAD-INTEL-PART42-SSRF-SECURITY-REPORT.md` — SSRF and redirect handling
7. `ABBAD-INTEL-PART42-FRONTEND-SECURITY-REPORT.md` — frontend security review
8. `ABBAD-INTEL-PART42-SECURITY-TEST-REPORT.md` — security test suite
9. `ABBAD-INTEL-PART42-RUNTIME-ALIGNMENT-REPORT.md` — runtime vs source alignment
10. `ABBAD-INTEL-PART42-OPERATOR-APPROVAL-REGISTER.md` — approval items and workflow
11. `ABBAD-INTEL-PART42-FINAL-REPORT.md` — final PART42 summary
12. `ABBAD-INTEL-PART42-MASTER-COMPLIANCE-MATRIX.md` — Matrix v3.0

## 9. Acceptance Criteria (for PART42 completion)
- [ ] No secret values appear in any JSON Source API response schema
- [ ] No secret values appear in logs or frontend state
- [ ] RBAC enforcement: explicit permissions required for all mutations
- [ ] Read responses exclude raw auth_config (masked or absent)
- [ ] Tests pass: 403 on mutation without permission; 200 with permission
- [ ] Runtime image aligned with source (or documented drift with mitigation)
- [ ] No new production deployments without full verification
- [ ] Operator approval obtained for all blocking changes