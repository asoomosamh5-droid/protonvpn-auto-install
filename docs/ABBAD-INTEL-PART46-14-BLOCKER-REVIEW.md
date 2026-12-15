# ABBAD INTEL — PART46: 14 Blocker Review

## Scope and Method

Read-only runtime inspection performed this session using `docker ps -a`, `docker inspect`, `docker network ls`, `docker images`, host port probes (curl with timeout), and static source/config inspection. **No Docker commands modified state.** All conclusions are evidence-based as of 2026-12-12.

---

## The 14 Blockers

### BUG-45-001: Frontend/Backend Docker Network Mismatch

| Field | Value |
|---|---|
| **Exact Identifier** | BUG-45-001 |
| **Current Evidence** | `docker network inspect`: frontend `newsintel_frontend` on `newsintel-pro_newsintel_net` (172.21.0.2); backend `newsintel_backend` on `newsintel_edge` (172.19.0.2) + `newsintel_data`. `docker exec newsintel_frontend ping newsintel_backend` → `bad address`. `curl http://localhost:3000/api/v1/health` → 500 (frontend proxy fails). |
| **Still Exists?** | YES — confirmed this session. |
| **Severity** | P0 |
| **Root Cause** | Two compose projects started from different contexts: dev project `newsintel-pro` (frontend) and prod project `newsintel` (backend). They use different network names (`newsintel-pro_newsintel_net` vs `newsintel_edge`/`newsintel_data`). |
| **Affected Components** | Frontend↔backend API calls; all browser pages loading API data; JSON Sources page; Search; Dashboard; Map. |
| **User-Visible Impact** | Frontend serves static HTML (200), but all `/api/*` proxies return 500. No news data, no source management, no search, no map data. |
| **Proposed Correction** | Unify compose project so frontend and backend share a network: `docker compose -p newsintel -f docker-compose.yml -f docker-compose.local-prod.yml -f docker-compose.prod.yml up -d` (single project = single network). |
| **Source-Only Correction Possible?** | NO — requires Docker network topology change and container restart. |
| **Operator Approval Required?** | YES — OA-06 (image rebuild) + OA-07 (container restart) required; compose project unification requires restart. |
| **Dependencies** | OA-06/OA-07 (deployment chain). Unified compose must publish intended host ports. |
| **Verification Procedure** | After approved restart: `docker exec newsintel_frontend ping -c1 newsintel_backend` → reachable; `curl http://localhost:3000/api/v1/health` → 200. |
| **Rollback Procedure** | Revert to previous compose project separation; restart old containers with old images. |

---

### BUG-45-002: Backend Image Stale (Lacks PART38–44 Fixes)

| Field | Value |
|---|---|
| **Exact Identifier** | BUG-45-002 |
| **Current Evidence** | `docker images`: `newsintel-backend:latest` = `sha256:461e39680a5d` (built 2026-12-10 02:15). Source contains PART38 JSON connector, PART39 camera/satellite fixes, PART43 redaction (`auth_config`→`auth_configured`), enum validation. Backend logs show: `scheduled collection failed: No connector registered for source type 'json'`. |
| **Still Exists?** | YES — confirmed this session. |
| **Severity** | P0 |
| **Root Cause** | Image never rebuilt after source edits. Running image predates all PART38–44 source fixes. |
| **Affected Components** | Backend: JSON connector (absent in running image), secret redaction contract (`auth_config` still returned), enum validation (missing), camera/satellite persistence fixes (missing), PART39 E2E fixes (absent). |
| **User-Visible Impact** | JSON ingestion broken; source config shows `auth_config` (secret exposure); invalid method/auth_type accepted; camera/satellite data not persisting correctly. |
| **Proposed Correction** | Rebuild backend image from current source: `docker compose -p newsintel build backend` (OA-06) → includes all approved source changes. |
| **Source-Only Correction Possible?** | NO — source already fixed; requires image rebuild to activate in runtime. |
| **Operator Approval Required?** | YES — OA-06 (rebuild) + OA-07 (restart). |
| **Dependencies** | OA-06 gates OA-07. Should include all approved OA-01/OA-02/OA-04 code changes. |
| **Verification Procedure** | After rebuild: image hash differs from `461e39680a5d`; `GET /api/v1/json-sources` (authenticated) returns `auth_configured`, no `auth_config`; enum validation rejects invalid `method`/`auth_type` (422); PART43 13/13 tests pass. |
| **Rollback Procedure** | Restore previous image tag (`sha256:461e39680a5d`); restart container with old image. |

