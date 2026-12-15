# ABBAD INTEL — OA-01 Implementation Plan

## Document Metadata

| Field | Value |
|---|---|
| OA ID | OA-01 |
| Status | APPROVED (operator decision received 2026-12-12) |
| Document type | Implementation plan (read-only validation) |
| Project root | `/home/null/التنزيلات/عباد/` |
| Docs path | `docs/ABBAD-INTEL-OA-01-IMPLEMENTATION-PLAN.md` |
| Decision reference | `ABBAD-INTEL-PART44.1-APPROVAL-REVIEW.md`, `ABBAD-INTEL-PART44.1-USER-DECISION-SHEET.md`, `ABBAD-INTEL-PART44.1-APPROVAL-DEPENDENCY-GRAPH.md`, `ABBAD-INTEL-PART44.1-EXECUTION-SEQUENCE.md`, `ABBAD-INTEL-PART44-OPERATOR-DECISION-PACKAGE.md`, `ABBAD-INTEL-PART44-OA-01-TO-OA-10-RECONCILIATION.md`, `ABBAD-INTEL-PART44-RBAC-APPROVAL-READINESS.md`, `ABBAD-INTEL-PART44-PUBLIC-ENDPOINT-DECISIONS.md`, `ABBAD-INTEL-PART45-OPERATOR-ACTION-PLAN.md`, `ABBAD-INTEL-PART45-FINAL-REPORT.md` |

**This plan has been prepared but NOT executed.** No source files, configuration files, databases, Docker images, containers, Nginx configs, or production assets have been modified as part of this task. Implementation requires a separate task approved by the operator.

---

## 1. Original Approval Wording (Authoritative)

Extracted verbatim from `ABBAD-INTEL-PART44.1-APPROVAL-REVIEW.md` Section 2:

| Field | Value |
|---|---|
| **Approval ID** | OA-01 |
| **Original Description** | Add `json-sources:read` permission to `ROLE_PERMISSIONS` in `backend/app/api/deps.py` to restrict public GET endpoints |
| **Security Priority** | HIGH |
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

## 2. Exact Scope

### In scope (OA-01 only)
1. Add `"json-sources:read"` permission key to `ROLE_PERMISSIONS` in `backend/app/api/deps.py`.
2. Grant `"json-sources:read"` to specific roles in `ROLE_PERMISSIONS` — role assignment is part of OA-01 (the original wording says "for appropriate roles (ADMIN, OPERATOR, ANALYST per RBAC matrix)"). **This plan does NOT assume or pre-commit to any specific role set; the operator must confirm role assignments before implementation.**
3. Add `require_permission("json-sources:read")` FastAPI dependency to `GET /json-sources` (`list_json_sources`, line 136-145) and `GET /json-sources/{id}` (`get_json_source`, line ~231-240) in `backend/app/api/v1/json_sources.py`.

### Out of scope (NOT OA-01)
- `GET /json-sources/connectors` (EP-3): explicitly left public per `ABBAD-INTEL-PART44-PUBLIC-ENDPOINT-DECISIONS.md` Section 4 (frontend requires it; metadata non-sensitive).
- POST/PATCH/DELETE/test/preview endpoints: governed by OA-02/OA-05, not OA-01.
- Wildcard `json-sources:*` support: OA-03 (DEFER per decision sheet).
- Rate limiting: OA-04.
- CSRF: OA-05.
- Image rebuild/restart: OA-06/OA-07 (runtime activation, not source change).
- DB purge of `auth_config`: OA-08.
- `require_permission("json-sources:read")` on GET endpoints treated as separate approval gate OA-09; however OA-01's "Recommended Action" already includes adding this dependency. Per `ABBAD-INTEL-PART44.1-EXECUTION-SEQUENCE.md` Section 4 Step 9 note: "OA-09 is technically part of OA-01 implementation, but task treats them as separate approvals. Sequence: OA-01 → OA-09."

### Clarification on OA-01 vs OA-09
OA-01 defines the permission + applies it to GET endpoints. OA-09 (conditional on OA-01) adds `require_permission("json-sources:read")` to GET endpoints. Both approve the same code change at different gate points. Operator has APPROVED OA-01 only; OA-09 remains PENDING unless the operator explicitly extends approval to it. This plan documents OA-01's full recommended action but flags that OA-09 confirmation is needed if treated as a separate gate.

