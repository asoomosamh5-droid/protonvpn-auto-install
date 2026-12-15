# ABBAD INTEL — PART45: Operator Action Plan

## 1. Purpose

Compile all OA-01 to OA-10 pending decisions, unresolved bugs (BUG-45-001 through BUG-45-012), and runtime blocker findings into a single operator directive. Each action is tagged with required approval, dependency, and estimated impact. No approvals execute in this phase — plan only.

## 2. Operator Approval Items (OA-01 to OA-10)

| OA ID | Action | Required Approval | Dependencies | Estimated Impact | Current Status |
|---|---|---|---|---|---|
| OA-01 | Add `json-sources:read` permission + GET endpoint auth dependency | Explicit operator sign-off | Prerequisite: none (root) → gates OA-02, OA-03, OA-09 | HIGH — enables read auth on GET /json-sources and GET /json-sources/{id} | PENDING |
| OA-02 | Add granular `json-sources:create/update/delete/test/preview` perms + role assignments | Explicit operator sign-off | OA-01 prerequisite | HIGH — restores mutation functionality; per-role matrix: ADMIN all 5; ANALYST test/preview; VIEWER read only | PENDING |
| OA-03 | Add wildcard `json-sources:*` support in `has_permission()` | Explicit operator sign-off | OA-01, OA-02 (for full effect) | MEDIUM — convenience for roles needing all perms; optional | PENDING |
| OA-04 | Add rate limiting middleware (`slowapi`/`limiter` + Redis) to `/json-sources/*` | Explicit operator sign-off | OA-10 Nginx config only needed if rate limit approved; otherwise independent | MEDIUM — DoS/abuse protection; app-level limiter + optional Nginx zone | PENDING |
| OA-05 | Add CSRF token validation for browser state-changing requests | Explicit operator sign-off | Independent but requires auth sessions (OA-01/OA-09 help); frontend token handling | LOW-MEDIUM — defense-in-depth; frontend token generation/header injection required | PENDING |
| OA-06 | Rebuild backend image `newsintel-backend:latest` from current source (includes all PART38–44 fixes) | Explicit operator sign-off | Depends on OA-01..OA-05 code changes being included in rebuilt image | HIGH — deploys all source fixes to production runtime; prerequisite for OA-07 | PENDING |
| OA-07 | Restart production backend container with new image from OA-06 | Explicit operator sign-off | OA-06 prerequisite | HIGH — brief downtime (~5-10s); activates OA-01..05 in production; health check must pass | PENDING |
| OA-08 | DB migration: purge `auth_config` from existing source `config` JSON columns | Explicit operator sign-off | DB access (requires operator/DB admin); related to credential rotation (OA-07 template) but independent | MEDIUM — removes residual stored secrets from DB; redaction-only (API layer) already applied | PENDING |
| OA-09 | Add `require_permission("json-sources:read")` to GET endpoints `list_json_sources` / `get_json_source` | Explicit operator sign-off | OA-01 prerequisite — permission must exist first | HIGH — enforces read permission on GET endpoints; if OA-01 approved but OA-09 not, endpoints public despite permission defined | PENDING |
| OA-10 | Update Nginx config for rate-limit zone, `Retry-After` header, security headers (if OA-04 approved) | Explicit operator sign-off | OA-04 prerequisite — only needed if rate-limit approved; otherwise unnecessary | LOW — Nginx edge config; reload after OA-06+07 and OA-04 | PENDING |

## 3. Critical Bug Fixes (Source-Level — No OA Required)

| Bug ID | Fix | Required Approval | Estimated Impact |
|---|---|---|---|
| FIX-45-001 | Add `from app.services.audit import log_action` to `backend/app/api/v1/json_sources.py` | NONE (source-level) | LOW — eliminates NameError on create/update/delete/test. |
| FIX-45-002 | Replace `getattr(request.headers,'get',lambda k:None)(k)` with `request.headers.get("user-agent")` in same file | NONE | LOW — fixes undefined-variable 500 on `/test` endpoint. |

