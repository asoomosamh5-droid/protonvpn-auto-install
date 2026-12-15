# ABBAD INTEL — PART47: Minimum Launch Approvals

## Purpose

Classify every pending approval and input as: **REQUIRED FOR INITIAL LOCAL LAUNCH**, **REQUIRED FOR PUBLIC HTTPS LAUNCH**, **REQUIRED FOR OPTIONAL FEATURES**, or **NOT REQUIRED FOR INITIAL LAUNCH**. Identify the smallest safe approval set that enables the 9 target capabilities for initial local launch.

**Reconciled from:** PART47-APPROVAL-RECONCILIATION.md (OA-01 source-implemented; OA-09 redundant; OA-03/05/08 deferred)

---

## 1. Target Capabilities for Initial Local Launch

| # | Capability | Current Blockers | Notes |
|---|---|---|---|
| 1 | Frontend | None (port 3000 Up) | Serves static pages; needs backend for data |
| 2 | Backend | Port 8000 not published (BUG-45-005) | Up internally; health works via exec |
| 3 | PostgreSQL connectivity | None (backend on `newsintel_data` with DB) | Host port 5432 open |
| 4 | Redis connectivity | None (backend on `newsintel_data` with Redis) | Host port 6379 open |
| 5 | Authentication | AuthGate on /api/v1/* (by design); OA-01 source-done | Needs runtime activation (OA-06/07); needs real credentials |
| 6 | RSS/GDELT news collection | JSON connector not in runtime (BUG-45-003); network mismatch (BUG-45-001) | Free providers; no keys needed |
| 7 | News display | Frontend→backend connectivity (BUG-45-001) | Requires API data flow |
| 8 | Basic map | API connectivity + data (BUG-45-001) | pgvector NOT required |
| 9 | Basic search | API connectivity + data (BUG-45-001) | pgvector NOT required |

---

## 2. Approval Classification

| Approval / Input | Exact Scope (recovered) | Classification | Rationale |
|---|---|---|---|
| **OA-01** | `json-sources:read` permission + `require_permission` on GET `/json-sources` + `GET /json-sources/{id}` | **SOURCE-IMPLEMENTED** (no action) | Already implemented in source (13/13 tests pass). Runtime activation via OA-06/OA-07. |
| **OA-02** | 5 granular perms (`create/update/delete/test/preview`) + least-privilege role matrix + endpoint dependency mapping | **REQUIRED FOR OPTIONAL FEATURES** | Mutations not needed for read/display/collection. Only enables Create/Edit/Delete/Test/Preview UI buttons. |
| **OA-04** | Rate limiting middleware (`slowapi`) on `/json-sources/*`: reads 60/min, writes 10/min, test/preview 5/min, 429 + `Retry-After` | **REQUIRED FOR OPTIONAL FEATURES** | DoS protection; not required for initial local launch. Conditional on OA-10. |
| **OA-06** | Rebuild `newsintel-backend:latest` Docker image from current source (includes all PART38–44 fixes + OA-01/02/04 source changes) | **REQUIRED FOR INITIAL LOCAL LAUNCH** | **Critical path**: Activates OA-01 GET auth, redaction, json connector registration, auth_configured, enum validation. Without it, runtime has NONE of the source fixes. |
| **OA-07** | Restart `newsintel_backend` container with new image from OA-06 | **REQUIRED FOR INITIAL LOCAL LAUNCH** | **Critical path**: Required to activate new image. Also executes unified compose change that fixes BUG-45-001 (network mismatch) and BUG-45-005 (port publishing). |
| **OA-09** | `require_permission("json-sources:read")` on GET endpoints | **SOURCE-SATISFIED BY OA-01** (no action) | Already present in source at `json_sources.py:139` and `:238` per OA-01 implementation. No separate approval/code change. |
| **OA-10** | Nginx config: security headers, `Retry-After` passthrough, optional rate-limit zone (if OA-04) | **REQUIRED FOR PUBLIC HTTPS LAUNCH** | Only needed when nginx edge is deployed (public HTTPS). Not required for local launch. |
| **OA-03** | Wildcard `json-sources:*` support | **NOT REQUIRED FOR INITIAL LAUNCH** | Optional convenience; deferred. |
| **OA-05** | CSRF token validation | **NOT REQUIRED FOR INITIAL LAUNCH** | Bearer-token API; CSRF N/A. Deferred. |
| **OA-08** | DB purge `auth_config` | **NOT REQUIRED FOR INITIAL LAUNCH** | Redaction-only is safe default; deferred. |

---

## 3. Input / Decision Classification

| Input / Decision | Description | Classification | Rationale |
|---|---|---|---|
| **I1: TLS certs** | `./certs/fullchain.pem` + `privkey.pem` for production nginx | **REQUIRED FOR PUBLIC HTTPS LAUNCH** | Nginx exited due to missing certs; not needed for local HTTP launch. |
| **I2: Production env** | `SECRET_KEY` 32+ chars, `ENVIRONMENT=production`, `DEBUG=false`, prod CORS origin | **REQUIRED FOR PUBLIC HTTPS LAUNCH** | Dev defaults allow local launch; production mode validates insecure settings only when `ENVIRONMENT=production`. |
| **I3: Provider keys** | NewsAPI, Reddit, Telegram, TikTok, X, YouTube, Meta (10 providers) | **REQUIRED FOR OPTIONAL FEATURES** | Only for selected live providers. RSS/GDELT/JSON custom work without keys. |
| **M1: Ollama model** | Switch `qwen2.5:7b` (OOM) → `llama3.2:3b` (verified present, fits RAM) | **REQUIRED FOR OPTIONAL FEATURES** | Only for AI chat/summarize/translate. Not needed for core news features. |

---

## 4. Minimum Safe Approval Set for Initial Local Launch

| # | Approval | Why Required | Enables |
|---|---|---|---|
| 1 | **OA-06** (rebuild backend image) | Source fixes (OA-01 GET auth, redaction, json connector, auth_configured, enum validation) are NOT in production image `sha256:461e39680a5d`. | 2, 3, 4, 5, 6 |
| 2 | **OA-07** (restart backend container) | Activates new image; also executes unified compose restart that fixes BUG-45-001 (network) and BUG-45-005 (port publishing). | 1, 2, 6, 7, 8, 9 |

**Total: 2 approvals (OA-06, OA-07)**

**OA-01 is already source-implemented. OA-09 is already satisfied by OA-01. No other approvals required.**

### What These Two Approvals Unlock

| Capability | How OA-06+OA-07 Unlocks It |
|---|---|
| Frontend data API | Unified compose puts frontend/backend on same network; backend port published |
| Backend functionality | New image includes PART38–44 fixes + OA-01 auth + json connector |
| PostgreSQL/Redis | Already reachable on `newsintel_data`; new image ensures correct config |
| Authentication | OA-01 `require_permission` on GET endpoints active in new image; AuthGate already enforced |
| RSS/GDELT collection | JSON connector registered in new image; scheduler runs on backend |
| News display | Frontend→backend API flow restored; data collected via free providers |
| Basic map/search | API connectivity restored; data available |

---

## 5. Dependencies Between Minimum Approvals

| Approval | Depends On | Dependency Type |
|---|---|---|
| OA-06 | None | Root (but should include OA-01/02/04 source changes if approved) |
| OA-07 | OA-06 | **Hard** — cannot restart with new image until built |

**Critical path:** OA-06 → OA-07 (sequential)

---

## 6. Excluded from Initial Local Launch (By Design)

- OA-02 mutations — UI buttons non-functional; read/display works without
- OA-04 rate limiting — DoS protection only; not a correctness requirement
- OA-10 nginx — Public HTTPS edge not needed for localhost:3000
- I1 TLS certs — Not needed without nginx
- I2 prod env — Dev defaults acceptable for local launch
- I3 provider keys — Only for optional live providers
- M1 model switch — Only for AI features
- OA-03, OA-05, OA-08 — Deferred per PART44.1/PART46

---

## 7. Blanket Authorization Guard

- **Only OA-06 and OA-07 are required for initial local launch.**
- OA-01 is done (source). OA-09 is satisfied by OA-01.
- Each remaining approval (OA-02, OA-04, OA-10, I1, I2, I3, M1) requires its **own independent operator decision**.
- No approval implies any other. No "minimal launch" approval implies OA-02/OA-04/OA-10/etc.

---

*Classification complete. No source, Docker, DB, credential, or config changes performed.*