---

## 3. Implementation Targets Inspected

### File A: `backend/app/api/deps.py`

**Lines 80-96 — `ROLE_PERMISSIONS`:**
```python
ROLE_PERMISSIONS: dict[str, set[str]] = {
    "ADMIN": {
        "users:manage", "audit:read", "settings:manage",
        "sources:mutate", "collect:trigger", "events:review", "ai:use",
        "media:create", "cameras:mutate", "cameras:read",
        "satellites:mutate", "satellites:read",
    },
    "EDITOR": {
        "sources:mutate", "events:review", "ai:use", "media:create",
        "collect:trigger", "cameras:read",
        "satellites:read",
    },
    "ANALYST": {
        "events:review", "ai:use", "collect:trigger",
    },
    "VIEWER": set(),
}
```
- No `json-sources:*` permissions exist currently.
- `VIEWER` has empty set → all permissions return False for VIEWER.

**Lines 120-143 — `has_permission()` and `require_permission()`:**
```python
async def has_permission(user: User, permission: str) -> bool:
    roles = await get_effective_roles(user)
    return any(permission in ROLE_PERMISSIONS.get(r, set()) for r in roles)

def require_permission(permission: str):
    async def _dep(current_user: Annotated[User, Depends(get_current_user)]) -> User:
        if not await has_permission(current_user, permission):
            # audit log_action then raise 403
            ...
            raise HTTPException(403, detail="Insufficient permissions")
        return current_user
    return _dep
```
- Enforcement mechanism: exact string match (`permission in ROLE_PERMISSIONS.get(r, set())`), no wildcard support (OA-03 would add wildcard, not OA-01).
- `require_permission` internally depends on `get_current_user`, which depends on `OAuth2PasswordBearer` (`/api/v1/auth/login`) and returns 401 if no valid Bearer token.

**Lines 22-60 — `get_current_user()`:**
- Decodes JWT access token; queries DB for User; checks `account_status == "active"` and `user.is_active`; returns 401 for invalid token, 403 for non-active accounts.

### File B: `backend/app/api/v1/json_sources.py`

**Line 136-145 — `list_json_sources`:**
```python
@router.get("", response_model=List[JSONSourceRead])
async def list_json_sources(active_only: bool = False):
    """List all registered JSON intelligence sources."""
```
- No `Depends(...)` at all → public, bypasses AuthGate? No — AuthGateMiddleware in `main.py` blocks all `/api/v1/*` paths without a valid token BEFORE reaching FastAPI dependencies. So at runtime in production, unauthenticated callers get 401 from AuthGate; but the endpoint itself has no application-level permission check. Once past AuthGate (authenticated), anyone can call it regardless of role.

**Line ~231-240 — `get_json_source`:**
```python
@router.get("/{source_id}", response_model=JSONSourceRead)
async def get_json_source(source_id: int):
    """Get a single JSON intelligence source configuration."""
```
- Same: no `Depends(require_permission(...))` → public past AuthGate.

**Line 148-169 — `list_json_connector_configs` (EP-3):**
- Left public; out of scope for OA-01.

**Line 172-176 — `create_json_source`:** `Depends(require_permission("json-sources:mutate"))` → `json-sources:mutate` is NOT in `ROLE_PERMISSIONS` → always 403 for all roles (documented bug).

**Lines ~246, 313, 331, 351 — PATCH/DELETE/test/preview:** use `json-sources:mutate`, `json-sources:test`, `json-sources:preview` — none exist in `ROLE_PERMISSIONS`.

### File C: `backend/app/main.py` — `AuthGateMiddleware`
- Intercepts all HTTP `/api/v1/*` requests except exempt paths (`/api/v1/health`, `/health`, `/api/v1/auth/*`).
- Returns 401 `{"detail": "Not authenticated"}` if no Bearer token.
- Returns 401 if token invalid; 403 if account not active; 403 if `must_change_password` and not on self-service path.
- This means even today, unauthenticated `GET /json-sources` → 401 from AuthGate. OA-01 adds a SECOND layer: application-level `json-sources:read` permission check so authenticated-but-unauthorized callers get 403.