## 4. Critical Infrastructure Blockers (Operator Actions Required)

| ID | Blocker | Action Required | Dependencies | Status |
|---|---|---|---|---|
| BUG-45-001 | Frontend/backend Docker network mismatch | Unify compose project so frontend/backend share a network (dev: both on `newsintel_net`; prod: use unified project) | OA-06/OA-07 (container restart after unified compose) | OPEN |
| BUG-45-002 | Backend image stale (lacks PART38-44 fixes) | Rebuild `newsintel-backend:latest` from current source (OA-06) + restart (OA-07) | OA-06 prerequisite; OA-07 prerequisite | OPEN |
| BUG-45-004 | Nginx exited (missing TLS certs) | Operator provides real TLS certs at `./certs/`; then `nginx -t` && `nginx -s reload` | No OA needed for cert generation; service start approval may be needed | OPEN |
| BUG-45-005 | Backend/DB/Redis not host-port-reachable | Ensure unified compose starts from correct project with intended overrides; publish ports if external access required | OA-06/OA-07 compose restart | OPEN |
| BUG-45-009 | Production model OOM (`qwen2.5:7b`) | Operator approves model switch to `llama3.2:3b` in env/config; or provide sufficient RAM | No PART45 fix (env/model change prohibited); operator decision outside PART45 scope | OPEN |

## 5. Dependency Chain — Minimal Execution Path

```
OA-01 → OA-02 → OA-03 (optional)   +   OA-04 → OA-10 (conditional)
         ↘                               ↙
           OA-09  ←── (requires OA-01 permission)
           ↓
    OA-06 → OA-07 → (activate source fixes in runtime)
           ↘
             OA-08 (DB purge, independent)
           ↓
    OA-10 (Nginx config, if OA-04 approved)
```

**Minimal path**: OA-01 only (enables read auth on GET endpoints; no runtime restart needed).
**Full path**: OA-01 → OA-02 → OA-06 → OA-07 → OA-08 (optional) + OA-04 → OA-10 (conditional).

## 6. Operator Decision Matrix

| Scenario | OA Items Approved | Runtime Result |
|---|---|---|
| A (Minimal) | OA-01 only | GET endpoints require auth + `json-sources:read` permission; no RBAC grants for mutations; no rate limiting/CSRF; image stays stale; frontend/network remains broken. |
| B (Full Security) | OA-01 → OA-02 → OA-06 → OA-07 → OA-08 (opt) + OA-04 → OA-10 (opt) | Full PART43 remediation: read auth, role-based mutations, rebuilt runtime, DB purge, rate limit + Nginx config. |
| C (Infrastructure Fix Only) | BUG-45-001 (network) + BUG-45-004 (nginx) only | Frontend/backend on same network; nginx running with HTTPS; backend still stale (no PART43 fixes in production); no new permissions or rate limiting. |
| D (Model Switch Only) | OA-?? (model env change) only | Ollama model switched (e.g., to `llama3.2:3b`); nothing else changes. |

## 7. Strict Prohibitions (Reiterate)

None of OA-01 to OA-10 may be changed from `PENDING` without explicit operator sign-off.

PART45 does NOT authorize:
- Docker compose down/up/recreate.
- Docker image rebuild/replace.
- Container restart/recreate.
- Production deployment.
- Alembic migrations.
- Database schema/data changes.
- DB purges.
- Credential rotation.
- Password changes.
- RBAC/permission grants.
- Docker Compose/Nginx/Redis/PostgreSQL config changes.
- Production Ollama model changes.

Any blocked action must be documented as a proposal for operator decision outside PART45.

## 8. Next Action Required

Operator must review this plan and issue explicit `APPROVE` / `REJECT` / `DEFER` per OA-01 through OA-10 (or any subset). No implementation begins until individual OA statuses change from `PENDING` to `APPROVED`. Each approved OA then gates its dependent actions per the dependency chain.

---