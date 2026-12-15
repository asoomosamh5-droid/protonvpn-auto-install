# ABBAD INTEL — PART45: Critical Bugs Register

## 1. Priority Classification

- **P0** — Platform unavailable or critical security defect.
- **P1** — Core application functionality broken.
- **P2** — Important subsystem incomplete.
- **P3** — Enhancement or non-blocking issue.

Fields per finding: Severity, Evidence, Reproduction, Root cause, Affected component, Safe fix, Required approval, Verification result.

---

## 2. Register

### BUG-45-001 | P0 — Frontend/backend Docker network mismatch

| Field | Value |
|---|---|
| Severity | P0 |
| Status | OPEN (not fixed) |
| Evidence | `docker network inspect`: frontend on `newsintel-pro_newsintel_net` (172.21.0.2), backend on `newsintel_edge` (172.19.0.2). `docker exec newsintel_frontend ping newsintel_backend` → `bad address`. Frontend `/api/v1/health` via :3000 proxy → 500 Internal Server Error. |
| Reproduction | `curl http://localhost:3000/api/v1/health` → 500; `docker exec newsintel_frontend ping -c1 newsintel_backend` → fail. |
| Root cause | Two compose projects/containers started from different project contexts: dev project `newsintel-pro` (frontend) and prod project `newsintel` (backend). They use different network names (`newsintel-pro_newsintel_net` vs `newsintel_edge`/`newsintel_data`). |
| Affected | Frontend↔backend API calls; all browser pages that load API data. |
| Safe fix | Run all services from ONE compose project so they share a network (e.g., `docker compose -p newsintel -f docker-compose.yml -f docker-compose.prod.yml up -d` after operator approval) OR attach frontend container to backend network. In dev mode (no prod override) both services are on `newsintel_net` shared network. |
| Required approval | OA-06/OA-07 deployment approval (container restart/recreate). Cannot fix without restarting/recreating containers — PROHIBITED in PART45. |
| Verification | After operator-approved unified startup: frontend `/api/*` proxy succeeds; container-internal ping by service name succeeds. |

---

### BUG-45-002 | P0 — Production backend image stale (lacks PART38–44 source fixes)

| Field | Value |
|---|---|
| Severity | P0 |
| Status | OPEN (not fixed) |
| Evidence | Running image `newsintel-backend:latest` = `sha256:461e39680a5d` (built 2026-12-10). Source contains PART38 json connector, PART39 fixes (json.py, `_persist_camera_item`, `[*]` wildcard, metadata preservation, `provider_camera_id`, `last_seen_at` removal), PART43 redaction (`auth_config` removed, `auth_configured` present), enum validation. Backend log warning: "No connector registered for source type 'json'" proves json connector absent in running image. |
| Reproduction | `docker logs newsintel_backend` shows connector-missing warning; image hash mismatch vs source state documented PART44. |
| Root cause | Image never rebuilt after source edits; containers still running old image. |
| Affected | Backend: JSON connector, secret redaction contract, enum validation, camera/satellite persistence fixes, PART39 E2E fixes — ALL ABSENT in running backend. |
| Safe fix | Rebuild backend image from current source (OA-06), restart container (OA-07). |
| Required approval | OA-06 + OA-07 (operator). Image rebuild/restart prohibited in PART45. |
| Verification | After rebuild: warning gone; `GET /api/v1/json-sources` (authenticated) returns no `auth_config`, contains `auth_configured`; enum validation rejects invalid method/auth_type (401/422 path); PART43 13/13 tests pass against candidate. |

---

### BUG-45-003 | P0 — JSON Sources connector not registered in running backend (json ingestion broken)

| Field | Value |
|---|---|
| Severity | P0 |
| Status | OPEN |
| Evidence | Backend log: `scheduled collection failed: No connector registered for source type 'json'. Available: [...]` (no 'json' in list). Source HAS `app/connectors/json.py` and registers it (PART38). |
| Reproduction | Inspect backend logs; try scheduled json collection. |
| Root cause | Running image predates PART38 json connector (same as BUG-45-002). |
| Affected | All JSON-type sources (news/camera/satellite ingestion via JSON). |
| Safe fix | Rebuild image (OA-06) + restart (OA-07). |
| Required approval | OA-06/OA-07. |
| Verification | After rebuild: 'json' appears in ConnectorRegistry; scheduler warning gone; test_json_endpoint works. |

---

### BUG-45-004 | P1 — Nginx exited (missing TLS certificates)