### File D: `frontend/src/lib/api.ts`
- Line 743: `getJsonSources: () => request<JSONSourceRead[]>(`/json-sources/${activeOnly ? "?active_only=true" : ""}`)` — **no `auth=true` flag**.
- Line 747: `getJsonSource: (id: number) => request<JSONSourceRead>(`/json-sources/${id}`)` — **no `auth=true` flag**.
- Line 103-108 `request()`: `auth` parameter defaults to `false`; if `auth=false` and no stored token, no `Authorization` header is sent. So the frontend currently calls GET /json-sources without auth.
- TypeScript type `JSONSourceRead` (line 536) has `auth_configured: boolean` and does NOT have `auth_config` — consistent with PART43 redaction (source-level fix already applied).

**Frontend impact:** After OA-01 implementation, `getJsonSources` and `getJsonSource` will receive 401/403 if called without a valid token+permission. The frontend `request()` function (line 109-111) already handles 401 by attempting silent refresh. The frontend UI must be updated to require login for the JSON Sources page and handle 403 gracefully (show "insufficient permissions"). This is a frontend coordination item, not a blocking dependency — backend will enforce regardless.

---

## 4. Current Authentication Behavior

| Scenario | Current result (pre-OA-01) |
|---|---|
| Anonymous GET /json-sources | AuthGateMiddleware returns 401 `{"detail": "Not authenticated"}` (at runtime). At FastAPI level: no dependency, but AuthGate blocks first. |
| Anonymous GET /json-sources/{id} | Same as above. |
| Authenticated user (any role), GET /json-sources | 200 `List[JSONSourceRead]` (auth only, no permission check). |
| Authenticated user (any role), GET /json-sources/{id} | 200 `JSONSourceRead`. |

**Key observation:** AuthGate provides runtime-level authentication (Bearer token required). OA-01 adds application-level authorization (`json-sources:read` permission) on top of AuthGate. The two layers are complementary: AuthGate = "who are you / are you active"; OA-01 = "are you allowed to read JSON sources".

---

## 5. Current RBAC Behavior

| Endpoint | Method | Permission dependency | Permission in ROLE_PERMISSIONS? | Result for all roles |
|---|---|---|---|---|
| GET /json-sources | GET | None | N/A | 200 (public past AuthGate) |
| GET /json-sources/{id} | GET | None | N/A | 200 (public past AuthGate) |
| GET /json-sources/connectors | GET | None | N/A | 200 (public; left public by design) |
| POST /json-sources | POST | `json-sources:mutate` | NO | 403 for all roles incl. ADMIN |
| PATCH /json-sources/{id} | PATCH | `json-sources:mutate` | NO | 403 for all roles incl. ADMIN |
| DELETE /json-sources/{id} | DELETE | `json-sources:mutate` | NO | 403 for all roles incl. ADMIN |
| POST /json-sources/{id}/test | POST | `json-sources:test` | NO | 403 for all roles incl. ADMIN |
| POST /json-sources/{id}/preview | POST | `json-sources:preview` | NO | 403 for all roles incl. ADMIN |

`ROLE_PERMISSIONS` does not contain any `json-sources:*` key. `has_permission()` uses exact-match only (no wildcard).

---

## 6. Required Permission Name and Enforcement Mechanism

| Item | Value |
|---|---|
| Permission name | `json-sources:read` (exact string, no wildcard) |
| Definition location | `ROLE_PERMISSIONS` dict in `backend/app/api/deps.py` (add as a new key alongside existing role entries) |
| Enforcement | `require_permission("json-sources:read")` FastAPI dependency added to `list_json_sources` and `get_json_source` |
| Enforcement function | Existing `has_permission(user, "json-sources:read")` → exact string match against `ROLE_PERMISSIONS[role]` sets |
| Denial behavior | `require_permission` raises `HTTPException(403, detail="Insufficient permissions")` and audits `auth.permission_denied` |
| Preceding gate | AuthGateMiddleware (`get_current_user` via `oauth2_scheme`) must pass first (valid Bearer token, active account) |
| Wildcard support | NO — not introduced by OA-01 (wildcard is OA-03, DEFER) |

---

## 7. Expected Behavior After OA-01 Implementation

