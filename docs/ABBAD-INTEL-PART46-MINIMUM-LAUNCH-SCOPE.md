# ABBAD INTEL — PART46: Minimum Launch Scope

## Objective

Determine the minimum viable operational launch scope for ABBAD INTEL, based strictly on the verified availability of source code and free (no-key) providers. Optional features are explicitly marked **unavailable** rather than presented as simulated data.

---

## 1. Priority Order (from task spec)

| Priority | Item | Available for Initial Launch? | Notes |
|---|---|---|---|
| 1 | Frontend availability | ✅ YES | Frontend container Up; port 3000 serves static HTML (200). |
| 2 | Backend availability | ✅ YES (internally) | Backend container Up; internal port 8000; health endpoint works via container exec. Not host-reachable (BUG-45-005). |
| 3 | Frontend-to-backend connectivity | ❌ NO (BUG-45-001) | Frontend cannot resolve backend service on shared network; all `/api/*` proxies 500. Requires unified compose (operator approval). |
| 4 | Backend-to-PostgreSQL connectivity | ✅ YES (internal, expected) | Backend and DB share `newsintel_data` network (config-based); DB container Up (healthy). Not host-reachable. |
| 5 | Backend-to-Redis connectivity | ✅ YES (internal, expected) | Backend and Redis share `newsintel_data` network. Not host-reachable. |
| 6 | Authentication | ⚠️ PARTIAL | AuthGate requires Bearer token on all `/api/v1/*` routes (by design, BUG-45-006). Login flow source-verified (token attach in `frontend/src/lib/api.ts:103-108`); runtime login requires credentials. |
| 7 | News collection through already available free providers | ❌ NO (BUG-45-001/002/005) | GDELT, RSS, JSON custom are free (no keys). But backend image stale (BUG-45-002) lacks JSON connector; network fix required for scheduler. After network + image fixes, GDELT/RSS/JSON collection can work with no operator keys. |
| 8 | News display | ❌ NO (BUG-45-001) | Frontend loads static pages but no API data flows (network mismatch). Requires frontend↔backend connectivity. |
| 9 | Basic map functionality | ❌ NO (BUG-45-001; BUG-45-010) | Map data requires API connectivity + DB; semantic search (pgvector) not required for basic map. |
| 10 | Core search | ❌ NO (BUG-45-001) | Search APIs require backend connectivity + data. |

---

## 2. Minimum Viable Launch Scope Definition

The **minimum viable launch** is achieved when all of the following conditions are met:

### A. Infrastructure (Pre-conditions for any functionality)

| # | Condition | Blocker | Required Approval/Input |
|---|---|---|---|
| A1 | Frontend and backend share a Docker network (BUG-45-001 fixed) | BUG-45-001 | OA-06/OA-07 (restart) |
| A2 | Backend image rebuilt from current source (BUG-45-002/003 fixed) | BUG-45-002, BUG-45-003 | OA-06 (rebuild) |
| A3 | Backend port published to host (BUG-45-005 fixed) | BUG-45-005 | OA-06/OA-07 (unified compose) |
| A4 | Production env config provided (secret_key, environment=production, debug=false, CORS origin) | BUG-45-013 | I2 (input) |
| A5 | JSON source mutations functional (BUG-45-007 fixed) | BUG-45-007 | OA-02 (+OA-01, OA-09, OA-06/OA-07 for runtime) |
| A6 | Source redaction contract enforced (BUG-45-002 fixed) | BUG-45-002 | OA-06/OA-07 |

### B. Functional Requirements (Must Work)

| # | Requirement | Blocker | Required Approval/Input |
|---|---|---|---|
| B1 | Frontend availability (port 3000, static pages) | — | — (already working) |
| B2 | Backend health endpoint | — | — (already working via container exec) |
| B3 | Frontend→backend `/api/v1/health` via frontend proxy returns 200 | BUG-45-001 | OA-06/OA-07 |
| B4 | Authentication works (login → token → authenticated API calls) | BUG-45-006 | Real credentials (operator) |
| B5 | News collection through free providers (GDELT, RSS, JSON custom) | BUG-45-002/003/001 | OA-06/OA-07 (no provider keys needed for these) |
| B6 | News display in frontend (JSON Sources list, news feed) | BUG-45-001, BUG-45-007 | OA-02 (if mutations needed), OA-01/OA-09 (read permission for JSON Sources list) |
| B7 | Basic map functionality (static map + API data) | BUG-45-001 | OA-06/OA-07 |

### C. Optional (Explicitly Unavailable for Initial Launch)

