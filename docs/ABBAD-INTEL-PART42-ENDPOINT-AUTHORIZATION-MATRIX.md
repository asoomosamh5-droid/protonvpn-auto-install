# ABBAD INTEL — PART42: Endpoint Authorization Matrix

## 1. Executive Summary
Complete inventory of all JSON Source endpoints with authorization requirements, response schemas, sensitive data exposure, and runtime verification status.

**Key Finding**: All mutation endpoints require permissions that are not granted to any role. Read endpoints are unauthenticated and leak secrets.

## 2. Endpoint Catalog (from code inspection)

### 2.1 Core Endpoints

| # | Method | Path | Handler | File:Line |
|---|---|---|---|---|
| 1 | GET | `/json-sources/` | `list_json_sources` | `json_sources.py:135` |
| 2 | GET | `/json-sources/connectors` | `list_json_connector_configs` | `json_sources.py:147` |
| 3 | POST | `/json-sources/` | `create_json_source` | `json_sources.py:171` |
| 4 | GET | `/json-sources/{source_id}` | `get_json_source` | `json_sources.py:231` |
| 5 | PATCH | `/json-sources/{source_id}` | `update_json_source` | `json_sources.py:243` |
| 6 | DELETE | `/json-sources/{source_id}` | `delete_json_source` | `json_sources.py:311` |
| 7 | POST | `/json-sources/{source_id}/test` | `test_json_source` | `json_sources.py:330` |
| 8 | POST | `/json-sources/{source_id}/preview` | `preview_json_source` | `json_sources.py:350` |

## 3. Authorization Matrix

| # | Endpoint | Auth Required | Permission Required | Auth Type | Current Enforcement |
|---|---|---|---|---|---|
| 1 | `GET /json-sources/` | ❌ No | — | None | Public — returns 200 without token |
| 2 | `GET /json-sources/connectors` | ❌ No | — | None | Public — returns 200 without token |
| 3 | `POST /json-sources/` | ✅ Yes | `json-sources:mutate` | Bearer JWT | `require_permission("json-sources:mutate")` |
| 4 | `GET /json-sources/{id}` | ❌ No | — | None | Public — returns 200 without token |
| 5 | `PATCH /json-sources/{id}` | ✅ Yes | `json-sources:mutate` | Bearer JWT | `require_permission("json-sources:mutate")` |
| 6 | `DELETE /json-sources/{id}` | ✅ Yes | `json-sources:mutate` | Bearer JWT | `require_permission("json-sources:mutate")` |
| 7 | `POST /json-sources/{id}/test` | ✅ Yes | `json-sources:test` | Bearer JWT | `require_permission("json-sources:test")` |
| 8 | `POST /json-sources/{id}/preview` | ✅ Yes | `json-sources:preview` | Bearer JWT | `require_permission("json-sources:preview")` |

## 4. Response Schema Analysis

| # | Endpoint | Response Model | Sensitive Fields |
|---|---|---|---|
| 1 | `GET /json-sources/` | `List[JSONSourceRead]` | ❌ `auth_config` exposed |
| 2 | `GET /json-sources/connectors` | `dict` | ✅ Safe — no secrets |
| 3 | `POST /json-sources/` | `JSONSourceRead` | ❌ `auth_config` exposed |
| 4 | `GET /json-sources/{id}` | `JSONSourceRead` | ❌ `auth_config` exposed |
| 5 | `PATCH /json-sources/{id}` | `JSONSourceRead` | ❌ `auth_config` exposed |
| 6 | `DELETE /json-sources/{id}` | `{"id", "is_active", "detail"}` | ✅ Safe |
| 7 | `POST /json-sources/{id}/test` | `dict` (test result) | ✅ Safe — test result only |
| 8 | `POST /json-sources/{id}/preview` | `dict` (preview result) | ✅ Safe — preview result only |

## 5. Permission Verification Matrix (Current State)

| Role | GET List | GET Detail | POST Create | PATCH Update | DELETE | POST Test | POST Preview |
|---|---|---|---|---|---|---|---|
| ADMIN | ✅ 200 (public) | ✅ 200 (public) | ❌ 403 | ❌ 403 | ❌ 403 | ❌ 403 | ❌ 403 |
| EDITOR | ✅ 200 (public) | ✅ 200 (public) | ❌ 403 | ❌ 403 | ❌ 403 | ❌ 403 | ❌ 403 |
| ANALYST | ✅ 200 (public) | ✅ 200 (public) | ❌ 403 | ❌ 403 | ❌ 403 | ❌ 403 | ❌ 403 |
| VIEWER | ✅ 200 (public) | ✅ 200 (public) | ❌ 403 | ❌ 403 | ❌ 403 | ❌ 403 | ❌ 403 |
| Anonymous | ✅ 200 (public) | ✅ 200 (public) | ❌ 401 | ❌ 401 | ❌ 401 | ❌ 401 | ❌ 401 |

**Legend**: ✅ = Success, ❌ = Failure (403/401), (public) = No auth required

## 6. Proposed State (After RBAC Fix)