### 7.1 Anonymous users (no Bearer token)
| Endpoint | Status code | Body |
|---|---|---|
| GET /json-sources | 401 | `{"detail": "Not authenticated"}` (from AuthGateMiddleware) |
| GET /json-sources/{id} | 401 | `{"detail": "Not authenticated"}` |
| GET /json-sources/connectors | 200 (unchanged, left public) |

### 7.2 Authenticated users WITHOUT `json-sources:read` permission
| Endpoint | Status code | Body |
|---|---|---|
| GET /json-sources | 403 | `{"detail": "Insufficient permissions"}` (from `require_permission`) |
| GET /json-sources/{id} | 403 | `{"detail": "Insufficient permissions"}` |
| GET /json-sources/connectors | 200 (unchanged) |

Audit row `auth.permission_denied` written with `{"permission": "json-sources:read"}`.

### 7.3 Authorized users (authenticated + `json-sources:read` in their role)
| Endpoint | Status code | Body |
|---|---|---|
| GET /json-sources | 200 | `List[JSONSourceRead]` — `auth_config` field absent; `auth_configured` present |
| GET /json-sources/{id} | 200 | `JSONSourceRead` — `auth_config` field absent; `auth_configured` present |
| GET /json-sources/connectors | 200 (unchanged) |

---

## 8. ADMIN and Operator Implications

### ADMIN role
- Currently has NO `json-sources:*` permissions (ROLE_PERMISSIONS ADMIN set lacks them). All mutating endpoints return 403 even for ADMIN (documented bug).
- Under OA-01, if ADMIN is granted `json-sources:read`, ADMIN can read sources. ADMIN would still get 403 on mutations until OA-02 grants `json-sources:create/update/delete/test/preview`.
- **Lockout risk:** None — ADMIN retains all existing non-json-sources permissions; no existing permission removed.

### Operator role (OPERATOR)
- Not currently defined in `ROLE_PERMISSIONS` (roles defined: ADMIN, EDITOR, ANALYST, VIEWER). `get_effective_roles()` returns DB-assigned roles upper-cased, defaulting to `{"ANALYST"}` if no DB roles. If OPERATOR is used as a DB role name, it would map to `ROLE_PERMISSIONS.get("OPERATOR", set())` → empty set → no permissions including `json-sources:read`.
- **Lockout risk:** If the operator's own account uses role OPERATOR and OPERATOR is not added to `ROLE_PERMISSIONS` with `json-sources:read`, the operator could be locked out of reading JSON sources. **Role assignment must be explicitly confirmed by operator before implementation** — this plan does not assume any role set.

### General lockout prevention
- No existing permission is removed from any role.
- `VIEWER` remains `set()` (empty) → gets no `json-sources:read` unless explicitly added.
- Superusers (`user.is_superuser`) bypass role lookup → `{"ADMIN"}` roles → if ADMIN granted `json-sources:read`, superusers can read.

---

## 9. Frontend Compatibility Impact

| Frontend aspect | Current | After OA-01 | Impact |
|---|---|---|---|
| `getJsonSources()` (api.ts:743) | Calls GET /json-sources without auth flag → 200 (past AuthGate with token) | 200 if token + `json-sources:read`; 401/403 otherwise | Frontend must ensure token is sent (stored token exists for logged-in users). 403 handling needed. |
| `getJsonSource(id)` (api.ts:747) | Same pattern, no auth flag | Same impact | Same |
| `getJsonConnectorsMeta()` (api.ts:744) | Calls GET /json-sources/connectors | Unchanged (EP-3 left public) | No impact |
| `JSONSourceRead` type (api.ts:536) | `auth_configured: boolean`, no `auth_config` | Unchanged | Already consistent with PART43 redaction |
| JSON Sources page (frontend/src/app/json-sources/page.tsx) | Reads list + detail | May receive 401/403 for reads | UI must handle 401 (login redirect) and 403 (permission denied message). Not a backend blocking item. |
| `auth_config` exposure | Not present (PART43 redacted) | Not present | Confirmed: `JSONSourceRead` has no `auth_config` field; `_from_source` maps `auth_configured=bool(cfg.get("auth_config", {}))` only |

