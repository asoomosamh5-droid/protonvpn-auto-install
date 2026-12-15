# ABBAD INTEL — PART42: Operator Approval Register

## 1. Purpose
This register documents all changes requiring **operator approval** before implementation in production. Each item includes the change, rationale, current status, and approval decision.

**Requirement**: All backend/RBAC/migration/runtime changes require explicit operator approval per PART42 constraints.

## 2. Approval Items

### 2.1 Schema Change — Remove `auth_config` from `JSONSourceRead`

| Field | Details |
|---|---|
| **Change** | Remove `auth_config: dict[str, str]` from `JSONSourceRead` pydantic schema; replace with `auth_configured: bool`; update `_from_source()` serialization |
| **Location** | `backend/app/api/v1/json_sources.py:90,116` |
| **Rationale** | Secret redaction: `auth_config` values (bearer tokens, passwords, API keys) returned verbatim in read/create/update responses (CRITICAL severity) |
| **Impact** | Frontend type update (`api.ts:536`); backend rebuild; operator must rebuild and redeploy container |
| **Status** | ⏳ Pending operator approval |
| **Decision** | — |

### 2.2 RBAC Permission Grants

| Field | Details |
|---|---|
| **Change** | Add `json-sources:create`, `json-sources:update`, `json-sources:delete`, `json-sources:test`, `json-sources:preview` to `ROLE_PERMISSIONS` in `deps.py` |
| **Location** | `backend/app/api/deps.py:80-96` |
| **Rationale** | Mutations currently return 403 for ALL roles including ADMIN (HIGH severity). Required for functional UI: create, test, preview operations |
| **Proposed Grants**: |
| - `ADMIN`: `json-sources:create`, `json-sources:update`, `json-sources:delete`, `json-sources:test`, `json-sources:preview` |
| - `EDITOR`: `json-sources:create`, `json-sources:update`, `json-sources:test`, `json-sources:preview` |
| - `ANALYST`: `json-sources:test`, `json-sources:preview` (test/preview only) |
| - `VIEWER`: none |
| **Impact** | Allows mutations to succeed for authorized roles; no code changes beyond permission map |
| **Status** | ⏳ Pending operator approval |
| **Decision** | — |

### 2.3 Rate Limiting Middleware

| Field | Details |
|---|---|
| **Change** | Add FastAPI rate limiter dependency to all `/json-sources/*` endpoints |
| **Location** | `backend/app/api/v1/json_sources.py` (per-endpoint dependency) or global middleware |
| **Rationale** | Without rate limits, authenticated users can be subjected to brute-force or abuse (MEDIUM severity) |
| **Implementation** | Use `slowapi` or manual `AsyncLimiter` per endpoint |
| **Impact** | Adds HTTP 429 responses when rate exceeded; no functional API changes |
| **Status** | ⏳ Pending operator approval |
| **Decision** | — |

### 2.4 CSRF Protection

| Field | Details |
|---|---|
| **Change** | Add CSRF token validation or SameSite cookie policy for browser-accessible mutation endpoints |
| **Location** | Frontend forms + backend FastAPI CSRF middleware |
| **Rationale** | Mutation endpoints accessible from browser without CSRF protection (LOW-MEDIUM severity) |
| **Implementation** | Frontend: add CSRF token fetch + header; Backend: `fastapi_cors_middleware` or manual token check |
| **Impact** | UX impact: CSRF token required on each form submission |
| **Status** | ⏳ Pending operator approval |
| **Decision** | — |

### 2.5 Backend Container Rebuild

| Field | Details |
|---|---|
| **Change** | Rebuild `newsintel-backend` Docker image with PART38+39 fixes: auth_config redaction, RBAC additions, rate limiting, schema updates |
| **Location** | Docker build from `backend/Dockerfile`; redeploy container |
| **Rationale** | Current image `sha256:461e39680a5d` lacks PART38+39 fixes; contains auth_config exposure and missing RBAC |
| **Impact** | Service restart in production; zero-downtime via rolling update or new container + load balancer shift |
| **Status** | ⏳ Pending operator approval |
| **Decision** | — |

### 2.6 Frontend Type + Deploy Update

| Field | Details |
|---|---|
| **Change** | Update `frontend/src/lib/api.ts` to remove `auth_config` from `JSONSourceRead`; add `auth_configured: boolean`; rebuild and redeploy frontend container |
| **Location** | `frontend/src/lib/api.ts:500,518,536`; Docker build from `frontend/Dockerfile` |
| **Rationale** | Frontend types currently mirror backend exposure; must match schema after redaction |
| **Impact** | Frontend rebuild only (no backend DB changes); redeploy frontend container |
| **Status** | ⏳ Pending operator approval |
| **Decision** | — |

## 3. Approval Workflow

1. **Submit**: Engineer files approval request with change description, risk assessment, and rollback plan
2. **Review**: Security team and architecture review (≤48h)
3. **Approve/Reject**: Operator signs off with decision and timestamp
4. **Implement**: Change applied in staging environment first
5. **Verify**: Integration tests pass; manual verification of affected endpoints
6. **Deploy**: Production deployment with monitoring window
7. **Close**: Register entry marked `✅ Completed` with post-implementation review

## 4. Current Approval Count

| Status | Count |
|---|---|
| ⏳ Pending | 6 |
| ✅ Approved | 0 |
| ❌ Rejected | 0 |

## 5. Next Approvals Required

To proceed with PART42 remediation, operator approval is required for **all 6 items** above in sequence:
1. First: Schema change + rebuild (blocks all other fixes)
2. Second: RBAC grants (enables functional mutations)
3. Third-Fifth: Rate limiting, CSRF, frontend types (supporting improvements)
6. Sixth: Final deploy

**No changes may be applied to production without corresponding approval entry marked ✅ Completed.**

## 6. PART42 Completion Dependency

| Report | Requires Approval | Notes |
|---|---|---|
| Secret Redaction Report | ✅ `auth_config` schema change (Item 2.1) | Cannot verify redaction without schema change |
| RBAC Audit Report | ✅ Permission grants (Item 2.2) | Tests need RBAC to verify 403/200 behavior |
| Endpoint Matrix | ❌ No approval needed (documentation only) | Current state documented; remediation requires approval |
| Runtime Alignment | ❌ No approval needed (report only) | Documents drift; no changes |
| Final Report | ✅ All blocking approvals obtained | Completion depends on approvals |
| Master Matrix v3.0 | ❌ No approval needed (matrix update only) | Documentation of findings |

**Until approvals are obtained**, all remediation is blocked. Reports can be written and findings documented, but production changes require the above approval workflow.