| Field | Value |
|---|---|
| Severity | P1 |
| Status | OPEN |
| Evidence | `docker ps -a`: `newsintel_nginx` Exited (127) 43 hours ago. `infrastructure/nginx.production.conf` references `/etc/nginx/tls/fullchain.pem` + `/etc/nginx/tls/privkey.pem` (mounted from `./certs`). No certs present. |
| Reproduction | `docker logs newsintel_nginx` (no config error detailed; container exited; config requires certs). |
| Root cause | Production TLS material not provisioned; nginx service cannot start with `listen 443 ssl` without certs. |
| Affected | All edge routing (HTTPS, `/api/` proxy, `/ws/`, frontend proxy). Port 8080/8443 loopback unreachable. |
| Safe fix | Operator provides real certs into `./certs/` and validates `nginx -t`, then starts nginx. Alternatively dev-mode (non-prod compose has no nginx) is acceptable for local use. |
| Required approval | OA-10 (Nginx changes) + container start approval. Nginx config modification prohibited in PART45. |
| Verification | `docker ps` shows nginx Up; `curl -k https://localhost:8443/api/v1/health` → 200. |

---

### BUG-45-005 | P1 — Backend/DB/Redis ports not host-published (dev vs prod compose mismatch)

| Field | Value |
|---|---|
| Severity | P1 |
| Status | OPEN |
| Evidence | `curl http://localhost:8000/api/v1/health` from host → connection refused. `docker inspect newsintel_backend` Ports: `{"8000/tcp":null}` (no host binding). Prod compose maps `127.0.0.1:8000:8000`; running backend was started without that override (different project). DB on 5433 (dev) / unpublished (prod override); host `5432` refused. |
| Reproduction | Host curl to :8000/:5432/:6379 refused. |
| Root cause | Mixed compose projects (see BUG-45-001). |
| Affected | Host tooling, debugging, browser direct API access (dev mode), external checks. |
| Safe fix | Unified compose startup with intended overrides (operator-approved). |
| Required approval | OA-06/OA-07 deployment. Compose changes prohibited in PART45. |
| Verification | `curl http://127.0.0.1:8000/api/v1/health` (if published) → 200 data; `ss -ltn` shows listeners. |

---

### BUG-45-006 | P1 — AuthGate requires token on ALL /api/v1 routes (frontend must send Bearer; unverified end-to-end)

| Field | Value |
|---|---|
| Severity | P1 |
| Status | OPEN (verify after login flow fixed) |
| Evidence | `main.py:82-194` AuthGateMiddleware: every `/api/v1/*` except health/login/register/refresh/password-reset requires valid Bearer access token for active approved account. Confirmed: unauthenticated json-sources → 401. Frontend proxy 500 is network-level (BUG-45-001), but even after network fix, browser calls without token → 401. |
| Reproduction | Container-exec unauthenticated GET → 401 (Python urllib). |
| Root cause | Part 22 login-first gate by design. Not a code bug, but a functional requirement: frontend login flow + token storage/attachment must work. |
| Affected | Every frontend page that loads API data. |
| Safe fix | Verify login page works, token stored and attached as `Authorization: Bearer …` on all `/api/*` calls; handle 401 → redirect to login. Source-level check of `frontend/src/lib/api.ts` fetch interceptor recommended (PART45 source fix candidate if missing). |
| Required approval | None for source verification/fix (frontend token handling). Login credentials needed for runtime test (operator). |
| Verification | Login with real credentials → dashboard data loads; API calls carry token; expired token → 401 → redirect. |

---

### BUG-45-007 | P1 — RBAC: all JSON Source mutations return 403 for all roles (including ADMIN)

| Field | Value |
|---|---|
| Severity | P1 |
| Status | OPEN — blocked on OA-01/OA-02 (do NOT fix in PART45) |
| Evidence | `deps.py:80-96` ROLE_PERMISSIONS has no `json-sources:*`; endpoints require `json-sources:mutate`/`json-sources:test`/`json-sources:preview` (json_sources.py). Documented PART41–44. |
| Reproduction | Authenticated POST /api/v1/json-sources as ADMIN → 403 (source inspection; runtime test needs token + network). |
| Root cause | Granular permissions never granted (OA-01/OA-02 pending). |
| Affected | JSON Sources UI create/edit/delete/test/preview — non-functional for everyone. |
| Safe fix | Operator approves OA-01 + OA-02 (add permissions to ROLE_PERMISSIONS, assign least-privilege roles), then OA-06/OA-07 rebuild+restart. |
| Required approval | OA-01, OA-02 (explicit). RBAC changes prohibited in PART45. |
| Verification | Per-role matrix test (PART44 verifier): ADMIN all 200; ANALYST test/preview only; VIEWER all 403. |

---

### BUG-45-008 | P1 — Frontend running image stale (PART43 type fix absent)

