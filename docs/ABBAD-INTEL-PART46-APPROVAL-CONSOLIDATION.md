# ABBAD INTEL — PART46: Approval Consolidation

## Executive Summary

This document consolidates all pending operator approvals for ABBAD INTEL launch into a single, prioritized, operator-readable package. **No approvals have been granted.** All statuses remain PENDING until explicit operator sign-off.

Recovered from FASTTRACK FINAL-REPORT: **"14 runtime blockers require 7 operator approvals (OA-02, OA-06, OA-07, OA-10) + 3 operator-provided inputs (TLS certs, production env, provider keys) + 1 model switch."**

The 7 operator approvals are: OA-01, OA-02, OA-04, OA-06, OA-07, OA-09, OA-10. These are separated from 3 operator-provided inputs (TLS certs, production `.env.production` config, provider API keys) and 1 model switch (Ollama qwen2.5:7b → llama3.2:3b).

---

## 1. The Seven Operator Approvals (In Priority Order)

| # | Approval ID | Severity | Current Status | Short Description |
|---|---|---|---|---|
| 1 | OA-01 | HIGH | PENDING (source-implemented; runtime not activated) | Protect public GET endpoints with `json-sources:read` permission + auth dependency |
| 2 | OA-02 | HIGH | PENDING | Granular create/update/delete/test/preview permissions + role assignments |
| 3 | OA-04 | MEDIUM | PENDING | Rate limiting middleware on `/json-sources/*` endpoints |
| 4 | OA-06 | HIGH | PENDING | Rebuild backend Docker image from current source |
| 5 | OA-07 | HIGH | PENDING | Restart production backend container with new image (depends on OA-06) |
| 6 | OA-09 | HIGH | PENDING (conditional on OA-01) | Add `require_permission("json-sources:read")` to GET endpoints |
| 7 | OA-10 | LOW-MED | PENDING (conditional on OA-04) | Update Nginx config for rate-limit/security headers |

### Separate from Approvals: Operator-Provided Inputs

| # | Input | Description |
|---|---|---|
| I1 | TLS certificates | Real certs at `./certs/fullchain.pem` + `./certs/privkey.pem` for production Nginx |
| I2 | Production env config | `secret_key` (32+ random chars), `environment: production`, `debug: false`, production CORS origin |
| I3 | Provider API keys | Keys for NewsAPI, Reddit, Telegram, TikTok, X, YouTube, Meta/Facebook/Instagram (10 providers) |

### Separate from Approvals: Model Switch (Operator Decision)