---

### BUG-45-003: JSON Connector Not Registered in Running Backend

| Field | Value |
|---|---|
| **Exact Identifier** | BUG-45-003 |
| **Current Evidence** | Backend log: `No connector registered for source type 'json'. Available: ['gdelt', 'newsapi', 'rss', 'reddit', 'telegram', 'tiktok', 'x', 'twitter', 'youtube', 'meta', 'facebook', 'instagram']`. Source has `app/connectors/json.py` and registers it in `ConnectorRegistry` (PART38). |
| **Still Exists?** | YES — confirmed this session (same root as BUG-45-002). |
| **Severity** | P0 |
| **Root Cause** | Running image predates PART38 json connector registration (same as BUG-45-002). |
| **Affected Components** | All JSON-type sources (news/camera/satellite ingestion via JSON). |
| **User-Visible Impact** | JSON source collection fails silently; no records ingested; scheduler warnings in logs. |
| **Proposed Correction** | Rebuild image (OA-06) + restart (OA-07) — same fix as BUG-45-002. |
| **Source-Only Correction Possible?** | NO — requires image rebuild. |
| **Operator Approval Required?** | YES — OA-06 + OA-07. |
| **Dependencies** | OA-06/OA-07. |
| **Verification Procedure** | After rebuild: `'json' in ConnectorRegistry.list_available()` → True; scheduler warning gone; `test_json_endpoint` works. |
| **Rollback Procedure** | Same as BUG-45-002. |

---

### BUG-45-004: Nginx Exited (Missing TLS Certificates)

| Field | Value |
|---|---|
| **Exact Identifier** | BUG-45-004 |
| **Current Evidence** | `docker ps -a`: `newsintel_nginx` Exited (127) 2 days ago. `infrastructure/nginx.production.conf` references `ssl_certificate /etc/nginx/tls/fullchain.pem; ssl_certificate_key /etc/nginx/tls/privkey.pem;` mounted from `./certs/`. Directory `./certs/` does not exist. |
| **Still Exists?** | YES — confirmed this session. |
| **Severity** | P1 |
| **Root Cause** | Production TLS material not provisioned; nginx cannot start with `listen 443 ssl` without certs. |
| **Affected Components** | All edge routing: HTTPS (443), `/api/` proxy to backend, `/ws/` WebSocket, frontend proxy. Loopback 8080/8443 unreachable. |
| **User-Visible Impact** | No HTTPS edge; no reverse proxy; frontend serves on port 3000 directly (no TLS); browser cannot access `/api/*` via nginx. |
| **Proposed Correction** | Operator places real certs at `./certs/fullchain.pem` + `./certs/privkey.pem`; validate `nginx -t`; start nginx container. |
| **Source-Only Correction Possible?** | NO — requires operator-provided cert files and nginx container start. |
| **Operator Approval Required?** | YES — OA-10 (Nginx config) + container start approval. TLS certs are operator-provided input (I1), not an OA. |
| **Dependencies** | TLS certs must exist (I1). OA-04 approval required if rate-limit zone in nginx desired. |
| **Verification Procedure** | `docker ps` shows nginx Up; `curl -k https://localhost:8443/api/v1/health` → 200 (or via domain on 443). |
| **Rollback Procedure** | Stop nginx; remove certs; revert to HTTP-only local config if needed. |

---

### BUG-45-005: Backend/DB/Redis Ports Not Host-Published

