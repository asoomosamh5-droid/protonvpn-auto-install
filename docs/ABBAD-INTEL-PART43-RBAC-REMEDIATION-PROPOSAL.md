# ABBAD INTEL — PART43: RBAC Remediation Proposal

## 1. Current State Analysis
- `backend/app/api/deps.py:80-96` defines `ROLE_PERMISSIONS` — exact-match only, **no wildcard support**
- `has_permission(user, perm)` → checks `perm in ROLE_PERMISSIONS[role]`
- `require_permission(perm)` → FastAPI dependency raising 403 if missing
- JSON Source endpoints permissions:
  - `POST /json-sources` → `require_permission("json-sources:mutate")`
  - `PATCH /json-sources/{id}` → `require_permission("json-sources:mutate")`
  - `DELETE /json-sources/{id}` → `require_permission("json-sources:mutate")`
  - `POST /json-sources/test` → `require_permission("json-sources:test")`
  - `POST /json-sources/preview` → `require_permission("json-sources:preview")`
  - `GET /json-sources`, `GET /json-sources/{id}` → **no permission dependency (public)**
- Admin role has all three json-sources permissions; editor has only `json-sources:test`; viewer has none

## 2. Gaps Identified
| Gap | Current | Required |
|---|---|---|
| Read endpoint protection | None (public) | `json-sources:read` or authenticate all GET |
| Write endpoint protection | `json-sources:mutate` only | Split: `create`, `update`, `delete` granularity |
| Wildcard support | Not implemented | Optional: `json-sources:*` |
| Role permission audit | Only 3 roles defined | Extend to all project roles |

## 3. Proposed RBAC Changes (Proposal Only — No Implementation)

### 3.1 Permission Definitions (if approved)
```
json-sources:read       → GET /json-sources, GET /json-sources/{id}
json-sources:create     → POST /json-sources
json-sources:update     → PATCH /json-sources/{id}
json-sources:delete     → DELETE /json-sources/{id}
json-sources:test       → POST /json-sources/test (existing)
json-sources:preview    → POST /json-sources/preview (existing)
json-sources:*          → wildcard (if implemented)
```

### 3.2 Role Assignments (example — not applied)
```
admin      → json-sources:*
editor     → json-sources:read, json-sources:create, json-sources:update, json-sources:test, json-sources:preview
viewer     → json-sources:read, json-sources:test, json-sources:preview
```

## 4. Migration Path (if approved)
1. Add new permission constants to `deps.py`
2. Update endpoint dependencies to use granular permissions
3. Update `ROLE_PERMISSIONS` mapping
4. Add optional wildcard check in `has_permission()`: `f"{prefix}:*" in perms`
5. Run regression tests

## 5. Constraints
- No actual role permission changes without explicit operator approval
- No user/credential modifications
- No database changes
- Proposal only — implementation blocked until approval

## 6. Status: PARTIAL (documented, not implemented)