| Field | Value |
|---|---|
| Severity | P1 |
| Status | OPEN |
| Evidence | Running frontend image `sha256:fd309524a855` predates PART43 frontend type fix (`auth_configured: boolean` in `frontend/src/lib/api.ts:536`). Source is correct; running image may still type `auth_config: Record<string,string>` and fail at runtime against redacted backend (once backend rebuilt). |
| Reproduction | Source inspection vs image hash (PART44 drift report). |
| Root cause | Frontend image not rebuilt after source edit. |
| Affected | JSON Sources page in browser against rebuilt backend (potential runtime type/contract mismatch). |
| Safe fix | Rebuild frontend image after backend rebuild (OA-06 covers backend; frontend rebuild needed too under operator approval). |
| Required approval | OA-06 (image rebuild) + OA-07 (restart) extended to frontend. |
| Verification | After rebuild: `tsc --noEmit` 0 errors (source already); browser JSON Sources page loads without console errors; no `.auth_config` read. |

---

### BUG-45-009 | P2 — Ollama production model OOM (qwen2.5:7b does not fit)

| Field | Value |
|---|---|
| Severity | P2 |
| Status | OPEN — blocked on operator model decision |
| Evidence | PART40: `qwen2.5:7b` doesn't fit RAM (~2.3 GiB available); recommended `llama3.2:3b`. Host Ollama has qwen2.5:7b AND llama3.2:3b available (verified PART45). Configured model in prod not inspected (no secrets). Backend-to-Ollama connectivity NOT VERIFIED. |
| Reproduction | AI chat/status fails or times out when model loads (not runtime-tested PART45). |
| Root cause | Configured model too large for host resources. |
| Affected | AI assistant, AI search, AI processing endpoints. |
| Safe fix | Operator approves model switch to `llama3.2:3b` (present on host, 2.0 GB) in env/config. Do NOT silently substitute. |
| Required approval | Operator (Ollama model/env change). Prohibited in PART45. |
| Verification | AI status endpoint shows model loaded; chat responds Arabic/English; timeouts gone. |

---

### BUG-45-010 | P2 — pgvector unavailable (semantic search NOT operational)

| Field | Value |
|---|---|
| Severity | P2 |
| Status | OPEN |
| Evidence | PART38/39/40: pgvector extension not installed; split alembic heads (`p40camera001`, `p41scene001`) unmerged; current `p27alert001`. |
| Reproduction | `CREATE EXTENSION vector` not present; embedding queries would fail. |
| Root cause | DB extension + migration merge never applied (operator blocked). |
| Affected | Semantic search scopes (entities/locations by embedding). Keyword/entity search remains source-available. |
| Safe fix | Operator approves: merge alembic heads + `CREATE EXTENSION vector` + create vector indexes (migration approval). |
| Required approval | DB migration approval (OA-08 adjacent; P42-1/P42-3). Prohibited in PART45. |
| Verification | Vector column queries return results; semantic search scope returns matches. |

---

### BUG-45-011 | P2 — No live provider keys configured

| Field | Value |
|---|---|
| Severity | P2 |
| Status | OPEN |
| Evidence | PART40/42: all provider keys empty; `auth_config` keys empty; no public feeds configured. NewsAPI connector readiness NOT VERIFIED. |
| Root cause | External credentials never provided. |
| Affected | Live news/camera/satellite collection from external providers. |
| Safe fix | Operator configures provider keys via `.env.production`/UI (JSON Sources) — credential provisioning, not code fix. |
| Required approval | Operator credentials. `.env` changes prohibited in PART45. |
| Verification | Source test endpoints return connected=true; scheduler collects records. |

---

### BUG-45-012 | P3 — Source code issues found in json_sources.py (not OA-covered; fixable)

| Field | Evidence | Notes |
|---|---|---|
| `create_json_source` imports `log_action`? Lines 221/301/322/342 call `log_action(...)` but file header (imports) does not import it — check: `from app.services.audit import log_action` missing at top? In `require_permission` deps.py it imports locally. In json_sources.py, `log_action` is used without import → NameError at runtime on create/update/delete/test. | `json_sources.py` uses `log_action` at lines 221, 301, 322, 342; no top-level import visible in lines 10-31. PART39 fixed other bugs but this may remain. | P1 if reachable (create/update paths). Verify by static import check in Phase E; fix by adding import (source-level, safe, not OA-covered). Must verify before claiming fixed. |
| `test_json_source` line 345: `getattr(request.headers,'get',lambda k:None)(k)` — `k` undefined → NameError. | Line 345: `user_agent=getattr(request.headers, 'get', lambda k: None)(k) or {}` — `k` not defined. | P1 (test endpoint crashes). Fix: `request.headers.get("user-agent")`. Source-level safe fix (not OA-covered: OA-02 covers permissions, not this bug). |

These two are CANDIDATE source fixes for Phase C — must verify exact lines, apply minimal fix, add regression test, run tests. Do NOT modify RBAC/enum/redaction (OA-covered/SA-done) behavior.</think><tool_call>bash<arg_key>command</arg_key><arg_value>true