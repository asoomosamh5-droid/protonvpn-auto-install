# ABBAD INTEL — OA-01 Role Assignment Decision

## Document Metadata

| Field | Value |
|---|---|
| OA ID | OA-01 |
| Status | APPROVED (operator decision received; implementation NOT STARTED) |
| Document type | Role assignment decision (read-only; no changes made) |
| Project root | `/home/null/التنزيلات/عباد/` |
| Output file | `docs/ABBAD-INTEL-OA-01-ROLE-ASSIGNMENT-DECISION.md` (this file) |
| Authoritative sources | `backend/app/api/deps.py`, `backend/app/db/models/__init__.py` (`UserRole` enum), `backend/seed_data.py`, `backend/app/api/v1/json_sources.py`, `frontend/src/lib/api.ts`, plus PART44/PART44.1 decision docs |

**No source files, configuration files, databases, images, containers, or records were modified by this task.**

---

## 1. Actual Roles Present in the Application

The following roles are defined in source. **There is no `OPERATOR` role anywhere in the codebase** (verified by search across `backend/` and `docs/`). The authoritative role set is four roles:

| Role name (as in code) | Source of definition |
|---|---|
| `ADMIN` | `backend/app/api/deps.py` `ROLE_PERMISSIONS` key; `backend/seed_data.py` `ROLE_PERMISSIONS` key; `UserRole` enum (`ADMIN = "admin"`) |
| `EDITOR` | `backend/app/api/deps.py` `ROLE_PERMISSIONS` key; `backend/seed_data.py` key; `UserRole` enum (`EDITOR = "editor"`) |
| `ANALYST` | `backend/app/api/deps.py` `ROLE_PERMISSIONS` key; `backend/seed_data.py` key; `UserRole` enum (`ANALYST = "analyst"`) |
| `VIEWER` | `backend/app/api/deps.py` `ROLE_PERMISSIONS` key; `backend/seed_data.py` key; `UserRole` enum (`VIEWER = "viewer"`) |

Additional role-resolution behavior (from `get_effective_roles()` in `backend/app/api/deps.py:105-117`):
- If `user.is_superuser` is True → effective roles = `{"ADMIN"}`.
- Else, roles from DB `Role` associations (upper-cased).
- Else (no role associations) → default `{"ANALYST"}`.

The mention of "OPERATOR" in the original OA-01 wording ("ADMIN, OPERATOR, ANALYST per RBAC matrix") is inconsistent with the actual code; no OPERATOR role exists.

---

## 2. Current Permissions (Existing State)

### 2.1 `ROLE_PERMISSIONS` (code-defined, `backend/app/api/deps.py:80-96`)

| Role | Permissions |
|---|---|
| `ADMIN` | `users:manage`, `audit:read`, `settings:manage`, `sources:mutate`, `collect:trigger`, `events:review`, `ai:use`, `media:create`, `cameras:mutate`, `cameras:read`, `satellites:mutate`, `satellites:read` |
| `EDITOR` | `sources:mutate`, `events:review`, `ai:use`, `media:create`, `collect:trigger`, `cameras:read`, `satellites:read` |
| `ANALYST` | `events:review`, `ai:use`, `collect:trigger` |
| `VIEWER` | *(empty set)* |

**No `json-sources:*` permission exists in any role's set.** All `json-sources:*` permissions referenced by endpoint dependencies (`json-sources:mutate`, `json-sources:test`, `json-sources:preview`) are undefined.

### 2.2 Existing JSON Sources endpoint permission requirements