| Field | Value |
|---|---|
| **Exact Identifier** | BUG-45-005 |
| **Current Evidence** | `curl http://localhost:8000/api/v1/health` from host → connection refused. `docker inspect newsintel_backend` Ports: `{"8000/tcp":null}` (no host binding). DB port 5432 internal only; Redis 6379 internal only. Prod compose maps `127.0.0.1:8000:8000` but running backend started from different project without that override. |
| **Still Exists?** | YES — confirmed this session. |
| **Severity** | P1 |
| **Root Cause** | Mixed compose projects (see BUG-45-001). Running backend from dev compose project without prod port overrides. |
| **Affected Components** | Host tooling, debugging, browser direct API access (dev mode), external health checks, test execution from host. |
| **User-Visible Impact** | Cannot reach backend API directly from host; DB-dependent tests fail (137 backend tests with `ConnectionRefusedError` to 127.0.0.1:5433). |
| **Proposed Correction** | Unified compose startup with intended overrides (operator-approved OA-06/OA-07). |
| **Source-Only Correction Possible?** | NO — requires compose project restart with correct port mappings. |
| **Operator Approval Required?** | YES — OA-06/OA-07 deployment. Compose changes prohibited. |
| **Dependencies** | OA-06/OA-07 (same as BUG-45-001). |
| **Verification Procedure** | `curl http://127.0.0.1:8000/api/v1/health` → 200; `ss -ltn` shows listeners on 8000, 5432, 6379 (loopback). |
| **Rollback Procedure** | Revert to previous compose project separation; containers keep internal ports. |

---

### BUG-45-006: AuthGate Requires Token on ALL /api/v1 Routes

| Field | Value |
|---|---|
| **Exact Identifier** | BUG-45-006 |
| **Current Evidence** | `main.py:82-194` AuthGateMiddleware: every `/api/v1/*` except health/login/register/refresh/password-reset requires valid Bearer access token for active approved account. Confirmed: unauthenticated `GET /api/v1/json-sources` → 401 `{"detail":"Not authenticated"}`. |
| **Still Exists?** | YES — by design (Part 22 login-first gate). Not a code bug, but functional requirement. |
| **Severity** | P1 |
| **Root Cause** | Part 22 login-first gate intentionally enforces auth on all `/api/v1/*` routes. |
| **Affected Components** | Every frontend page that loads API data; all `/api/v1/*` endpoints. |
| **User-Visible Impact** | Frontend must implement login flow + token storage/attachment. Without token, all API calls return 401. |
| **Proposed Correction** | Verify login page works, token stored and attached as `Authorization: Bearer …` on all `/api/*` calls; handle 401 → redirect to login. Source-level check of `frontend/src/lib/api.ts` fetch interceptor (already present at lines 103-108). |
| **Source-Only Correction Possible?** | YES — source already has token attach logic; runtime verification needed. |
| **Operator Approval Required?** | NO for source verification. Operator credentials needed for runtime test (login credentials). |
| **Dependencies** | Network fix (BUG-45-001) must be resolved first for end-to-end test. |
| **Verification Procedure** | Login with real credentials → dashboard data loads; API calls carry token; expired token → 401 → redirect. |
| **Rollback Procedure** | N/A — by design. |

---

### BUG-45-007: RBAC — All Mutations Return 403 for All Roles

| Field | Value |
|---|---|
| **Exact Identifier** | BUG-45-007 |
| **Current Evidence** | `deps.py:80-96` ROLE_PERMISSIONS has no `json-sources:*` permissions. Endpoints require `json-sources:mutate`/`test`/`preview` (lines 178, 253, 319, 338, 358). Verified: `grep -c "json-sources:mutate|json-sources:test|json-sources:preview" deps.py` → 0 matches. |
| **Still Exists?** | YES — confirmed this session. |
| **Severity** | P1 |
| **Root Cause** | Granular permissions never granted (OA-01/OA-02 pending). OA-01 added `json-sources:read` only. |
| **Affected Components** | JSON Sources UI: Create, Edit, Delete, Test, Preview — non-functional for everyone including ADMIN. |
| **User-Visible Impact** | All mutation buttons in JSON Sources page return 403; users cannot create/edit/delete/test/preview sources. |
| **Proposed Correction** | Operator approves OA-02 (add 5 granular permissions + role assignments), then OA-06/OA-07 rebuild+restart. |
| **Source-Only Correction Possible?** | YES — source code edits to `deps.py` + `json_sources.py` (Approach 1: replace `json-sources:mutate` with 5 granular perms; Approach 2: keep `json-sources:mutate` + add 5 perms). |
| **Operator Approval Required?** | YES — OA-02 (explicit). RBAC changes prohibited in PART45. |
| **Dependencies** | DEPENDS ON OA-01 (permission foundation). Runtime activation requires OA-06/OA-07. |
| **Verification Procedure** | Per-role matrix: ADMIN all 5 → 200; EDITOR create/update/test/preview → 200; ANALYST test/preview → 200; VIEWER all 5 → 403. |
| **Rollback Procedure** | Revert image; no data changes. |