| # | Item | Status | Reason |
|---|---|---|---|
| C1 | Ollama AI chat/summarize/translate | UNAVAILABLE | BUG-45-009 (model OOM); requires model switch decision (M1). |
| C2 | Semantic search (pgvector) | UNAVAILABLE | BUG-45-010 (pgvector missing; alembic heads unmerged). |
| C3 | Live ingestion from paid providers (NewsAPI, Reddit, Telegram, TikTok, X, YouTube, Meta/Facebook/Instagram) | UNAVAILABLE | BUG-45-011 (no provider keys; I3 not provided). |
| C4 | Real camera/satellite feeds | UNAVAILABLE | BUG-45-010 (pgvector/schema); provider credentials absent. |
| C5 | JSON Source mutations (create/update/delete/test/preview) | UNAVAILABLE until OA-02 + OA-06/OA-07 | BUG-45-007 (RBAC gap). |
| C6 | Rate limiting on JSON endpoints (OA-04) | UNAVAILABLE until OA-04 + OA-06/OA-07 | OA-04 pending. |
| C7 | CSRF protection (OA-05) | UNAVAILABLE (DEFERRED per decision sheet) | OA-05 DEFER; architecture note: CSRF not applicable (Bearer auth only). |
| C8 | Wildcard `json-sources:*` support (OA-03) | UNAVAILABLE (DEFERRED) | OA-03 DEFER (optional convenience). |
| C9 | DB purge of `auth_config` (OA-08) | UNAVAILABLE (DEFER) | Redaction-only is the safe default; DB presence unverified. |
| C10 | Nginx production HTTPS edge (OA-10) | UNAVAILABLE | BUG-45-004 (missing certs); conditional on OA-04. |

---

## 3. Minimum Viable Launch Feature Set (Explicit)

The minimum viable launch is defined by these minimum functional requirements:

1. **Frontend serves** (static pages + proxy to backend) — requires A1 (network fix).
2. **Backend API reachable** (host port published, or via frontend proxy) — requires A1, A2, A3.
3. **Authentication enforced** (login → Bearer token → authenticated requests) — requires BUG-45-006 satisfied (source already; needs operator credentials for runtime test).
4. **JSON Sources read access controlled** (OA-01 + OA-09 applied) — requires OA-01 (source done), OA-09 (approval), OA-06/OA-07 (runtime).
5. **GDELT/RSS/JSON custom news collection** works — requires A1, A2 (json connector registered in rebuilt image); no provider keys needed for these free providers.
6. **JSON Sources list displays sources** (read permission for all roles via OA-01) — requires OA-01/OA-09 runtime.

---

## 4. Clearly Unavailable Features (Not Present)

The following are **not available** in the initial launch, and must not be presented as simulated data:

- Ollama AI features (model OOM)
- Semantic search (pgvector missing)
- Live ingestion from 10 configured providers (no keys)
- JSON Source mutations (RBAC gap)
- Rate limiting (OA-04 pending)
- CSRF protection (DEFERRED; N/A for Bearer auth)
- Nginx HTTPS edge (missing certs)
- DB purge (OA-08 DEFER)

---

## 5. Readiness Summary

| Category | Available for Initial Launch | Blocking Blocker |
|---|---|---|
| Infrastructure (network, image, ports) | NO | BUG-45-001, BUG-45-002, BUG-45-003, BUG-45-004, BUG-45-005 |
| Authentication flow | PARTIAL (source) | BUG-45-006 (by design); needs operator credentials |
| News collection (free providers) | NO (blocked by infra) | BUG-45-001/002/005 |
| News display | NO (blocked by infra) | BUG-45-001 |
| Basic map | NO (blocked by infra) | BUG-45-001 |
| Core search | NO (blocked by infra) | BUG-45-001 |
| Optional features (AI, semantic, paid providers, mutations, rate limit) | UNAVAILABLE | BUG-45-009, BUG-45-010, BUG-45-011, BUG-45-007, OA-04 |

---

## 6. Minimum Launch Sequence (Conceptual)

```
Operator inputs:
  1. I1: TLS certs (only if nginx needed for initial launch — see note)
  2. I2: .env.production (secret_key, environment=production, debug=false, CORS origin)
  3. I3: provider keys (NOT needed for minimum launch)
  4. M1: Ollama model switch (NOT needed for minimum launch)

Operator approvals:
  A1: OA-01 (already source-done; runtime via OA-06/OA-07)
  A2: OA-02 (mutations)
  A3: OA-04 (rate limit on json endpoints) — optional for minimum launch
  A4: OA-06 (rebuild backend + frontend images)
  A5: OA-07 (restart containers)
  A6: OA-09 (enforce read permission on GET endpoints)
  A7: OA-10 (nginx/cors/security headers) — conditional on OA-04

Infrastructure fixes:
  - BUG-45-001: unified compose (requires OA-06/OA-07)
  - BUG-45-002/003: backend image rebuild (OA-06)
  - BUG-45-005: port publishing (OA-06/OA-07 unified compose)
  - BUG-45-004: nginx needs certs (I1) + OA-10 (if OA-04)
```

**Note:** For the absolute minimum launch, TLS certs (I1) and OA-10 are NOT required if the frontend serves on port 3000 directly and backend is reachable via the same network (not via nginx). The task's priority order lists "Frontend availability" first, then "Backend availability", then connectivity. A local HTTP-only launch (localhost:3000 frontend, backend on internal network) can work without nginx/TLS.

---

*Minimum launch scope defined 2026-12-12. Read-only analysis.*