| Endpoint | Method | Permission dependency | Defined in ROLE_PERMISSIONS? | Current effective behavior for any role |
|---|---|---|---|---|
| `GET /json-sources` | GET | none | n/a | 200 for any authenticated user (no permission check) |
| `GET /json-sources/{id}` | GET | none | n/a | 200 for any authenticated user (no permission check) |
| `GET /json-sources/connectors` | GET | none | n/a | 200 for any authenticated user (left public by design, per `ABBAD-INTEL-PART44-PUBLIC-ENDPOINT-DECISIONS.md`) |
| `POST /json-sources` | POST | `require_permission("json-sources:mutate")` | **No** | 403 for all roles (including ADMIN) |
| `PATCH /json-sources/{id}` | PATCH | `require_permission("json-sources:mutate")` | **No** | 403 for all roles (including ADMIN) |
| `DELETE /json-sources/{id}` | DELETE | `require_permission("json-sources:mutate")` | **No** | 403 for all roles (including ADMIN) |
| `POST /json-sources/{id}/test` | POST | `require_permission("json-sources:test")` | **No** | 403 for all roles (including ADMIN) |
| `POST /json-sources/{id}/preview` | POST | `require_permission("json-sources:preview")` | **No** | 403 for all roles (including ADMIN) |

`GET /json-sources` and `GET /json-sources/{id}` have **no** `Depends()` on the functions (verified at `backend/app/api/v1/json_sources.py`: `list_json_sources` line ~136, `get_json_source` line ~231).

---

## 3. Proposed Least-Privilege Mapping for `json-sources:read`

Proposed (not applied) — per the RBAC Approval Readiness report's proposed role assignments (section 2.2) and least-privilege principles. **No assignment has been made; the operator must confirm.**

| Role | Current json-sources permissions | Proposed `json-sources:read` | Reason |
|---|---|---|---|
| `ADMIN` | none | **Yes** | ADMIN is the full-privilege role (has all other domain permissions); granting read is consistent with least-privilege (no new permissions beyond read). Superusers also map to ADMIN via `get_effective_roles()`. |
| `EDITOR` | none | **Yes** | EDITOR manages news sources (`sources:mutate`, etc.) and per the proposed matrix is read-capable; read access for viewing JSON source metadata is consistent. |
| `ANALYST` | none | **Yes** | ANALYST is the default role for users without role associations; read access for source list/detail is non-sensitive metadata (no secret values). |
| `VIEWER` | none | **Yes** (proposed) | VIEWER is read-only by design; the proposed matrix gives VIEWER read-only on JSON sources as well. |

**Rationale for granting read to all four roles (proposal):** The exposed data (names, endpoints, method, `auth_configured`, record_path, field_mappings, limits) contains no secret values (`auth_config` is redacted per PART43). Restricting reads to a subset of roles is possible, but the existing RBAC Approval Readiness proposal assigns read to all four roles; the operator must confirm this choice.

**No other permission (create/update/delete/test/preview) is proposed here** — those belong to OA-02 (PENDING).

---

## 4. Effects on Administrators and Operators

- There is no `OPERATOR` role; the relevant administrator class is `ADMIN` (and superusers, which resolve to ADMIN).
- `ADMIN` currently has no `json-sources:*` permissions. Under the proposal, `ADMIN` would gain only `json-sources:read`.
- Superusers (`user.is_superuser == True`) get effective roles `{"ADMIN"}`, so superusers would also gain `json-sources:read`.
- **No lockout risk**: no existing permission is removed; ADMIN keeps all its current permissions.

## 4b. Effects on Analysts and Viewers

- `ANALYST` (also the default for role-less accounts) would gain `json-sources:read` per proposal → they can now call `GET /json-sources` and `GET /json-sources/{id}` (with valid auth).
- `VIEWER` would gain `json-sources:read` per proposal → can also call the GET endpoints.
- Users with no role assignment default to `ANALYST`, so they would also gain read.

---

## 5. OA-09 Dependency Findings

### 5.1 Exact OA-09 description (verbatim from PART44.1 Approval Review, Section 10)

> **Original Description**: If OA-01 approved, add `require_permission("json-sources:read")` dependency to `GET /json-sources` and `GET /json-sources/{id}` endpoints

Also from `ABBAD-INTEL-PART44-OA-01-TO-OA-10-RECONCILIATION.md`: "OA-09 | If OA-01 approved, add `require_permission("json-sources:read")` to GET endpoints | Depends on OA-01 | OA-01"

### 5.2 Is OA-09 a prerequisite for OA-01?