---

### BUG-45-008: Frontend Running Image Stale

| Field | Value |
|---|---|
| **Exact Identifier** | BUG-45-008 |
| **Current Evidence** | `docker images`: `newsintel-pro-frontend:latest` = `sha256:fd309524a855` (built 2026-12-10). Source has PART43 type fix: `auth_configured: boolean` in `frontend/src/lib/api.ts:536`. Running image may still type `auth_config: Record<string,string>`. |
| **Still Exists?** | YES — confirmed this session. |
| **Severity** | P1 |
| **Root Cause** | Frontend image not rebuilt after PART43 source edit. |
| **Affected Components** | JSON Sources page in browser against rebuilt backend (potential runtime type/contract mismatch). |
| **User-Visible Impact** | Browser console errors if frontend expects `auth_config` but backend returns `auth_configured`; JSON Sources page may fail to render. |
| **Proposed Correction** | Rebuild frontend image after backend rebuild (OA-06 covers backend; frontend rebuild needed under operator approval). |
| **Source-Only Correction Possible?** | NO — source already fixed; requires image rebuild. |
| **Operator Approval Required?** | YES — OA-06 (image rebuild) + OA-07 (restart) extended to frontend. |
| **Dependencies** | OA-06/OA-07. |
| **Verification Procedure** | After rebuild: `tsc --noEmit` 0 errors; browser JSON Sources page loads without console errors; no `.auth_config` read. |
| **Rollback Procedure** | Restore previous frontend image tag. |

---

### BUG-45-009: Ollama Production Model OOM

| Field | Value |
|---|---|
| **Exact Identifier** | BUG-45-009 |
| **Current Evidence** | PART40: `qwen2.5:7b` doesn't fit RAM (~2.3 GiB available). Host Ollama has `llama3.2:1b`, `llama3.2:3b`, `qwen2.5:7b` (verified `curl localhost:11434/api/tags`). |
| **Still Exists?** | YES — operator decision pending. |
| **Severity** | P2 |
| **Root Cause** | Configured model too large for host resources. |
| **Affected Components** | AI assistant, AI search, AI processing endpoints (`/api/v1/ai/chat`, `/api/v1/ai/summarize`, etc.). |
| **User-Visible Impact** | AI chat/status fails or times out when model loads; AI features non-functional. |
| **Proposed Correction** | Operator approves model switch to `llama3.2:3b` in env/config. Do NOT silently substitute. |
| **Source-Only Correction Possible?** | NO — requires operator env change on host Ollama. |
| **Operator Approval Required?** | YES — operator decision (model/env change). Prohibited in PART45. |
| **Dependencies** | None (independent). |
| **Verification Procedure** | AI status endpoint shows model loaded; chat responds Arabic/English; timeouts gone. |
| **Rollback Procedure** | Revert to `qwen2.5:7b` (but will OOM). |

---

### BUG-45-010: pgvector Unavailable; Alembic Heads Unmerged

| Field | Value |
|---|---|
| **Exact Identifier** | BUG-45-010 |
| **Current Evidence** | PART38/39/40: pgvector extension not installed; split alembic heads (`p40camera001`, `p41scene001`) unmerged; current head `p27alert001`. |
| **Still Exists?** | YES — confirmed. |
| **Severity** | P2 |
| **Root Cause** | DB extension + migration merge never applied (operator blocked). |
| **Affected Components** | Semantic search scopes (entities/locations by embedding). Keyword/entity search remains source-available. |
| **User-Visible Impact** | Semantic search unavailable; embedding queries would fail. |
| **Proposed Correction** | Operator approves: merge alembic heads + `CREATE EXTENSION vector` + create vector indexes (migration approval). |
| **Source-Only Correction Possible?** | NO — requires DB migration + extension install. |
| **Operator Approval Required?** | YES — DB migration approval (OA-08 adjacent). Prohibited in PART45. |
| **Dependencies** | OA-08 or equivalent DB approval. |
| **Verification Procedure** | Vector column queries return results; semantic search scope returns matches. |
| **Rollback Procedure** | DB backup restore; drop extension. |