**No breaking contract change for successful calls.** Only denial behavior changes (401/403 instead of 200) for unauthenticated/unauthorized callers.

---

## 10. Dependencies on OA-02, OA-03, and OA-09

| Dependency | Direction | Status | Notes |
|---|---|---|---|
| OA-01 → OA-02 | OA-02 depends on OA-01 | OA-02 PENDING | Granular perms (`json-sources:create/update/delete/test/preview`) require `json-sources:read` to exist first (RBAC design coherence). OA-01 does NOT depend on OA-02. |
| OA-01 → OA-03 | OA-03 depends on OA-01 | OA-03 PENDING (DEFER) | Wildcard `json-sources:*` only meaningful if granular perms exist. OA-01 does NOT depend on OA-03. |
| OA-01 → OA-09 | OA-09 depends on OA-01 | OA-09 PENDING | `require_permission("json-sources:read")` on GET endpoints requires the permission to exist. OA-01's Recommended Action already includes this dependency. Per `ABBAD-INTEL-PART44.1-EXECUTION-SEQUENCE.md`, OA-09 is treated as separate approval gate but is technically part of OA-01 implementation. |
| OA-01 → OA-06/OA-07 | OA-06/OA-07 needed for runtime activation | OA-06/OA-07 PENDING | Source code change takes effect in production only after image rebuild (OA-06) + container restart (OA-07). |
| OA-01 → Image/container | Independent of all other OA | — | Source edit alone (working tree) is verifiable via unit tests without production. |

**Blocking dependencies for OA-01 execution:** None within OA-01 itself. OA-01 is a root node in the dependency DAG (`ABBAD-INTEL-PART44.1-APPROVAL-DEPENDENCY-GRAPH.md` Section 2: "— | OA-01 | No precondition | Root"). The only runtime activation dependency is OA-06/OA-07 (separate approvals).

---

## 11. Regression and Security Tests

### Existing tests that must continue to pass
| Test file | Tests | Expected result |
|---|---|---|
| `backend/tests/test_part43_security.py` | 13 tests (secret redaction, enum validation, SSRF, input validation) | 13/13 PASS — OA-01 source change does not touch redaction/enums/SSRF |
| `backend/tests/test_phase7.py` | SSRF, CSV, rate limit, WS, startup validation, DB source SSRF | Must not regress |
| `frontend` `tsc --noEmit` | TypeScript typecheck | 0 errors — frontend `JSONSourceRead` type unchanged |

### New tests to add (for OA-01)
1. **Unit test: `has_permission` returns True for role granted `json-sources:read`, False otherwise.** Location: `backend/tests/test_oa01_rbac.py` (new) or extend `test_phase7.py`.
2. **Unit test: `require_permission("json-sources:read")` dependency raises 403 when permission missing, returns user when present.** Location: new test file.
3. **Unit test: `ROLE_PERMISSIONS` contains `json-sources:read` key after edit.** Location: new test file.
4. **Regression: `JSONSourceRead.model_fields` does NOT contain `auth_config`; contains `auth_configured: bool`.** Already covered by `test_part43_security.py` tests 1-2.
5. **Integration (candidate-only, not production): Anonymous GET /json-sources → 401/403; authenticated without perm → 403; authenticated with perm → 200; response has no `auth_config`.** Blocked in PART45 (no candidate runtime isolation); deferred to post-OA-06/OA-07 candidate verification.

**No production DB writes, no truncation, no migration.** Tests use synthetic/ephemeral data only (same pattern as `test_part43_security.py`).

---

## 12. Rollback Procedure

| Step | Action |
|---|---|
| 1 | Revert `backend/app/api/deps.py` `ROLE_PERMISSIONS` edit (remove `json-sources:read` key and role grants). |
| 2 | Revert `backend/app/api/v1/json_sources.py` edit (remove `require_permission("json-sources:read")` from GET endpoints). |
| 3 | Re-run `python -m py_compile backend/app/api/deps.py backend/app/api/v1/json_sources.py` → 0 errors. |
| 4 | Re-run `pytest backend/tests/test_part43_security.py` → 13/13 PASS. |
| 5 | If already deployed to production: restore previous backend image tag (`newsintel-backend:previous`) and restart container (OA-06/OA-07 rollback path). |
| 6 | Verify GET /json-sources returns 200 for authenticated users again (rollback confirmed). |

