# Operator Approval Register — PART41

## Overview
This register tracks all changes requiring operator approval that were identified during PART41
but deferred to a subsequent phase (after initial UI deployment).

## Approval Items

| # | Approval Item | File / Location | Risk | Approval Required | Status |
|---|---|---|---|---|---|
| 1 | Add `json-sources:*` to ROLE_PERMISSIONS in `deps.py` | `backend/app/api/deps.py` | Mutations (create/edit/delete/test/preview) remain 403 for all roles including ADMIN. Frontend UI save/test/preview buttons become functional. | Required | ⏳ Pending |
| 2 | Mask `auth_config` in `JSONSourceRead` schema (never return raw secrets) | `backend/app/api/v1/json_sources.py` | Leakage of bearer tokens, usernames/passwords in GET /json-sources/{id} responses. Compliance with data-protection policy. | Required | ⏳ Pending |
| 3 | Add rate limiting to all `/json-sources/*` endpoints | `backend/app/api/v1/json_sources.py` | Without limits, malicious or accidental high-volume requests can degrade service. | Recommended | ⏳ Pending |
| 4 | Add CSRF protection for browser mutation endpoints | `backend/app/api/v1/json_sources.py` | Cross-site request forgery if UI is embedded in external sites (low risk for internal deployment). | Optional | ⏳ Pending |
| 5 | Rebuild backend Docker image `newsintel_backend:latest` with PART38+39 fixes | `backend/Dockerfile` / `backend/app/` | Running image `sha256:461e39680a5d` lacks `json.py` FK fix, `[*]` wildcard fix, metadata preservation, `collect_all_active` integration. Without these, camera/satellite collection silently fails. | Required | ⏳ Pending (backend ops) |
| 6 | Install `pgvector` extension in PostgreSQL (or confirm keyword-entity fallback) | `infrastructure/postgres/` | Semantic search unavailable; all JSON source queries are keyword-entity only. If vector search is required later, PG must have `vector` extension. | Required (future) | ⏳ Not started |
| 7 | Configure live external provider keys (API credentials) | `.env` / `infrastructure/` | All `auth_config` fields currently empty. Live provider integration cannot be verified without real credentials. | Required (future) | ⏳ Not started |

## Approval Workflow

1. **Submit**: Engineer files approval request with item ID, risk description, and proposed fix.
2. **Review**: Architect / Tech Lead reviews security/compliance impact.
3. **Decision**: Operator (or designated approver) accepts, defers, or rejects.
4. **Implement**: Engineer applies fix; runs `npm run build`, `npm run typecheck`.
5. **Verify**: QA runs affected test suites; confirms no regressions.
6. **Close**: Item marked complete; documentation updated.

## Current Blockers (require item 1 or 5 to resolve first)

- Frontend UI save/test/preview buttons emit 403 when clicked (even as ADMIN).
- Backend container lacks PART38+39 fixes → camera/satellite collection fails silently.
- No live provider verification possible (keys empty).

## Next Approvals Needed

1. **Immediate**: Item 1 (`json-sources:*` permissions) and Item 5 (backend rebuild).
2. **Short-term**: Item 2 (`auth_config` masking) and Item 3 (rate limiting).
3. **Optional**: Item 4 (CSRF protection).
4. **Future**: Items 6-7 (pgvector, provider keys).

## Decision Log

| Date | Item | Decision | By |
|---|---|---|---|
| 2026-12-12 | Item 1 (RBAC) | Deferred — UI deployed first; RBAC fix in Phase 2 | — |
| 2026-12-12 | Item 5 (Backend rebuild) | Deferred — requires Docker compose restart | — |
| 2026-12-12 | Item 2 (Secrets masking) | Deferred — schema change required | — |