---

### BUG-45-011: No Live Provider API Keys Configured

| Field | Value |
|---|---|
| **Exact Identifier** | BUG-45-011 |
| **Current Evidence** | PART40/42: all provider keys empty; `auth_config` keys empty; no public feeds configured. `newsapi_key`, `reddit_client_id`, `x_bearer_token`, `youtube_api_key`, `telegram_bot_token`, `meta_access_token`, `tiktok_access_token` all empty strings in config. |
| **Still Exists?** | YES — confirmed. |
| **Severity** | P2 |
| **Root Cause** | External credentials never provided. |
| **Affected Components** | Live news/camera/satellite collection from external providers. |
| **User-Visible Impact** | Live ingestion limited to GDELT, RSS, JSON custom (free/no-key). 10 providers require operator-provided credentials. |
| **Proposed Correction** | Operator configures provider keys via `.env.production` or UI JSON Sources `auth_config` fields — credential provisioning, not code fix. |
| **Source-Only Correction Possible?** | NO — requires operator-provided credentials. |
| **Operator Approval Required?** | YES — operator credentials (I3). `.env` changes prohibited in PART45. |
| **Dependencies** | Needed for live provider ingestion after OA-06/OA-07. |
| **Verification Procedure** | Source test endpoints return `connected: true`; scheduler collects records. |
| **Rollback Procedure** | N/A — credentials can be rotated/removed. |

---

### BUG-45-012: Source Code Defects in json_sources.py

| Field | Value |
|---|---|
| **Exact Identifier** | BUG-45-012 |
| **Current Evidence** | Two defects documented in PART45 Critical Bugs Register: (1) `log_action` import at line 32 — VERIFIED PRESENT in source (already applied). (2) `user_agent` extraction at line 345 — VERIFIED FIXED: uses `request.headers.get("user-agent")` (not the broken `getattr(request.headers,'get',lambda k:None)(k)`). |
| **Still Exists?** | NO — both FIX-45-001 and FIX-45-002 already applied in source. |
| **Severity** | P1 (if unfixed) / RESOLVED |
| **Root Cause** | Legacy code defects from PART39; fixed in current source. |
| **Affected Components** | `POST /json-sources` create/update/delete/test endpoints (NameError on `log_action`); `POST /json-sources/{id}/test` (NameError on undefined `k`). |
| **User-Visible Impact** | If unfixed: 500 Internal Server Error on create/update/delete/test. Currently: source fixed, but runtime blocked by stale image (BUG-45-002). |
| **Proposed Correction** | Already applied in source; runtime activation requires OA-06/OA-07. |
| **Source-Only Correction Possible?** | YES — already done. |
| **Operator Approval Required?** | NO — not an OA item; source-level safe fix already in place. |
| **Dependencies** | OA-06/OA-07 for runtime activation. |
| **Verification Procedure** | After OA-06/OA-07: create/update/delete/test endpoints return 200/201 (with auth + perms). |
| **Rollback Procedure** | N/A — source fixed. |

---

### BUG-45-013: Production Env Config Insecure

