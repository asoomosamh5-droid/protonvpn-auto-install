# ABBAD INTEL — PART46: Operator Decision Sheet

## Purpose

Read-only, text-only decision interface. Each required operator decision is presented independently. **None of these decisions constitute approval.** No implementation will occur until explicit per-item sign-off.

**Total decisions required: 11** (7 OA approvals + 3 operator-provided inputs + 1 model switch decision).

---

## The Seven OA Approvals (Each Independent)

For each OA approval below, choose one: **APPROVE** / **REJECT** / **DEFER**.

---

### Decision 1: OA-01 — Protect Public GET Endpoints

**Approval ID:** OA-01
**Problem:** `GET /json-sources` and `GET /json-sources/{id}` have no per-endpoint permission check. Any unauthenticated caller can enumerate all JSON Source records (names, endpoints, config structure).
**What will change:** `backend/app/api/deps.py` adds `json-sources:read` to ROLE_PERMISSIONS for all 4 roles; `backend/app/api/v1/json_sources.py` GET endpoints get `require_permission("json-sources:read")` dependency (if OA-09 also approved).
**Risks:** Authenticated users without `json-sources:read` lose read access (mitigated by granting to all 4 roles). Frontend must handle 401/403 for reads.
**What will NOT change:** POST/PATCH/DELETE/test/preview behavior; database data; source redaction (already done).
**Status:** PENDING. Source code for OA-01 already implemented (13/13 tests pass); runtime activation requires OA-06/OA-07.
**Dependent on:** None (root).
**Blocks:** OA-02, OA-03, OA-09.
**Decision:** ☐ APPROVE ☐ REJECT ☐ DEFER

---

### Decision 2: OA-02 — Granular Create/Update/Delete Permissions

**Approval ID:** OA-02
**Problem:** `ROLE_PERMISSIONS` has no `json-sources:create/update/delete/test/preview`. All mutating endpoints return 403 for ALL roles including ADMIN. Frontend JSON Source mutations non-functional.
**What will change:** Add 5 granular permissions to `deps.py`; apply `require_permission()` to POST/PATCH/DELETE/test/preview endpoints; assign least-privilege roles (ADMIN all 5; EDITOR create/update/test/preview; ANALYST test/preview; VIEWER read only).
**Risks:** Role over-granting mitigated by documented least-privilege matrix. Approach 1 (strict granular) vs Approach 2 (keep `json-sources:mutate` + add 5 perms) — operator must choose approach.
**What will NOT change:** Read endpoint access control (OA-01); source redaction; database data.
**Status:** PENDING. Source not yet edited.
**Dependent on:** OA-01 (permission foundation).
**Blocks:** Runtime activation requires OA-06/OA-07.
**Decision:** ☐ APPROVE ☐ REJECT ☐ DEFER

---

### Decision 3: OA-04 — Rate Limiting Middleware

**Approval ID:** OA-04
**Problem:** No rate limiting on `/json-sources/*` endpoints; DoS/abuse surface exists.
**What will change:** Add rate limiting (e.g., `slowapi`) with per-IP limits: reads 60/min, writes 10/min, test/preview 5/min. Return 429 with `Retry-After`.
**Risks:** Legitimate heavy users may be blocked; limits must be chosen carefully.
**What will NOT change:** Auth/RBAC behavior; response contract for successful requests.
**Status:** PENDING. No limiter exists in source.
**Dependent on:** None (independent).
**Blocks:** OA-10 (conditional).
**Decision:** ☐ APPROVE ☐ REJECT ☐ DEFER

---

### Decision 4: OA-06 — Rebuild Production Backend Image

**Approval ID:** OA-06
**Problem:** Production backend image `sha256:461e39680a5d` (built 2026-12-10) predates all PART38–44 source fixes. Source fixes inactive in runtime.
**What will change:** New backend Docker image built from current source via `docker compose -p newsintel build backend`.
**Risks:** Image rebuild failure could leave production without fixes; rollback plan exists (restore previous tag).
**What will NOT change:** Database data; source files; compose files.
**Status:** PENDING. Image hash unchanged since build date.
**Dependent on:** None (root). Should include all approved OA-01/OA-02/OA-04 source changes.
**Blocks:** OA-07 (cannot restart without new image).
**Decision:** ☐ APPROVE ☐ REJECT ☐ DEFER

---

### Decision 5: OA-07 — Restart Production Backend Container

