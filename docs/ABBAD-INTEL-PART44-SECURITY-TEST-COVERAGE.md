# ABBAD INTEL — PART44: Security Test Coverage Matrix

## 1. Matrix Purpose
Document every security test case required for PART44, with Test ID, expected result, actual result, environment, and pass/fail/blocked status. Tests designed ≠ tests executed.

## 2. Coverage Areas and Test Cases

### 2.1 Secret Redaction (All Response Paths)

| Test ID | Test Name | Expected Result | Actual Result | Environment | Status | Evidence |
|---|---|---|---|---|---|---|
| SEC-RED-01 | List endpoint omits auth_config | `auth_config` absent from response | Verified in source | Source review | PASS | `json_sources.py:135-144` |
| SEC-RED-02 | Detail endpoint omits auth_config | `auth_config` absent | Verified in source | Source review | PASS | `json_sources.py:231-240` |
| SEC-RED-03 | Create response omits auth_config | `auth_configured: bool` only | Verified in source | Source review | PASS | `json_sources.py:228` |
| SEC-RED-04 | Update response omits auth_config | `auth_configured: bool` only | Verified in source | Source review | PASS | `json_sources.py:308` |
| SEC-RED-05 | Test endpoint omits auth_config | No `auth_config` in result dict | Verified in source | Source review | PASS | `json_ingest.py:83-93` |
| SEC-RED-06 | Preview endpoint omits auth_config | No `auth_config` in result dict | Verified in source | Source review | PASS | `json_ingest.py:83-93` |
| SEC-RED-07 | Frontend JSONSourceRead has auth_configured | `auth_configured: boolean` | `tsc --noEmit` passes | Frontend source | PASS | `api.ts:536` |
| SEC-RED-08 | Frontend never reads auth_config | No `.auth_config` access in read paths | Grep confirms | Frontend source | PASS | `page.tsx` audit |
| SEC-RED-09 | _from_source maps auth_configured correctly | `auth_configured=True` when config has auth_config | Unit test passes | Backend unit test | PASS | `test_part43_security.py::test__from_source_sets_auth_configured` |
| SEC-RED-10 | auth_config absent from JSON schema | Not in `model_json_schema()` properties | Unit test passes | Backend unit test | PASS | `test_part43_security.py::test_json_source_read_excludes_auth_config_values` |

### 2.2 Authentication (Anonymous / Authenticated)

| Test ID | Test Name | Expected Result | Actual Result | Environment | Status | Evidence |
|---|---|---|---|---|---|---|
| SEC-AUTH-01 | Anonymous GET list allowed | 200 OK, returns sources | Not tested runtime | Candidate | NOT VERIFIED | Requires candidate runtime |
| SEC-AUTH-02 | Anonymous GET detail allowed | 200 OK, returns source | Not tested runtime | Candidate | NOT VERIFIED | Requires candidate runtime |
| SEC-AUTH-03 | Anonymous POST create → 401/403 | Requires auth | Not tested runtime | Candidate | NOT VERIFIED | Requires candidate runtime |
| SEC-AUTH-04 | Authenticated without perm → 403 | 403 Forbidden | Not tested runtime | Candidate | NOT VERIFIED | Requires candidate runtime |
| SEC-AUTH-05 | Authenticated with perm → 200 | 200 OK | Not tested runtime | Candidate | NOT VERIFIED | Requires candidate runtime |

### 2.3 Authorization (Read / Mutate / Denied)

| Test ID | Test Name | Expected Result | Actual Result | Environment | Status | Evidence |
|---|---|---|---|---|---|---|
| SEC-AUTHZ-01 | Read endpoints public (no perm check) | `require_permission` not applied | Verified in source | Source review | PASS | `json_sources.py:135,231` no `Depends(require_permission(...))` |
| SEC-AUTHZ-02 | Mutate requires json-sources:mutate | 403 without perm | Verified in source | Source review | PASS | `json_sources.py:174,246,313` |
| SEC-AUTHZ-03 | Test requires json-sources:test | 403 without perm | Verified in source | Source review | PASS | `json_sources.py:331` |
| SEC-AUTHZ-04 | Preview requires json-sources:preview | 403 without perm | Verified in source | Source review | PASS | `json_sources.py:351` |
| SEC-AUTHZ-05 | Admin role has mutate/test/preview | Verified in ROLE_PERMISSIONS | Verified in source | Source review | PASS | `deps.py:81-86` |
| SEC-AUTHZ-06 | Editor role has mutate/test/preview | Verified in ROLE_PERMISSIONS | Verified in source | Source review | PASS | `deps.py:87-90` (sources:mutate, collect:trigger) |
| SEC-AUTHZ-07 | Analyst role has no json-sources perms | No json-sources:* perms | Verified in source | Source review | PASS | `deps.py:92-94` |
| SEC-AUTHZ-08 | Viewer role has no json-sources perms | No perms | Verified in source | Source review | PASS | `deps.py:95` |