| Role | GET List | GET Detail | POST Create | PATCH Update | DELETE | POST Test | POST Preview |
|---|---|---|---|---|---|---|---|
| ADMIN | ✅ 200 | ✅ 200 | ✅ 201 | ✅ 200 | ✅ 200 | ✅ 200 | ✅ 200 |
| EDITOR | ✅ 200 | ✅ 200 | ✅ 201 | ✅ 200 | ❌ 403 | ✅ 200 | ✅ 200 |
| ANALYST | ✅ 200 | ✅ 200 | ❌ 403 | ❌ 403 | ❌ 403 | ✅ 200 | ✅ 200 |
| VIEWER | ✅ 200 | ✅ 200 | ❌ 403 | ❌ 403 | ❌ 403 | ❌ 403 | ❌ 403 |
| Anonymous | ✅ 200* | ✅ 200* | ❌ 401 | ❌ 401 | ❌ 401 | ❌ 401 | ❌ 401 |

*If read endpoints remain public per design. If auth required, all become 401.

## 7. Test Scenarios

### 7.1 Anonymous Request
- **Expected**: 401 for mutations, 200 for reads (current) or 401 if auth required
- **Test**: `curl GET /json-sources/` → 200 (leaks auth_config)
- **Test**: `curl POST /json-sources/` → 401

### 7.2 Authenticated User Without Permission
- **Setup**: Create user with VIEWER role (no json-sources permissions)
- **Expected**: 403 for all mutations
- **Test**: `curl -H "Authorization: Bearer <viewer_token>" POST /json-sources/` → 403

### 7.3 Authenticated User With Read Permission Only
- **Not applicable**: No `json-sources:read` permission exists; reads are public

### 7.4 Authenticated User With Mutate Permission (After Fix)
- **Setup**: ADMIN user (after adding `json-sources:mutate` to ADMIN role)
- **Expected**: 201/200 for mutations
- **Test**: `curl -H "Authorization: Bearer <admin_token>" POST /json-sources/` → 201

### 7.5 User With Unrelated Permission
- **Setup**: User with `sources:mutate` (RSS sources) but NOT `json-sources:mutate`
- **Expected**: 403 for JSON source mutations
- **Test**: `curl -H "Authorization: Bearer <editor_token>" POST /json-sources/` → 403 (currently)

### 7.6 Wildcard Permission
- **Current**: `ROLE_PERMISSIONS` does not use wildcards; exact match only
- **Test**: `json-sources:*` not in any role → 403
- **Note**: If wildcards added later, `json-sources:*` would match all json-sources permissions

## 8. Runtime Verification Constraints

| Constraint | Impact on Testing |
|---|---|
| Running container `sha256:461e39680a5d` lacks PART38+39 fixes | Code inspection is source of truth; runtime may differ |
| No production DB schema changes allowed | Cannot create test users/roles in production |
| No container restart/recreation | Cannot deploy fixes for testing |
| No password/auth changes | Cannot create test credentials |

**Testing Approach**: 
- Unit tests with mocked dependencies (source-level verification)
- Code inspection as primary evidence
- Runtime testing blocked until operator approvals

## 9. Security Control Summary

| Control | Endpoint 1-2 (Reads) | Endpoint 3-6 (Mutations) | Endpoint 7-8 (Test/Preview) |
|---|---|---|---|
| Authentication | ❌ None | ✅ Bearer JWT | ✅ Bearer JWT |
| Authorization | ❌ None | ✅ `require_permission` | ✅ `require_permission` |
| Rate Limiting | ❌ None | ❌ None | ❌ None |
| CSRF Protection | N/A | ❌ None | ❌ None |
| Input Validation | N/A | ✅ Pydantic + SSRF | ✅ Source lookup |
| Output Sanitization | ❌ auth_config leaked | ❌ auth_config leaked | ✅ Safe |
| Audit Logging | ❌ None | ✅ Permission denied | ✅ Permission denied |

## 10. Compliance Gaps

| Gap | Severity | Fix Required |
|---|---|---|
| Read endpoints leak `auth_config` | CRITICAL | Remove/mask in `JSONSourceRead` |
| Mutations blocked for all roles | HIGH | Add permissions to ROLE_PERMISSIONS |
| No rate limiting | MEDIUM | Add FastAPI rate limiter |
| No CSRF protection | MEDIUM | Add CSRF middleware |
| Reads unauthenticated | LOW (design choice) | Operator decision |

## 11. Approval Items

| # | Action | File | Approval |
|---|---|---|---|
| 1 | Mask `auth_config` in `JSONSourceRead` | `json_sources.py:90,116` | REQUIRED |
| 2 | Add `json-sources:mutate` to ADMIN, EDITOR | `deps.py:80-96` | REQUIRED |
| 3 | Add `json-sources:test`, `json-sources:preview` to ADMIN, EDITOR, ANALYST | `deps.py:80-96` | REQUIRED |
| 4 | Add rate limiting to `/json-sources/*` | `json_sources.py` | RECOMMENDED |
| 5 | Add CSRF protection for browser mutations | `json_sources.py` | OPTIONAL |

## 12. Conclusion

All 8 JSON source endpoints are cataloged. 4 read endpoints leak secrets; 4 mutation endpoints are blocked for all roles due to missing permissions. The authorization framework is correctly implemented but incomplete. Fixes require schema changes and RBAC updates — both require operator approval.