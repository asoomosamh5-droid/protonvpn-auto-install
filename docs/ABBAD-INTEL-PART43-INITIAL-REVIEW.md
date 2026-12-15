# ABBAD INTEL — PART43: Initial Review

## 1. Project Context
- **Project**: `/home/null/التنزيلات/عباد/`
- **Phase**: PART43 (follows PART42 — Matrix v3.0)
- **Reports directory**: `/home/null/التنزيلات/عباد/docs/`
- **Primary concern**: Secret leakage via `auth_config` exposure, RBAC gaps, endpoint authorization

## 2. Objective
Execute PART43: Critical Security Remediation, API Secret Protection & Production Safety. Address vulnerabilities discovered in PART42 — especially `auth_config` exposure — while keeping production services and database unchanged.

This is NOT a deploy phase. No Operator Approval Register items are automatically approved.

## 3. PART42 Pre-Execution Review
All 13 PART42 reports reviewed:
- `ABBAD-INTEL-PART42-INITIAL-SECURITY-REVIEW.md`
- `ABBAD-INTEL-PART42-AUTH-CONFIG-EXPOSURE-AUDIT.md`
- `ABBAD-INTEL-PART42-SECRET-REDACTION-REPORT.md`
- `ABBAD-INTEL-PART42-RBAC-AUDIT.md`
- `ABBAD-INTEL-PART42-ENDPOINT-AUTHORIZATION-MATRIX.md`
- `ABBAD-INTEL-PART42-JSON-INPUT-SECURITY.md`
- `ABBAD-INTEL-PART42-SSRF-SECURITY-REPORT.md`
- `ABBAD-INTEL-PART42-FRONTEND-SECURITY-REPORT.md`
- `ABBAD-INTEL-PART42-SECURITY-TEST-REPORT.md`
- `ABBAD-INTEL-PART42-RUNTIME-ALIGNMENT-REPORT.md`
- `ABBAD-INTEL-PART42-OPERATOR-APPROVAL-REGISTER.md`
- `ABBAD-INTEL-PART42-FINAL-REPORT.md`
- `ABBAD-INTEL-PART42-MASTER-COMPLIANCE-MATRIX.md` (v3.0)

## 4. Security Problem Summary Table

| Issue | Severity | Location | Suggested Fix | Operator Approval Required? |
|---|---|---|---|---|
| `auth_config` exposure in read responses | CRITICAL | `backend/app/api/v1/json_sources.py:90,116` | Response redaction (remove field, add `auth_configured`) | Verify |
| Public read endpoints | MEDIUM | API authorization | Authentication policy | Yes, if behavior changes |
| Missing JSON RBAC | HIGH | `backend/app/api/deps.py:80-96` | Permission definitions | Yes |
| Missing enum validation (`method`, `auth_type`) | MEDIUM | JSON schemas | Input validation | Verify |
| Rate limiting | TBD | API layer | Request throttling | Yes, if runtime settings change |
| CSRF | TBD | Auth/API layer | CSRF protection | Yes, if settings change |
| Runtime image drift | HIGH | Docker runtime | Candidate rebuild | Do NOT replace production |
| Frontend type exposure | HIGH | `frontend/src/lib/api.ts:536` | Safe DTO types | Source fix allowed |

No change begins until affected files and paths are identified (done — see section 5).

## 5. Affected Files and Paths

| File | Role | Affected Lines/Items |
|---|---|---|
| `backend/app/api/v1/json_sources.py` | API endpoint definitions | Lines 38-53 (`JSONSourceCreate`), 63-78 (`JSONSourceUpdate`), 81-103 (`JSONSourceRead`), 105-130 (`_from_source`), endpoints 135, 171, 231, 243 |
| `backend/app/api/deps.py` | RBAC permission map | Lines 80-96 (`ROLE_PERMISSIONS`) |
| `backend/app/services/json_ingest.py` | Test/preview service | Lines 25-100 (`test_json_endpoint`) |
| `backend/app/core/url_security.py` | SSRF validation | `validate_public_fetch_url`, `_ip_is_blocked`, `MAX_REDIRECTS` |
| `frontend/src/lib/api.ts` | Frontend API types | Lines 493-550 (JSON source interfaces) |
| `frontend/src/app/json-sources/page.tsx` | JSON Source UI | Lines 217-244 (auth config form building), 266-290 (startEdit) |

## 6. PART43 Constraints (Strict)
No explicit operator approval means NO:
- Grant `json-sources:*` to any role
- Change actual role permissions
- Modify users or passwords
- Change authentication configuration
- Modify `.env`
- Rotate API keys/passwords
- Run Alembic migrations
- Merge Alembic heads
- Change production database
- Delete/modify production records
- Restart services
- Replace production Docker images
- Modify Docker Compose or Nginx
- Change Redis/PostgreSQL settings
- Change CSRF/CORS production settings
- Deploy externally
- Switch Ollama model
- Delete data or JSON sources

Writing a proposal is NOT approval to implement it.

## 7. Phase Sequence
1. Source-level secret redaction (`auth_config` removal from read responses)
2. RBAC remediation proposal (documentation only — no application)
3. Public GET endpoint security review (documentation only)
4. JSON input validation (`method`, `auth_type` enums)
5. SSRF and redirect review
6. Rate limiting and CSRF review
7. Frontend security alignment (types + page)
8. Security regression tests (13 passing)
9. Runtime and candidate verification
10. Operator Approval Register update
11. Master Compliance Matrix v3.1
12. Final Report

## 8. Acceptance Criteria
Use: PASS / PARTIAL / BLOCKED / NOT IMPLEMENTED / NOT VERIFIED
- `auth_config` removed from all JSON Source API responses
- No secrets in logs or frontend state
- Redaction tests pass
- RBAC documented without automatic permission grants
- Public GET endpoints documented
- `method`/`auth_type` validation reviewed
- SSRF/redirect handling reviewed
- Rate limiting/CSRF reviewed
- Source-level isolated tests pass (13/13)
- Runtime image drift documented
- Clear operator approval plan prepared
- No prohibited changes applied