**No.** The dependency graph (`ABBAD-INTEL-PART44.1-APPROVAL-DEPENDENCY-GRAPH.md`) lists `OA-01 → OA-09` (OA-01 is a prerequisite for OA-09). OA-09 depends on OA-01; OA-01 does not depend on OA-09.

### 5.3 Can OA-01 be implemented safely without OA-09?

OA-01 can be implemented without OA-09 as a separate approval, because OA-01's own Recommended Action (PART44.1 Approval Review, OA-01 row) already includes step 2: "Add `require_permission("json-sources:read")` dependency to `GET /json-sources` and `GET /json-sources/{id}` endpoints in `backend/app/api/v1/json_sources.py`."

Therefore, implementing OA-01 per its Recommended Action would already add the permission check to the two GET endpoints. OA-09 is then functionally subsumed; it remains a separately approved item that, if approved later, would require no additional code change (or would be a confirmation that the OA-01 step-2 change is in place).

If OA-01 were implemented *without* step 2 (i.e., only the permission definition), then OA-09 would still be required to enforce the permission on the GET endpoints; in that case OA-01 alone would leave the GET endpoints protected only by AuthGate (authentication) but not by the `json-sources:read` permission check.

### 5.4 Which security controls does OA-09 cover?

OA-09 covers: the application-level authorization of the two GET endpoints — requiring the authenticated caller to hold the `json-sources:read` permission, in addition to the AuthGate authentication. It does not add redaction or enum validation (already in place from PART43) and does not change response schemas.

### 5.5 Overlap between OA-01 and OA-09

Yes, an overlap exists: the code change "add `require_permission("json-sources:read")` to `GET /json-sources` and `GET /json-sources/{id}`" is listed in OA-01's Recommended Action step 2 and is the entire scope of OA-09. Implementing OA-01 (with step 2) supersedes OA-09.

### 5.6 Does implementing OA-01 introduce a security or availability risk?

No additional risk beyond OA-01's own: adding a permission requirement to GET endpoints can lock out callers who are authenticated but lack the `json-sources:read` permission (they will receive 403 instead of 200). This is the intended least-privilege effect; the operator must confirm the role assignments (section 3) to avoid unintentional lockout.

---

## 6. Recommended Role Assignment

Recommended (pending operator confirmation): grant `json-sources:read` to all four actual roles: `ADMIN`, `EDITOR`, `ANALYST`, `VIEWER`.

Rationale: consistent with the RBAC Approval Readiness proposed matrix; avoids lockout for the default (ANALYST) and explicit roles; read data is non-sensitive.

Alternative (less inclusive) that the operator may prefer: grant to `ADMIN` only, or to `ADMIN` and `EDITOR` only. This would lock out ANALYST/VIEWER from reading JSON source metadata; no such restriction is currently documented as intended.

**No role assignment has been applied.**

---

## 7. Exact Unresolved Operator Decisions

The operator must explicitly confirm, before implementation:

1. **Which actual roles receive `json-sources:read`?** Options: (a) all four (ADMIN, EDITOR, ANALYST, VIEWER) — recommended; (b) ADMIN only; (c) ADMIN + EDITOR; (d) none (defer OA-01 entirely). Note: the original OA-01 wording mentions "ADMIN, OPERATOR, ANALYST" but OPERATOR is not an actual role; the actual roles are ADMIN, EDITOR, ANALYST, VIEWER.
2. **OA-09 gate:** does the operator treat OA-01's Recommended Action step 2 (adding the `require_permission` dependency to the two GET endpoints) as sufficient (subsuming OA-09), or does it require a separate OA-09 approval even though the code change would be identical?
3. **VIEWER read access:** should VIEWER be granted read on JSON sources (proposed yes) or remain without read?
4. **Default role (ANALYST) read access:** should accounts with no role assignment (defaulting to ANALYST) be able to read JSON sources?

---

## 8. Boundary Confirmation

This document is a decision record only. It does not modify:
- Any source file.
- Any role, permission, or user record.
- Any database, migration, image, container, or configuration.
- Any OA item (OA-01 remains the only approved item; OA-02 to OA-10 remain PENDING).

---

*End of OA-01 Role Assignment Decision.*