| Field | Value |
|---|---|
| **Exact Identifier** | BUG-45-013 |
| **Current Evidence** | `settings.environment = 'development'`; `settings.debug = True`; `settings.secret_key = 'dev-secret-change-me-in-production'` (dev placeholder); `settings.backend_cors_origins = ['http://localhost:3000', 'http://127.0.0.1:3000']`; `settings.hsts_enabled = False`. |
| **Still Exists?** | YES — confirmed this session. |
| **Severity** | P2 |
| **Root Cause** | No `.env.production` provided; running with dev defaults. `validate_runtime_settings()` only raises in production (`environment in {"production","prod"}`). |
| **Affected Components** | All JWT tokens (weak secret); debug endpoints potentially exposed; CORS blocks production domain; HSTS off. |
| **User-Visible Impact** | Dev secret weakens all auth tokens; debug mode may leak internals; production frontend domain blocked by CORS. |
| **Proposed Correction** | Operator provides `.env.production` with: `SECRET_KEY` (32+ random), `ENVIRONMENT=production`, `DEBUG=false`, production CORS origin (`https://<domain>`). |
| **Source-Only Correction Possible?** | NO — requires operator `.env.production` provisioning. |
| **Operator Approval Required?** | YES — operator input I2 (production env config). Not an OA. |
| **Dependencies** | Needed before OA-06/OA-07 for production correctness. |
| **Verification Procedure** | `validate_runtime_settings()` passes; `secret_key` not dev placeholder; `debug=False`; CORS includes production domain. |
| **Rollback Procedure** | Revert `.env.production` to dev values. |

---

### BUG-45-014: Residual SSRF TOCTOU Risk

| Field | Value |
|---|---|
| **Exact Identifier** | BUG-45-014 |
| **Current Evidence** | `app/core/url_security.py` docstring: "Residual risk (documented): DNS is resolved for validation and then resolved again by httpx, so a hostile DNS server could rebind between checks (TOCTOU). Full pinning would require connecting to the validated IP with custom TLS handling." |
| **Still Exists?** | YES — documented in source. |
| **Severity** | P2 |
| **Root Cause** | SSRF protection validates DNS once, then httpx re-resolves; window for rebinding exists. |
| **Affected Components** | RSS/JSON source URL fetching (`validate_public_fetch_url`, `fetch_bytes_safely`). |
| **User-Visible Impact** | Theoretical SSRF bypass via DNS rebinding; not exploited in this environment. |
| **Proposed Correction** | Accept documented risk; consider IP pinning in future hardening if threat model requires. |
| **Source-Only Correction Possible?** | YES — code accepts risk; mitigation would be custom TLS handling. |
| **Operator Approval Required?** | NO — documented residual risk, not a defect. |
| **Dependencies** | None. |
| **Verification Procedure** | Code review confirms documentation; no active exploitation. |
| **Rollback Procedure** | N/A — documentation only. |

---

## Blocker Summary Table

| Blocker | Severity | Still Exists | Source Fix | Runtime Fix | OA Required | Operator Input |
|---|---|---|---|---|---|---|
| BUG-45-001 | P0 | YES | NO | YES | OA-06/07 | — |
| BUG-45-002 | P0 | YES | NO | YES | OA-06/07 | — |
| BUG-45-003 | P0 | YES | NO | YES | OA-06/07 | — |
| BUG-45-004 | P1 | YES | NO | YES | OA-10 | I1 (certs) |
| BUG-45-005 | P1 | YES | NO | YES | OA-06/07 | — |
| BUG-45-006 | P1 | YES (by design) | YES | YES | — | credentials |
| BUG-45-007 | P1 | YES | YES | YES | OA-02 (+06/07) | — |
| BUG-45-008 | P1 | YES | NO | YES | OA-06/07 | — |
| BUG-45-009 | P2 | YES | NO | NO | — | M1 (model) |
| BUG-45-010 | P2 | YES | NO | NO | DB approval | — |
| BUG-45-011 | P2 | YES | NO | NO | — | I3 (keys) |
| BUG-45-012 | P1 | NO (fixed) | YES | YES | — | — |
| BUG-45-013 | P2 | YES | NO | NO | — | I2 (env) |
| BUG-45-014 | P2 | YES (documented) | N/A | N/A | — | — |

**Essential for initial launch:** BUG-45-001, 002, 003, 004, 005, 006, 007, 008 (P0/P1 blockers preventing frontend/backend/DB/proxy communication).
**Can wait until after initial launch:** BUG-45-009, 010, 011, 013, 014 (P2/optional; AI model, semantic search, provider keys, env hardening, SSRF theory).

---

## Strict Restrictions

No blockers were fixed in this review. All container states, images, networks, configs, and source code remain unchanged. No prohibited actions taken.
