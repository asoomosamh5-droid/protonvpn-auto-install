# ABBAD INTEL — PART44.1: Execution Sequence and Categories

## 1. Purpose

Defines which approvals can be executed without Production, which require Production, and the recommended execution order if operator approves all items.

Category mapping per section 5 of task: Source code changes, RBAC changes, Database changes, Production runtime changes, Security configuration changes, Credential rotation, Deployment actions.

---

## 2. Categories

| Category | OA IDs | Can be prepared/tested without Production? | Needs explicit operator approval before starting? |
|---|---|---|---|
| **Source code changes** | OA-01 (partial: code change to add permission + endpoint dependency), OA-02, OA-03 | YES — source-only changes can be made in working tree (like SA-01 to SA-05 pattern), but per task rules, NO implementation may occur in this phase. In general: YES (code edits allowed without Production) | YES — all OA require explicit approval before implementation |
| **RBAC changes** | OA-01, OA-02, OA-03 | YES (code in `deps.py`) | YES |
| **Database changes** | OA-08 | NO — requires DB access; production DB modification; no sandbox DB access | YES |
| **Production runtime changes** | OA-06 (build), OA-07 (restart), OA-05 (runtime CSRF), OA-04 (runtime rate limiting), OA-10 (Nginx) | NO — require container/image/Nginx operations | YES |
| **Security configuration changes** | OA-04 (app-layer middleware), OA-05 (CSRF), OA-10 (Nginx) | NO for OA-10 (Nginx reload); OA-04/OA-05 code changes are source-level but take effect only after rebuild | YES |
| **Credential rotation** | (rotation plan conditional; not an OA item itself; OA-08 related) | NO — requires external provider access | YES (if exposure confirmed) |
| **Deployment actions** | OA-06 (build image), OA-07 (restart container) | NO | YES |

---

## 3. Items Executable Without Production

| OA ID | What can be done | Notes |
|---|---|---|
| OA-01 | Edit `ROLE_PERMISSIONS` in `backend/app/api/deps.py`; add `require_permission` dependency to GET endpoints in `json_sources.py`. | Source-only; verified via unit tests (13/13 pattern). No production change. |
| OA-02 | Add granular permissions to `deps.py`; apply to endpoints. | Source-only. |
| OA-03 | Modify `has_permission()` wildcard logic in `deps.py`. | Source-only. |
| OA-04 | Add limiter middleware code to `json_sources.py`. | Source-only; runtime effect only after rebuild. |
| OA-05 | Add CSRF token generation/validation code; frontend token handling in `api.ts`. | Source-only; runtime effect only after rebuild; may require DB token store (see below). |

NOT executable without Production:
| OA ID | Why |
|---|---|
| OA-06 | Requires Docker build (image creation) — production image change. |
| OA-07 | Requires container restart. |
| OA-08 | Requires production DB migration access. |
| OA-10 | Requires Nginx config reload on production. |

---

## 4. Recommended Execution Sequence (if all approved)

```
Step 0: Prerequisites — source verification (already complete, SA-01 to SA-05)
Step 1: OA-01 (HIGH) — add json-sources:read permission + GET endpoint dependency
Step 2: OA-02 (HIGH) — granular create/update/delete permissions (depends on OA-01)
Step 3: OA-03 (MEDIUM) — wildcard support (depends on OA-01, OA-02 for full effect)
Step 4: OA-04 (MEDIUM) — rate limiting middleware in source
Step 5: OA-05 (MEDIUM) — CSRF protection (source + frontend code)
Step 6: OA-06 (HIGH) — rebuild backend image (includes all code changes from steps 1-5)
Step 7: OA-07 (HIGH) — restart production backend container (activates image)
Step 8: OA-09 (HIGH) — add require_permission to GET endpoints (source change; actually should be part of step 1 code, but as separate approval gate)
Step 9: OA-10 (LOW-MED) — update Nginx for rate limit/security headers (depends on OA-04)
Step 10: OA-08 (MEDIUM) — DB purge auth_config (independent; can run before, after, or parallel with steps 6-9)
```

Note: OA-09 is technically part of OA-01 implementation, but task treats them as separate approvals. Sequence: OA-01 → OA-09 (OA-09 requires OA-01 permission to exist).

Ordering nuance: OA-08 (DB purge) can be executed any time (independent). OA-09 depends on OA-01 only.

---

## 5. Execution Prerequisites

| Prerequisite | Required before |
|---|---|
| Source verification complete (SA-01 to SA-05, 13/13 tests) | All code approvals (OA-01, OA-02, OA-03, OA-04, OA-05) |
| OA-01 approved | OA-02, OA-03, OA-09 |
| OA-01 + OA-02 approved | OA-03 (for full effect) |
| OA-04 approved | OA-10 |
| OA-06 approved | OA-07 |
| DB access available | OA-08 |
| Nginx config access | OA-10 |

---

## 6. No-Production-Execution Capability Matrix

| Approval | Category | Without Production: can edit code? | Without Production: can test? | Without Production: can verify effect? |
|---|---|---|---|---|
| OA-01 | Source code + RBAC | YES (source edits) | YES (unit tests) | NO (endpoints still public until rebuild) |
| OA-02 | Source code + RBAC | YES | YES | NO |
| OA-03 | Source code | YES | YES | NO |
| OA-04 | Security configuration | YES | YES (unit tests for middleware) | NO (rate limit not active in prod) |
| OA-05 | Security configuration | YES | YES (unit tests) | NO (CSRF not enforced in prod) |
| OA-06 | Production runtime | NO (image build) | NO | NO |
| OA-07 | Production runtime | NO (container restart) | NO | YES (container restarted) |
| OA-08 | Database changes | NO (DB access) | NO | YES (DB migrated) |
| OA-09 | Source code + RBAC | YES | YES | NO |
| OA-10 | Security configuration | NO (Nginx config on prod) | NO | YES (after Nginx reload) |

---

## 7. Strict Prohibitions (reiterated)

None of OA-01 to OA-10 may be executed in this phase (PART44.1 is review-only). All statuses remain PENDING until operator explicitly decides.