**No data changes, no DB schema changes, no credential changes** → rollback is purely code-level (image tag restore if deployed).

---

## 13. Security Requirements Confirmation

| Requirement | Confirmation | Evidence |
|---|---|---|
| `auth_config` not returned by read endpoints | ✅ CONFIRMED | `JSONSourceRead` model (json_sources.py:82-103) has no `auth_config` field; `_from_source()` maps only `auth_configured=bool(cfg.get("auth_config", {}))` (line 117) |
| `auth_configured` is the only public config indicator | ✅ CONFIRMED | `JSONSourceRead.auth_configured: bool = False` (line 91) |
| Authentication cannot be bypassed | ✅ CONFIRMED | AuthGateMiddleware (main.py) blocks all `/api/v1/*` without valid Bearer token; `require_permission` chains to `get_current_user` via `oauth2_scheme` |
| Permission checks use exact-match RBAC | ✅ CONFIRMED | `has_permission()` (deps.py:120-122) uses `permission in ROLE_PERMISSIONS.get(r, set())` exact string match |
| No wildcard permission introduced | ✅ CONFIRMED | OA-01 does not modify `has_permission()` wildcard logic (OA-03, DEFER) |
| No secret values appear in logs | ✅ CONFIRMED | `require_permission` audit logs `{"permission": permission}` only (deps.py:133-134); `log_action` for json_sources create/update/test logs `details={"name": ..., "endpoint": ...}` (no `auth_config` values); PART43 redaction ensures `auth_config` never in response |

---

## 14. Execution Boundary (READ-ONLY Confirmation)

The following are explicitly NOT modified by this task:

- ❌ `backend/app/api/deps.py` — not edited
- ❌ `backend/app/api/v1/json_sources.py` — not edited
- ❌ `frontend/src/lib/api.ts` — not edited
- ❌ `frontend/src/app/json-sources/page.tsx` — not edited
- ❌ Database — no access, no migration, no data change
- ❌ Alembic migrations — none created or run
- ❌ Docker images — no rebuild, no tag change
- ❌ Docker containers — no restart, no recreate
- ❌ Docker Compose — no changes
- ❌ Nginx — no config changes, no reload
- ❌ Environment variables — no changes
- ❌ User passwords / credentials — no changes
- ❌ Other OA items (OA-02 to OA-10) — all remain PENDING

**This document is a plan only. No implementation changes were made.**

---

## 15. Blockers

| Blocker | Category | Resolution required |
|---|---|---|
| Role assignment not confirmed | OA-01 scope | Operator must confirm which roles receive `json-sources:read` (ADMIN, OPERATOR, ANALYST per RBAC matrix — OPERATOR role not currently in `ROLE_PERMISSIONS`) |
| OA-09 gate separate | Approval gating | If operator treats OA-09 as separate from OA-01, explicit OA-09 APPROVAL needed to add `require_permission` to GET endpoints (per execution sequence note) |
| Runtime activation | Deployment | OA-06 (image rebuild) + OA-07 (container restart) required for production effect — both PENDING, separate approvals |
| Frontend 401/403 handling | Coordination | Frontend `getJsonSources`/`getJsonSource` lack `auth=true` flag; UI must handle 401/403 — not a blocker for backend, but affects UX |
| Test isolation | Verification | Runtime endpoint tests (401/403/200 matrix) require candidate backend; blocked in PART45 — deferred to post-OA-06/OA-07 candidate verification |

---

## 16. Readiness Statement

**OA-01 is ready for isolated implementation** subject to:

1. Operator confirms role assignments for `json-sources:read` (which roles: ADMIN/OPERATOR/ANALYST/VIEWER/EDITOR).
2. Operator confirms OA-09 coverage (whether the GET-endpoint `require_permission` dependency is subsumed under OA-01 or needs separate OA-09 approval).
3. Operator confirms OA-06/OA-07 will follow for runtime activation (source change alone does not affect production until image rebuilt + container restarted).

No implementation has been performed. Awaiting operator instruction to proceed with execution (which would require a separate, non-read-only task and explicit per-file edit approval).

---
*End of OA-01 Implementation Plan.*