### 2.4 Input Validation (Valid / Invalid / Missing)

| Test ID | Test Name | Expected Result | Actual Result | Environment | Status | Evidence |
|---|---|---|---|---|---|---|
| SEC-INPUT-01 | method=GET accepted | 200/422 based on other fields | Unit test passes | Backend unit test | PASS | `test_json_source_create_method_literal` |
| SEC-INPUT-02 | method=POST accepted | 200/422 | Unit test passes | Backend unit test | PASS | `test_json_source_create_method_literal` |
| SEC-INPUT-03 | method=PUT rejected | ValidationError | Unit test passes | Backend unit test | PASS | `test_json_source_create_method_literal` |
| SEC-INPUT-04 | auth_type=bearer accepted | 200/422 | Unit test passes | Backend unit test | PASS | `test_json_source_create_auth_type_literal` |
| SEC-INPUT-05 | auth_type=basic accepted | 200/422 | Unit test passes | Backend unit test | PASS | `test_json_source_create_auth_type_literal` |
| SEC-INPUT-06 | auth_type=api_key accepted | 200/422 | Unit test passes | Backend unit test | PASS | `test_json_source_create_auth_type_literal` |
| SEC-INPUT-07 | auth_type=digest rejected | ValidationError | Unit test passes | Backend unit test | PASS | `test_json_source_create_auth_type_literal` |
| SEC-INPUT-08 | Empty name rejected | ValidationError | Unit test passes | Backend unit test | PASS | `test_json_source_create_empty_name` |
| SEC-INPUT-09 | Missing endpoint rejected | ValidationError (endpoint validator) | Not directly tested | Backend unit test | PARTIAL | Endpoint validator exists line 55-60 |
| SEC-INPUT-10 | Update method=None allowed | PATCH partial update works | Not tested runtime | Candidate | NOT VERIFIED | Requires candidate runtime |

### 2.5 SSRF (Localhost / Private IP / Metadata)

| Test ID | Test Name | Expected Result | Actual Result | Environment | Status | Evidence |
|---|---|---|---|---|---|---|
| SEC-SSRF-01 | localhost blocked | ValueError raised | Unit test passes | Backend unit test | PASS | `test_validate_public_fetch_url_localhost` |
| SEC-SSRF-02 | 192.168.x.x blocked | ValueError raised | Unit test passes | Backend unit test | PASS | `test_validate_public_fetch_url_private_ip` |
| SEC-SSRF-03 | 10.x.x.x blocked | ValueError raised | Not directly tested | Source review | PARTIAL | `_ip_is_blocked` covers |
| SEC-SSRF-04 | 172.16-31.x.x blocked | ValueError raised | Not directly tested | Source review | PARTIAL | `_ip_is_blocked` covers |
| SEC-SSRF-05 | 169.254.169.254 blocked | ValueError raised | Unit test passes | Backend unit test | PASS | `test_validate_public_fetch_url_cloud_metadata` |
| SEC-SSRF-06 | Public URL accepted | Returns URL | Unit test passes | Backend unit test | PASS | `test_validate_public_fetch_url_public_url` |
| SEC-SSRF-07 | Test endpoint SSRF protected | Uses `validate_public_fetch_url` | Verified in source | Source review | PASS | `json_ingest.py:41-44` |
| SEC-SSRF-08 | Preview endpoint SSRF protected | Uses `validate_public_fetch_url` | Verified in source | Source review | PASS | `json_ingest.py:41-44` |

### 2.6 Redirect (Redirect to Private Target)

| Test ID | Test Name | Expected Result | Actual Result | Environment | Status | Evidence |
|---|---|---|---|---|---|---|
| SEC-REDIR-01 | MAX_REDIRECTS=5 enforced | Redirect chain >5 blocked | Verified in source | Source review | PASS | `url_security.py` constant |
| SEC-REDIR-02 | Redirect to private IP blocked | Follows redirect then blocks | Not tested runtime | Candidate | NOT VERIFIED | Requires candidate runtime |
| SEC-REDIR-03 | DNS rebinding TOCTOU documented | Documented in PART42 | Documented | Source review | PASS | PART42 SSRF report |

### 2.7 Rate Limiting (Review and Isolated Tests)

