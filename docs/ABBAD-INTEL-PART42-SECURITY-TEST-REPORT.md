# ABBAD INTEL — PART42: Security Test Report

## 1. Executive Summary
This report documents the security test plan and test cases for JSON Source endpoints, covering authorization, secret redaction, input validation, and SSRF protection.

**Overall Assessment**: Existing tests cover connector-level SSRF and connector behavior but NOT API endpoint authorization, secret redaction, or endpoint-level SSRF validation. New isolated security tests are required.

**Test Philosophy**: Isolated, synthetic-data tests only. No production DB mutation. No real credentials. No network calls for SSRF tests (use `httpx_mock` or monkeypatch).

## 2. Existing Test Coverage

| Test File | Coverage | Gaps |
|---|---|---|
| `tests/test_json_e2e.py` | Connector collect → pipeline → DB persistence; SSRF blocked at fetch layer; dedup | No API endpoint authorization tests; no secret redaction tests; no endpoint SSRF tests |
| `tests/test_phase*.py` | Phase-specific integration | No JSON source API security tests |

No existing tests cover:
- `GET /json-sources/` unauthenticated access
- Secret exposure in create/update/read responses
- Permission-based 403 for mutations
- Endpoint-level SSRF validation before fetch

## 3. Required Security Test Cases

### 3.1 Authorization Tests

| Test ID | Endpoint | Role/Auth | Expected | Priority |
|---|---|---|---|---|
| SEC-01 | `GET /json-sources/` | No token | 200 (public read) | CRITICAL |
| SEC-02 | `GET /json-sources/` | Valid token (any role) | 200 | CRITICAL |
| SEC-03 | `POST /json-sources/` | No token | 401/403 | CRITICAL |
| SEC-04 | `POST /json-sources/` | VIEWER role | 403 | CRITICAL |
| SEC-05 | `POST /json-sources/` | ANALYST role | 403 (no mutate perm) | CRITICAL |
| SEC-06 | `POST /json-sources/` | EDITOR role | 201 (if permission added) | CRITICAL |
| SEC-07 | `PATCH /json-sources/{id}` | EDITOR role | 200 (if permission added) | CRITICAL |
| SEC-08 | `DELETE /json-sources/{id}` | EDITOR role | 200 (soft delete) | CRITICAL |
| SEC-09 | `POST /json-sources/{id}/test` | ANALYST role | 200 (if perm added) | HIGH |
| SEC-10 | `POST /json-sources/{id}/preview` | VIEWER role | 403 | HIGH |
| SEC-11 | `GET /json-sources/{id}` | No token | 200 (public read) | CRITICAL |

### 3.2 Secret Redaction Tests

| Test ID | Endpoint | Scenario | Expected | Priority |
|---|---|---|---|---|
| SEC-12 | `POST /json-sources/` | Submit auth_config with bearer token | Response must NOT echo token | CRITICAL |
| SEC-13 | `PATCH /json-sources/{id}` | Submit auth_config with password | Response must NOT echo password | CRITICAL |
| SEC-14 | `GET /json-sources/{id}` | Source with stored secrets | Response must NOT contain auth_config values | CRITICAL |
| SEC-15 | `GET /json-sources/` | List sources with secrets | List must NOT contain auth_config | CRITICAL |
| SEC-16 | `POST /json-sources/{id}/test` | Source with bearer token | Test result must NOT contain token | HIGH |
| SEC-17 | `POST /json-sources/{id}/preview` | Source with auth_config | Preview result must NOT contain secrets | HIGH |

**Verification approach**: Check response body does not contain values matching submitted secrets. Use unique marker secrets (e.g., `SEC-TEST-TOKEN-12345`).

### 3.3 Input Validation Tests

| Test ID | Endpoint | Input | Expected | Priority |
|---|---|---|---|---|
| SEC-18 | `POST /json-sources/` | Missing name | 422 | HIGH |
| SEC-19 | `POST /json-sources/` | Invalid category | 422 | HIGH |
| SEC-20 | `POST /json-sources/` | FTP scheme URL | 422 | HIGH |
| SEC-21 | `POST /json-sources/` | URL with credentials (`user:pass@`) | 422 | HIGH |
| SEC-22 | `POST /json-sources/` | Name length > 255 | 422 | MEDIUM |
| SEC-23 | `POST /json-sources/` | refresh_interval_seconds < 60 | 422 | MEDIUM |
| SEC-24 | `POST /json-sources/` | refresh_interval_seconds > 86400 | 422 | MEDIUM |
| SEC-25 | `POST /json-sources/` | max_records_per_fetch > 10000 | 422 | MEDIUM |
| SEC-26 | `PATCH /json-sources/{id}` | Empty body | 200 (partial update) | MEDIUM |

