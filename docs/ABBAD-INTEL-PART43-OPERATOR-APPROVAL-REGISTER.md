# ABBAD INTEL — PART43: Operator Approval Register

## 1. Purpose
Document all items requiring explicit operator approval before implementation. No item here has been implemented or applied. This register tracks what needs approval and by whom.

## 2. Register Items

| # | Item | Requires Approval? | Proposed Change | Current Status | Approval Decision |
|---|---|---|---|---|---|
| OA-01 | Add `json-sources:read` permission | **YES** | Restrict public GET endpoints | Not applied | Pending |
| OA-02 | Add `json-sources:create/update/delete` granular permissions | **YES** | Split `mutate` into granular | Not applied | Pending |
| OA-03 | Add wildcard `json-sources:*` support | **YES** | Add wildcard check to `has_permission()` | Not applied | Pending |
| OA-04 | Add rate limiting | **YES** | Rate limiting per endpoint | Not implemented | Pending |
| OA-05 | Add CSRF protection | **YES** | CSRF tokens for state-changing ops | Not implemented | Pending |
| OA-06 | Rebuild production backend image | **YES** | Deploy PART43 source changes | Not deployed | Pending |
| OA-07 | Restart production backend container | **YES** | Activate image changes | Not applied | Pending |
| OA-08 | Modify database config | **YES** | Purge `auth_config` from existing source configs | Not applied | Pending |
| OA-09 | Add authentication to public GET | **YES** | Behavioral change | Not applied | Pending |
| OA-10 | Change Nginx/CORS settings | **YES** | Security headers/rate limit config | Not applied | Pending |

## 3. Items NOT Requiring Approval (Already Applied — Source Only)
| # | Item | Status | Basis |
|---|---|---|---|
| SA-01 | `auth_config` removed from `JSONSourceRead` | DONE | Source-level secret redaction |
| SA-02 | `auth_configured` added to `JSONSourceRead` | DONE | Source-level secret redaction |
| SA-03 | Frontend `auth_configured` type | DONE | Source-level type alignment |
| SA-04 | Enum validation (`method`, `auth_type`) | DONE | Source-level input validation |
| SA-05 | Security regression tests (13 passing) | DONE | Isolated test file |

## 4. Approval Conditions
None of OA-01 through OA-10 may be implemented until:
- Operator signs off individually
- No production database changes without explicit approval
- No container/service restart without explicit approval
- No Docker Compose/Nginx/Redis/PostgreSQL config changes without approval

## 5. Status: PARTIAL (documented, awaiting operator action)