**Approval ID:** OA-07
**Problem:** New image (OA-06) not activated until container restarted.
**What will change:** Container `newsintel_backend` restarted with new image from OA-06. ~5-10s downtime.
**Risks:** Brief downtime; if new image fails health check, rollback to previous image.
**What will NOT change:** Database; frontend; nginx.
**Status:** PENDING. Container still runs stale image.
**Dependent on:** OA-06 (cannot restart with new image until built).
**Decision:** ☐ APPROVE ☐ REJECT ☐ DEFER

---

### Decision 6: OA-09 — Enforce Permission on GET Endpoints

**Approval ID:** OA-09
**Problem:** Even if OA-01 defines `json-sources:read`, GET endpoints do not apply the permission dependency; they remain public.
**What will change:** `backend/app/api/v1/json_sources.py`: add `require_permission("json-sources:read")` to `GET /json-sources` and `GET /json-sources/{id}`.
**Risks:** Same as OA-01 — authenticated users without permission lose read access; frontend must handle 401/403.
**What will NOT change:** Other endpoints; redaction.
**Status:** PENDING. GET endpoints currently public.
**Dependent on:** OA-01 (permission must exist first).
**Decision:** ☐ APPROVE ☐ REJECT ☐ DEFER

---

### Decision 7: OA-10 — Update Nginx/CORS/Security Headers

**Approval ID:** OA-10
**Problem:** No Nginx config for rate-limit headers (`Retry-After`), security headers, or CORS policy for JSON API.
**What will change:** Nginx config: security headers, `Retry-After` passthrough, optional rate limit zone for `/json-sources`; then Nginx reload/restart.
**Risks:** Nginx config errors can break whole frontend; must test with `nginx -t`.
**What will NOT change:** Application code; DB.
**Status:** PENDING. Conditional on OA-04.
**Dependent on:** OA-04 (only needed if rate limiting approved).
**Decision:** ☐ APPROVE ☐ REJECT ☐ DEFER

---

## The Three Operator-Provided Inputs (Not OA Approvals)

---

### Input I1: TLS Certificates

**Description:** Place real TLS certificates at `./certs/fullchain.pem` and `./certs/privkey.pem`.
**Required for:** Nginx HTTPS edge (BUG-45-004). Nginx exited (127) 2 days ago because certs missing; `./certs/` directory does not exist.
**Not required for:** Minimum local launch (frontend on :3000 direct).
**Decision:** ☐ PROVIDED ☐ NOT YET ☐ N/A (local launch)

---

### Input I2: Production Environment Config

**Description:** Set `SECRET_KEY` (32+ random chars), `ENVIRONMENT=production`, `DEBUG=false`, production CORS origin (`https://<domain>`) in `.env.production`.
**Required for:** `validate_runtime_settings()` to block insecure defaults in production; JWT security; CORS for production domain.
**Status:** NOT PROVIDED — running with dev defaults (`secret_key` placeholder, `debug=True`, CORS localhost-only).
**Decision:** ☐ PROVIDED ☐ NOT YET ☐ N/A (keep dev defaults)

---

### Input I3: Provider API Keys

**Description:** Configure live provider API keys: NewsAPI, Reddit (client_id/secret), Telegram (bot token), TikTok (API key), X/Twitter (bearer token), YouTube (API key), Meta/Facebook/Instagram (Graph API token).
**Required for:** Live ingestion from 10 configured providers. GDELT/RSS/JSON custom work without keys.
**Status:** NOT CONFIGURED — all keys empty/default.
**Decision:** ☐ PROVIDED ☐ NOT YET ☐ N/A (minimum launch uses free providers only)

---

## The One Model Switch Decision

---

### Decision M1: Ollama Model

**Current:** `qwen2.5:7b` — does not fit host RAM (~2.3 GiB available); OOM risk.
**Required:** `llama3.2:3b` — verified present on host Ollama (3 models: llama3.2:1b, llama3.2:3b, qwen2.5:7b).
**Required for:** AI chat/summarize/translate functionality.
**Decision:** ☐ SWITCH TO llama3.2:3b ☐ KEEP qwen2.5:7b ☐ DEFER

---

## Deferred Approvals (Not Required for Initial Launch)

| ID | Status | Reason |
|---|---|---|
| OA-03 | DEFER | Optional convenience; exact-match functional |
| OA-05 | DEFER | Optional defense-in-depth; N/A for Bearer auth |
| OA-08 | DEFER | DB presence unverified; redaction-only safe default |

---

## Strict Restrictions

**DO NOT:** Rebuild images, restart containers, modify compose/nginx/source, run migrations, change credentials, deploy publicly, or execute any pending OA without explicit per-item APPROVE above.