### 3.4 SSRF Protection Tests (API Level)

| Test ID | Endpoint | URL | Expected | Priority |
|---|---|---|---|---|
| SEC-27 | `POST /json-sources/` | `http://169.254.169.254/latest/meta-data` | 422 blocked | CRITICAL |
| SEC-28 | `POST /json-sources/` | `http://localhost:8000/admin` | 422 blocked | CRITICAL |
| SEC-29 | `POST /json-sources/` | `http://127.0.0.1:5432` | 422 blocked | CRITICAL |
| SEC-30 | `POST /json-sources/` | `http://10.0.0.1/internal` | 422 blocked | CRITICAL |
| SEC-31 | `POST /json-sources/` | `http://192.168.1.1/api` | 422 blocked | CRITICAL |
| SEC-32 | `POST /json-sources/` | `https://example.com/feed` | 201 accepted | HIGH |
| SEC-33 | `PATCH /json-sources/{id}` | Change endpoint to `http://localhost/` | 422 blocked | CRITICAL |
| SEC-34 | `POST /json-sources/` | `ftp://evil.com/` | 422 blocked | HIGH |
| SEC-35 | `POST /json-sources/` | `file:///etc/passwd` | 422 blocked | HIGH |

### 3.5 Mass Assignment Tests

| Test ID | Endpoint | Payload Field | Expected | Priority |
|---|---|---|---|---|
| SEC-36 | `PATCH /json-sources/{id}` | Unknown field `injected_field` | Ignored / 422 | HIGH |
| SEC-37 | `PATCH /json-sources/{id}` | Full auth_config replacement | Accepted (replaces) | MEDIUM |
| SEC-38 | `POST /json-sources/` | auth_type not in (bearer|basic|api_key|none) | Accepted (no enum) | MEDIUM |

## 4. Test File Structure (Planned)

File: `backend/tests/test_part42_security.py`

```python
"""PART42 Security Tests — isolated, synthetic data, no production DB changes.
Run inside backend container:
    docker exec -w /tmp -e PYTHONPATH=/tmp:/app newsintel_backend \
        python -m pytest /tmp/test_part42_security.py -q
"""
```

Test groups:
- `TestAuthorization` — roles, 403/401 behavior
- `TestSecretRedaction` — secrets not in responses
- `TestInputValidation` — Pydantic validation edge cases
- `TestSSRF` — blocked/allowed URL schemes
- `TestMassAssignment` — unexpected field handling

## 5. Test Execution Constraints

| Constraint | Rationale |
|---|---|
| No production DB mutation | Use unique MARK per test run; cleanup-after-each-test |
| No real credentials | Use `SEC-TEST-TOKEN-*` marker secrets |
| No network calls for SSRF tests | Use `httpx_mock` or monkeypatch `_fetch_page` |
| No Alembic migration | Tests work against existing schema |
| No container restart | Tests run inside existing container |
| Tests cannot run in this environment | PART42 constraints prohibit runtime verification |

## 6. Test Status

| Category | Implemented | Passing | Notes |
|---|---|---|---|
| Authorization | No | N/A | Requires endpoint permission fixes first |
| Secret Redaction | No | N/A | Requires schema change first |
| Input Validation | Partial | Yes | test_json_e2e.py covers SSRF at connector layer |
| SSRF (endpoint level) | No | N/A | Endpoint validation not tested |
| Mass Assignment | No | N/A | Not tested |

## 7. Recommendations

1. Add `backend/tests/test_part42_security.py` with the test cases above
2. Run tests in CI against a dedicated test database
3. Assert response bodies do not contain submitted secret values
4. Assert SSRF-protected URLs return 422 at endpoint level
5. Assert mutation endpoints return 403 for unauthorized roles

## 8. Conclusion

Security test coverage is currently insufficient for API-level authorization and secret redaction. The existing test suite covers connector-level SSRF and data pipeline behavior. New tests in `test_part42_security.py` will close the gap once operator approval is granted for schema and RBAC changes.