| Test ID | Test Name | Expected Result | Actual Result | Environment | Status | Evidence |
|---|---|---|---|---|---|---|
| SEC-RL-01 | Rate limiting middleware exists | No — not implemented | NOT IMPLEMENTED | Source review | NOT IMPLEMENTED | OA-04 pending |
| SEC-RL-02 | Per-IP limits on /json-sources/* | No | NOT IMPLEMENTED | Source review | NOT IMPLEMENTED | OA-04 pending |
| SEC-RL-03 | Auth endpoints stricter limits | No | NOT IMPLEMENTED | Source review | NOT IMPLEMENTED | OA-04 pending |

### 2.8 CSRF (Review Against Actual Auth Model)

| Test ID | Test Name | Expected Result | Actual Result | Environment | Status | Evidence |
|---|---|---|---|---|---|---|
| SEC-CSRF-01 | CSRF tokens for browser mutations | No — not implemented | NOT IMPLEMENTED | Source review | NOT IMPLEMENTED | OA-05 pending |
| SEC-CSRF-02 | Same-site cookie attribute set | Not verified | NOT VERIFIED | Source review | NOT VERIFIED | Requires runtime |

### 2.9 Frontend (No Secret Rendering or Storage)

| Test ID | Test Name | Expected Result | Actual Result | Environment | Status | Evidence |
|---|---|---|---|---|---|---|
| SEC-FE-01 | No .auth_config read in page.tsx | No occurrences | Grep: 0 occurrences | Frontend source | PASS | `page.tsx` audit |
| SEC-FE-02 | startEdit clears secret fields | All secret fields = "" | Verified in source | Frontend source | PASS | `page.tsx:276-288` |
| SEC-FE-03 | No localStorage/sessionStorage of secrets | No secret writes | Verified in source | Frontend source | PASS | `page.tsx` audit |
| SEC-FE-04 | No console.log of secrets | No occurrences | Verified in source | Frontend source | PASS | `page.tsx` audit |
| SEC-FE-05 | Form submits auth_config locally | Built at submit time only | Verified in source | Frontend source | PASS | `page.tsx:217-226` |
| SEC-FE-06 | API types match backend contract | JSONSourceRead.auth_configured: boolean | tsc --noEmit passes | Frontend build | PASS | `api.ts:536` |

### 2.10 Error Handling (No Sensitive Data Leakage)

| Test ID | Test Name | Expected Result | Actual Result | Environment | Status | Evidence |
|---|---|---|---|---|---|---|
| SEC-ERR-01 | ValidationError no secrets | No auth_config in error detail | Verified in source | Source review | PASS | Pydantic validation errors only show field names |
| SEC-ERR-02 | SSRF error no endpoint details | Generic error message | Verified in source | Source review | PARTIAL | `json_sources.py:183` returns `f"SSRF validation failed: {e}"` — may leak internal IP |
| SEC-ERR-03 | Test endpoint error no secrets | Error dict no auth_config | Verified in source | Source review | PASS | `json_ingest.py:95-100` |

## 3. Summary Statistics

| Category | Total Tests | PASS | PARTIAL | NOT IMPLEMENTED | NOT VERIFIED | BLOCKED |
|---|---|---|---|---|---|---|
| Secret Redaction | 10 | 10 | 0 | 0 | 0 | 0 |
| Authentication | 5 | 0 | 0 | 0 | 5 | 0 |
| Authorization | 8 | 8 | 0 | 0 | 0 | 0 |
| Input Validation | 10 | 9 | 1 | 0 | 0 | 0 |
| SSRF | 8 | 6 | 2 | 0 | 0 | 0 |
| Redirect | 3 | 2 | 0 | 0 | 1 | 0 |
| Rate Limiting | 3 | 0 | 0 | 3 | 0 | 0 |
| CSRF | 2 | 0 | 0 | 1 | 1 | 0 |
| Frontend | 6 | 6 | 0 | 0 | 0 | 0 |
| Error Handling | 3 | 2 | 1 | 0 | 0 | 0 |
| **TOTAL** | **58** | **43** | **4** | **4** | **7** | **0** |

## 4. Execution Environment Notes
- **Source Review**: Code inspection only, no runtime
- **Backend Unit Test**: Isolated pytest run, no DB (`test_part43_security.py`)
- **Frontend Build**: `npx tsc --noEmit` — 0 errors
- **Candidate Runtime**: Not available — isolation not guaranteed (see Candidate Build Report)
- **Production Runtime**: Not tested — production image predates PART43

## 5. Status Definitions
- **PASS**: Implemented, verified by source review or unit test
- **PARTIAL**: Partially implemented or coverage gap (e.g., not all private IPs tested)
- **NOT IMPLEMENTED**: Feature absent by design (rate limiting, CSRF)
- **NOT VERIFIED**: Requires runtime (auth, RBAC behavior, redirect chain)
- **BLOCKED**: Cannot test due to constraints

## 6. Recommendations
1. Candidate runtime build needed to verify AUTH/SSRF-redirect/CSRF tests
2. Rate limiting and CSRF require OA-04/OA-05 approval before implementation
3. SSRF error message should be sanitized (OA-01 prerequisite)