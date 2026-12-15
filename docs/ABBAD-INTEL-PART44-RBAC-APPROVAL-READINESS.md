# ABBAD INTEL — PART44: RBAC Approval Readiness Report

## 1. Current RBAC State (Source Verified)

### 1.1 ROLE_PERMISSIONS Map
File: `backend/app/api/deps.py:80-96`

| Role | Permissions |
|---|---|
| **ADMIN** | `users:manage`, `audit:read`, `settings:manage`, `sources:mutate`, `collect:trigger`, `events:review`, `ai:use`, `media:create`, `cameras:mutate`, `cameras:read`, `satellites:mutate`, `satellites:read` |
| **EDITOR** | `sources:mutate`, `events:review`, `ai:use`, `media:create`, `collect:trigger`, `cameras:read`, `satellites:read` |
| **ANALYST** | `events:review`, `ai:use`, `collect:trigger` |
| **VIEWER** | *(empty set)* |

**Observation**: No `json-sources:*` permissions defined in `ROLE_PERMISSIONS`. Current JSON Source endpoints use:
- `json-sources:mutate` (create, update, delete)
- `json-sources:test`
- `json-sources:preview`

These permissions **do not exist** in `ROLE_PERMISSIONS` → all endpoints requiring them return 403 for all roles including ADMIN.

### 1.2 Endpoint Permission Dependencies

| Endpoint | HTTP | Permission Required | Source Line |
|---|---|---|---|
| List sources | GET | **None** (public) | `json_sources.py:135` |
| Detail source | GET | **None** (public) | `json_sources.py:231` |
| Create source | POST | `json-sources:mutate` | `json_sources.py:174` |
| Update source | PATCH | `json-sources:mutate` | `json_sources.py:246` |
| Delete source | DELETE | `json-sources:mutate` | `json_sources.py:313` |
| Test source | POST | `json-sources:test` | `json_sources.py:331` |
| Preview source | POST | `json-sources:preview` | `json_sources.py:351` |
| Connector meta | GET | **None** | `json_sources.py:147` |

### 1.3 Wildcard Support
`has_permission()` (line 120-122): exact match only — **no wildcard (`*`)** support.

## 2. Proposed RBAC Matrix

### 2.1 Minimal Permission Definitions (if approved)

| Permission | Scope | Endpoints |
|---|---|---|
| `json-sources:read` | List + detail read | `GET /json-sources`, `GET /json-sources/{id}` |
| `json-sources:create` | Create new source | `POST /json-sources` |
| `json-sources:update` | Update existing source | `PATCH /json-sources/{id}` |
| `json-sources:delete` | Soft-delete source | `DELETE /json-sources/{id}` |
| `json-sources:test` | Test endpoint connectivity | `POST /json-sources/{id}/test` |
| `json-sources:preview` | Preview parsed records | `POST /json-sources/{id}/preview` |
| `json-sources:*` | Wildcard (optional) | All above |

### 2.2 Role Assignments (Least Privilege)

| Role | Read | Create | Update | Delete | Test | Preview | Current Behavior |
|---|---|---|---|---|---|---|---|
| **ADMIN** | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | All 403 (perms missing) |
| **EDITOR** | ✅ | ✅ | ✅ | ❌ | ✅ | ✅ | All 403 (perms missing) |
| **ANALYST** | ✅ | ❌ | ❌ | ❌ | ✅ | ✅ | All 403 (perms missing) |
| **VIEWER** | ✅ | ❌ | ❌ | ❌ | ❌ | ❌ | List/detail 200 (public), mutate 403 |

### 2.3 Rationale
- **ADMIN**: Full control — matches existing `sources:mutate` intent
- **EDITOR**: Create/update/read + test/preview — aligns with `sources:mutate` + `events:review`
- **ANALYST**: Read + test/preview — aligns with `events:review`, `ai:use` (analysis)
- **VIEWER**: Read only — matches empty perms + public GET

**No role gets `json-sources:delete` except ADMIN** — least privilege.

### 2.4 Frontend-Backend Alignment

| Frontend Check | Backend Perm | Status |
|---|---|---|
| Create button visible | `json-sources:create` | Requires OA-02 |
| Edit button visible | `json-sources:update` | Requires OA-02 |
| Delete button visible | `json-sources:delete` | Requires OA-02 |
| Test button visible | `json-sources:test` | Requires OA-02 |
| Preview button visible | `json-sources:preview` | Requires OA-02 |
| List/detail visible | `json-sources:read` (if OA-01) | Currently public |

**Conflict**: Frontend shows all buttons for authenticated users regardless of role; backend enforces perms → 403 for all roles currently.

## 3. Implementation Requirements (If Approved)

### 3.1 Code Changes Required
1. Add permissions to `ROLE_PERMISSIONS` in `deps.py`
2. Update endpoint dependencies:
   - `GET /json-sources` → `require_permission("json-sources:read")` (if OA-01)
   - `GET /json-sources/{id}` → `require_permission("json-sources:read")` (if OA-01)
   - `POST /json-sources` → `require_permission("json-sources:create")`
   - `PATCH /json-sources/{id}` → `require_permission("json-sources:update")`
   - `DELETE /json-sources/{id}` → `require_permission("json-sources:delete")`
   - `POST /json-sources/{id}/test` → keep `json-sources:test`
   - `POST /json-sources/{id}/preview` → keep `json-sources:preview`
3. Optionally add wildcard check in `has_permission()`: `f"{prefix}:*" in perms`

### 3.2 Migration Path
- No DB migration needed (permissions code-defined)
- Deploy with image rebuild (OA-06)
- No user/role changes required

## 4. Approval Readiness Checklist

| Item | Status | Notes |
|---|---|---|
| Permission definitions documented | ✅ | This report |
| Role assignments proposed (least privilege) | ✅ | Section 2.2 |
| Frontend conflict identified | ✅ | Section 2.4 |
| Implementation plan documented | ✅ | Section 3.1 |
| No automatic grants | ✅ | Proposal only |
| No user/credential changes | ✅ | Proposal only |

## 6. Status: PARTIAL (Documented, Not Implemented)

**No RBAC changes applied** — all require explicit operator approval via OA-01, OA-02, OA-03.

## 7. Open Questions for Operator
1. Should public GET remain public (no `json-sources:read`)?
2. Should EDITOR have delete permission?
3. Should wildcard `json-sources:*` be implemented?
4. Should `has_permission()` support wildcard matching?