| # | Item | Current | Required |
|---|---|---|---|
| M1 | Ollama model | `qwen2.5:7b` (OOM — doesn't fit ~2.3 GiB RAM) | `llama3.2:3b` (verified present on host) |

---

## 2. Approval ID Definitions and Scope

### OA-01: Protect Public GET Endpoints

**Approval ID:** OA-01
**Original authorized scope:** Add `json-sources:read` permission to `ROLE_PERMISSIONS` in `backend/app/api/deps.py` and restrict `GET /json-sources` / `GET /json-sources/{id}` endpoints.
**Current status:** PENDING at runtime; **source-implemented** (13/13 OA-01 tests pass; `json-sources:read` in all 4 roles).
**Exact action required:** Operator APPROVES; source code already written; runtime activation requires OA-06 (rebuild) + OA-07 (restart).
**Files/services affected:** `backend/app/api/deps.py` (ROLE_PERMISSIONS); `backend/app/api/v1/json_sources.py` (GET endpoints).
**Why needed for launch:** Confirmed exposure of source metadata (names, endpoints, config structure) to unauthenticated callers. Endpoint inventory shows GET endpoints are public.
**Changes:** Source code (permission definition only). No DB, no credentials, no infrastructure.
**Risks:** Authenticated users without `json-sources:read` lose read access (mitigated by granting to all 4 roles). Frontend must handle 401/403 for reads.
**Backup/rollback:** Revert image tag; no data changes.
**Dependencies:** Prerequisite for OA-02, OA-03, OA-09.
**Verification:** Anonymous GET → 401/403; authenticated without perm → 403; with perm → 200, response contains no `auth_config`.
**Recommendation:** APPROVE

---

### OA-02: Granular Create/Update/Delete Permissions

**Approval ID:** OA-02
**Original authorized scope:** Add 5 granular permissions `json-sources:create`, `json-sources:update`, `json-sources:delete`, `json-sources:test`, `json-sources:preview` to `ROLE_PERMISSIONS`; assign least-privilege roles; apply `require_permission()` to 5 mutating endpoints.
**Current status:** PENDING. Source NOT yet modified.
**Exact action required:** Operator APPROVES code edits to `deps.py` + `json_sources.py`, then OA-06/OA-07 for runtime activation.
**Files/services affected:** `backend/app/api/deps.py` (ROLE_PERMISSIONS); `backend/app/api/v1/json_sources.py` (POST/PATCH/DELETE/test/preview endpoints).
**Why needed for launch:** All mutating endpoints return 403 for ALL roles including ADMIN. Frontend JSON Sources mutations (create/edit/delete/test/preview) are non-functional for every user.
**Changes:** Source code only. No DB, no credentials, no infrastructure.
**Risks:** Role over-granting mitigated by documented least-privilege matrix. Approach 1 (strict granular) vs Approach 2 (keep `json-sources:mutate` + add 5 perms) — operator must choose.
**Backup/rollback:** Revert image tag; source code revert removes permissions.
**Dependencies:** DEPENDS ON OA-01 (permission foundation). Blocks: runtime activation needs OA-06/OA-07.
**Verification:** Per-role matrix: ADMIN all 5 → 200; EDITOR create/update/test/preview → 200; ANALYST test/preview → 200; VIEWER all 5 → 403.
**Recommendation:** APPROVE

---

### OA-04: Rate Limiting Middleware

**Approval ID:** OA-04
**Original authorized scope:** Add rate limiting (e.g., `slowapi` / FastAPI-Limiter) to `/json-sources/*` endpoints with per-IP limits: reads 60/min, writes 10/min, test/preview 5/min. Return 429 with `Retry-After`.
**Current status:** PENDING. Source NOT yet modified.
**Exact action required:** Operator APPROVES code addition to `json_sources.py` or new middleware file; then OA-06/OA-07 for runtime activation.
**Files/services affected:** `backend/app/api/v1/json_sources.py` or new middleware file; `requirements.txt` (slowapi/redis); optional Nginx zone (OA-10).
**Why needed for launch:** Confirmed absence of rate limiting — DoS surface exists; brute-force enumeration and abuse of test/preview endpoints possible.
**Changes:** Source code + optional new dependency. No DB, no credentials (Redis already present).
**Risks:** Legitimate heavy users may be blocked; limits must be chosen carefully.
**Backup/rollback:** Revert image tag; remove middleware; no data changes.
**Dependencies:** Independent of OA-01/OA-02. Requires OA-06/OA-07 for production. OA-10 conditional on OA-04 for Nginx-level limiting.
**Verification:** Burst requests → 429 after threshold; spaced requests → 200; per-IP independence.
**Recommendation:** APPROVE

---

### OA-06: Rebuild Production Backend Image

**Approval ID:** OA-06
**Original authorized scope:** Rebuild `newsintel-backend:latest` Docker image from current source code (includes all PART38–44 source changes + any approved OA-01 through OA-05 code changes).
**Current status:** PENDING.
**Exact action required:** Operator APPROVES image rebuild: `docker compose -p newsintel build backend` from current source.
**Files/services affected:** `backend/Dockerfile`, all `backend/app/` source files.
**Why needed for launch:** Production image `sha256:461e39680a5d` (built 2026-12-10) predates all PART38–44 source fixes. Source fixes (secret redaction, enum validation, `auth_configured`, OA-01 permissions) are NOT in production runtime. Connector `json` not registered in running backend.
**Changes:** Infrastructure (image rebuild). No DB, no credentials, no source modification.
**Risks:** Image rebuild failure could leave production without fixes; rollback plan exists (restore previous tag).
**Backup/rollback:** Restore previous image tag (`sha256:461e39680a5d`); restart container with old image.
**Dependencies:** Gates OA-07 (restart). Should include all approved OA-01/OA-02/OA-03/OA-04/OA-05 code changes.
**Verification:** Image hash differs from `461e39680a5d`; `grep auth_config /app/app/api/v1/json_sources.py` confirms absence; PART43 13/13 tests pass in image.
**Recommendation:** APPROVE

---

### OA-07: Restart Production Backend Container

**Approval ID:** OA-07
**Original authorized scope:** Restart `newsintel_backend` container with new image built in OA-06.
**Current status:** PENDING.
**Exact action required:** Operator APPROVES container restart: `docker compose -p newsintel restart backend` or `up -d`.
**Files/services affected:** Running container `newsintel_backend`; compose project `newsintel`.
**Why needed for launch:** New image (OA-06) not activated until container restarted. Without restart, no source fix reaches production runtime.
**Changes:** Infrastructure (container restart). ~5-10s brief downtime. No DB, no credentials.
**Risks:** Brief downtime during restart; if new image fails health check, rollback to previous image possible.
**Backup/rollback:** Restart container with previous image tag (restored in OA-06 rollback).
**Dependencies:** BLOCKED BY OA-06 — cannot restart with new image until built.
**Verification:** Container status `Up` with new image hash; health endpoint `GET /api/v1/health` → 200; PART44 runtime verification suite.
**Recommendation:** APPROVE

---

### OA-09: Authentication Requirement on GET Endpoints

**Approval ID:** OA-09
**Original authorized scope:** Add `require_permission("json-sources:read")` dependency to `GET /json-sources` and `GET /json-sources/{id}` endpoints.
**Current status:** PENDING (conditional on OA-01).
**Exact action required:** Operator APPROVES code edit adding `require_permission("json-sources:read")` dependency to GET endpoints in `json_sources.py`, then OA-06/OA-07 for runtime activation.
**Files/services affected:** `backend/app/api/v1/json_sources.py` (GET endpoints).
**Why needed for launch:** OA-01 defines `json-sources:read` permission but does NOT apply it to GET endpoints. Without OA-09, GET endpoints remain public even after permission is defined.
**Changes:** Source code only. No DB, no credentials, no infrastructure.
**Risks:** Same as OA-01 — authenticated users without permission lose read access; frontend must handle 401/403.
**Backup/rollback:** Revert dependency addition; image rollback via OA-06/OA-07.
**Dependencies:** DEPENDS ON OA-01 (permission must exist first).
**Verification:** Anonymous GET → 401/403; without perm → 403; with perm → 200.
**Recommendation:** APPROVE

---

### OA-10: Update Nginx/CORS/Security Headers

**Approval ID:** OA-10
**Original authorized scope:** Update Nginx configuration for rate limiting support, security headers, CORS headers if OA-04 approved.
**Current status:** PENDING (conditional on OA-04).
**Exact action required:** Operator APPROVES Nginx config updates: security headers, `Retry-After` passthrough, optional rate limit zone for `/json-sources`; then `nginx -t` + reload/restart.
**Files/services affected:** Nginx config (`infrastructure/nginx.production.conf` or `nginx.local.conf`), `docker-compose.prod.yml` (if Nginx config mounted).
**Why needed for launch:** If rate limiting (OA-04) is implemented at application layer, Nginx should pass through rate-limit responses and enforce security headers. CORS should allow production frontend origin.
**Changes:** Infrastructure (Nginx config + reload). No DB, no credentials, no source code.
**Risks:** Nginx config errors can break the whole frontend; must test with `nginx -t`.
**Backup/rollback:** Revert Nginx config; `nginx -s reload`.
**Dependencies:** DEPENDS ON OA-04 — only needed if rate limiting approved and Nginx-layer limiting desired.
**Verification:** Security headers present in responses; rate limit 429 includes `Retry-After`; CORS preflight works.
**Recommendation:** DEFER unless OA-04 is APPROVED (conditional)

---

## 3. Operator-Provided Inputs (Not OA Approvals)

### I1: TLS Certificates

**Description:** Operator places real TLS certificates at `./certs/fullchain.pem` and `./certs/privkey.pem`.
**Why needed:** Production Nginx config (`nginx.production.conf`) references `listen 443 ssl` with cert paths `/etc/nginx/tls/fullchain.pem` + `/etc/nginx/tls/privkey.pem` mounted from `./certs/`. Directory `./certs/` does not exist — no certs present. Nginx exited (127) 2 days ago because certs are missing.
**Changes:** Operator file provisioning outside source/code. No source modification.
**Risks:** Cannot generate fake production certs. Without certs, HTTPS edge cannot start; nginx stays exited.
**Dependencies:** OA-10 conditional on OA-04; nginx start requires certs.

### I2: Production Environment Config

**Description:** Operator sets `secret_key` (32+ random chars), `environment: production`, `debug: false`, production CORS origin (`https://<domain>`) in `.env.production`.
**Why needed:** Current `secret_key` is dev placeholder (`dev-secret-change-me-in-production`); `debug=True`; `environment: development`; CORS origins localhost-only. `validate_runtime_settings()` only blocks insecure defaults in production (`environment in {"production","prod"}`).
**Changes:** Operator `.env.production` provisioning. No source modification (code reads from env).
**Risks:** Dev secret key weakens all JWTs; debug=True leaks internals; CORS localhost-only blocks production frontend domain.
**Dependencies:** Needed before OA-06/OA-07 runtime activation for production correctness.

### I3: Provider API Keys

**Description:** Operator configures live provider API keys: NewsAPI, Reddit (client_id/secret), Telegram (bot token), TikTok (API key), X/Twitter (bearer token), YouTube (API key), Meta/Facebook/Instagram (Graph API token).
**Why needed:** All provider keys empty/default. GDELT, RSS, JSON custom are free (no keys needed). 10 providers require operator-provided credentials.
**Changes:** Operator provisioning via `.env.production` or UI JSON Sources `auth_config` fields. No source modification.
**Risks:** Without keys, live ingestion limited to GDELT/RSS only.
**Dependencies:** Needed for full provider functionality after OA-06/OA-07.

---

## 4. Model Switch (Operator Decision, Not OA)

**Item:** Ollama model
**Current:** `qwen2.5:7b` — does not fit host RAM (~2.3 GiB available); OOM risk.
**Required:** `llama3.2:3b` — verified present on host Ollama (`curl localhost:11434/api/tags` → 200; 3 models: llama3.2:1b, llama3.2:3b, qwen2.5:7b).
**Changes:** Operator env/config change on host Ollama (not prohibited by PART45 outside PART45 scope).
**Risks:** AI chat/summarize functionality degraded without model switch.
**Recommendation:** Switch to `llama3.2:3b` for initial launch.

---

## 5. Classification Summary

| Category | Count | Items |
|---|---|---|
| OA Approvals Required | 7 | OA-01, OA-02, OA-04, OA-06, OA-07, OA-09, OA-10 |
| OA Approvals Deferred (Optional) | 3 | OA-03 (wildcard), OA-05 (CSRF), OA-08 (DB purge) |
| OA Approvals Not Required for Launch | 0 | — |
| Operator-Provided Inputs | 3 | I1 TLS certs, I2 production env, I3 provider keys |
| Operator Decisions (non-OA) | 1 | M1 Ollama model switch |

**Seven required approvals:** OA-01, OA-02, OA-04, OA-06, OA-07, OA-09, OA-10.
**Seven items needing operator action (counting inputs + model):** I1, I2, I3, M1 (4 non-OA items).
**Total operator actions for initial launch:** 7 approvals + 4 operator-provided inputs/decisions = 11 discrete decisions.

---

## 6. Source-Implemented vs Not Yet Implemented

| OA ID | Source-Implemented? | Runtime-Activated? | Requires OA-06/OA-07? |
|---|---|---|---|
| OA-01 | ✅ Yes (13/13 tests pass) | ❌ No (stale image) | Yes |
| OA-02 | ❌ No (source not edited) | ❌ No | Yes |
| OA-04 | ❌ No (no limiter in source) | ❌ No | Yes |
| OA-06 | N/A (deployment action) | N/A | Yes |
| OA-07 | N/A (deployment action) | N/A | Yes |
| OA-09 | ❌ No (GET endpoints public) | ❌ No | Yes |
| OA-10 | N/A (nginx config) | ❌ No | N/A (nginx reload) |

**Read-only confirmation:** No source code modified. No images rebuilt. No containers restarted. No DB changes. No `.env` changes. No credentials rotated.

---

## 7. Strict Restrictions (Reiterated)

**Never treat this document as approval.** No OA-01 through OA-10 may be changed from PENDING to APPROVED without explicit operator sign-off. PART46 does NOT authorize:
- Docker compose down/up/recreate
- Docker image rebuild/replace
- Container restart/recreate
- Production deployment
- Alembic migrations
- Database schema/data changes
- DB purges
- Credential rotation
- Password changes
- RBAC/permission grants
- Docker Compose/Nginx/Redis/PostgreSQL config changes
- Production Ollama model changes

All items remain **PENDING** awaiting operator decisions.
