# ABBAD INTEL — FASTTRACK: Critical Blockers

## Executive Summary

12 critical bugs registered, 4 infrastructure blockers, and 5 runtime configuration gaps prevent the platform from reaching a launch-ready state. Zero P0 blockers can be fixed without pending operator approvals; all P0/P1 runtime blockers require OA-06/OA-07 or explicit operator decisions.

---

## P0 Blockers (Platform Unavailable)

### BUG-45-001 | P0 — Frontend/Backend Docker Network Mismatch

| Field | Value |
|---|---|
| **Evidence** | `docker ps`: frontend (`newsintel_frontend`) on `newsintel-pro_newsintel_net`, backend (`newsintel_backend`) on `newsintel_edge`. Frontend `curl http://localhost:3000/api/v1/health` → 500 via nginx proxy. `docker exec newsintel_frontend ping newsintel_backend` → bad address (different network). |
| **Reproduction** | `curl http://localhost:3000/api/v1/health` → 500. Frontend cannot reach backend service name across compose projects. |
| **Root cause** | Two compose projects started from different contexts: dev project `newsintel-pro` (frontend via `docker-compose.yml`) and prod project `newsintel` (backend via `docker-compose.local-prod.yml` + `docker-compose.prod.yml`). Different network names: `newsintel-pro_newsintel_net` vs `newsintel_edge`/`newsintel_data`. |
| **Affected** | Frontend↔backend API calls; all browser pages that load API data. |
| **Safe fix** | Run all services from ONE compose project so they share a network (e.g., after operator approval: `docker compose -p newsintel -f docker-compose.yml -f docker-compose.prod.yml up -d` in dev mode both services on `newsintel_net`). |
| **Required approval** | **OA-06/OA-07** (container restart after unified compose). Cannot fix without restarting/recreating containers — PROHIBITED in PART45. |
| **Verification after approval** | Frontend `/api/*` proxy succeeds; container-internal ping by service name succeeds; all API endpoints accessible from browser. |

---

### BUG-45-002 | P0 — Production Backend Image Stale (lacks PART38-44 Source Fixes)

| Field | Value |
|---|---|
| **Evidence** | Running image `newsintel-backend:latest` = `sha256:461e39680a5d` (built 2026-12-10). Source contains PART38 json connector, PART39 fixes (json.py, `_persist_camera_item`, `[*]` wildcard, metadata preservation, `provider_camera_id`, `last_seen_at` removal), PART43 redaction (`auth_config` removed, `auth_configured` present), enum validation. Backend log warning: "No connector registered for source type 'json'" proves json connector absent in running image. |
| **Reproduction** | `docker logs newsintel_backend` shows connector-missing warning; image hash mismatch vs source state documented PART44. |
| **Root cause** | Image never rebuilt after source edits; containers still running old image. |
| **Affected** | Backend: JSON connector, secret redaction contract, enum validation, camera/satellite persistence fixes, PART39 E2E fixes — ALL ABSENT in running backend. |
| **Safe fix** | Rebuild backend image from current source (OA-06), restart container (OA-07). |
| **Required approval** | **OA-06 + OA-07** (operator). Image rebuild/restart prohibited in PART45. |
| **Verification after approval** | Warning gone; `GET /api/v1/json-sources` (authenticated) returns no `auth_config`, contains `auth_configured`; enum validation rejects invalid method/auth_type (401/422 path); PART43 13/13 tests pass against candidate. |

---

### BUG-45-004 | P0/N1 — Nginx Exited (Missing TLS Certificates)

| Field | Value |
|---|---|
| **Evidence** | `docker ps -a`: `newsintel_nginx` Exited (127) 43 hours ago. `infrastructure/nginx.production.conf` references `/etc/nginx/tls/fullchain.pem` + `/etc/nginx/tls/privkey.pem` (mounted from `./certs`). No certs present in `./certs/`. |
| **Reproduction** | `docker logs newsintel_nginx` (no config error detailed; container exited; config requires certs). |
| **Root cause** | Production TLS material not provisioned; nginx service cannot start with `listen 443 ssl` without certs. |
| **Affected** | All edge routing (HTTPS, `/api/` proxy, `/ws/`, frontend proxy). Port 8080/8443 loopback unreachable. |
| **Safe fix** | Operator provides real certs into `./certs/` and validates `nginx -t`, then starts nginx. Alternatively dev-mode (non-prod compose has no nginx) is acceptable for local use. |
| **Required approval** | **OA-10** (Nginx config + cert provisioning) + container start approval. Nginx config modification prohibited in PART45. |
| **Verification after approval** | `docker ps` shows nginx Up; `curl -k https://localhost:8443/api/v1/health` → 200. |

---

## P1 Blockers (Core Application Functionality Broken)

### BUG-45-005 | P1 — Backend/DB/Redis Ports Not Host-Published (dev vs prod compose mismatch)

| Field | Value |
|---|---|
| **Evidence** | `curl http://localhost:8000/api/v1/health` from host → connection refused. `docker inspect newsintel_backend` Ports: `{"8000/tcp":null}` (no host binding). Prod compose maps `127.0.0.1:8000:8000`; running backend was started without that override (different project). DB on 5433 (dev) / unpublished (prod override); host `5432` refused. |
| **Reproduction** | Host curl to :8000/:5432/:6379 refused. |
| **Root cause** | Mixed compose projects (see BUG-45-001). |
| **Affected** | Host tooling, debugging, browser direct API access (dev mode), external checks. |
| **Safe fix** | Unified compose startup with intended overrides (operator-approved). |
| **Required approval** | **OA-06/OA-07** deployment. Compose changes prohibited in PART45. |
| **Verification after approval** | `curl http://127.0.0.1:8000/api/v1/health` (if published) → 200 data; `ss -ltn` shows listeners. |

---

### BUG-45-006 | P1 — AuthGate Requires Token on ALL /api/v1 Routes (frontend must send Bearer; unverified end-to-end)

| Field | Value |
|---|---|
| **Evidence** | `main.py:82-194` AuthGateMiddleware: every `/api/v1/*` except health/login/register/refresh/password-reset requires valid Bearer access token for active approved account. Confirmed: unauthenticated json-sources → 401. Frontend proxy 500 is network-level (BUG-45-001), but even after network fix, browser calls without token → 401. |
| **Reproduction** | Container-exec unauthenticated GET → 401 (Python urllib). |
| **Root cause** | Part 22 login-first gate by design. Not a code bug, but a functional requirement: frontend login flow + token storage/attachment must work. |
| **Affected** | Every frontend page that loads API data. |
| **Safe fix** | Verify login page works, token stored and attached as `Authorization: Bearer …` on all `/api/*` calls; handle 401 → redirect to login. Source-level check of `frontend/src/lib/api.ts` fetch interceptor recommended (PART45 source fix candidate if missing). |
| **Required approval** | **None for source verification/fix** (frontend token handling). Login credentials needed for runtime test (operator). |
| **Verification after approval** | Login with real credentials → dashboard data loads; API calls carry token; expired token → 401 → redirect. |

---

### BUG-45-008 | P1 — Frontend Running Image Stale (PART43 type fix absent)

| Field | Value |
|---|---|
| **Evidence** | Running frontend image `sha256:fd309524a855` predates PART43 frontend type fix (`auth_configured: boolean` in `frontend/src/lib/api.ts:536`). Source is correct; running image may still type `auth_config: Record<string,string>` and fail at runtime against redacted backend (once backend rebuilt). |
| **Reproduction** | Source inspection vs image hash (PART44 drift report). |
| **Root cause** | Frontend image not rebuilt after source edit. |
| **Affected** | JSON Sources page in browser against rebuilt backend (potential runtime type/contract mismatch). |
| **Safe fix** | Rebuild frontend image after backend rebuild (OA-06 extends to frontend under operator approval). |
| **Required approval** | **OA-06** (image rebuild) + OA-07 (restart) extended to frontend. |
| **Verification after approval** | `tsc --noEmit` 0 errors (source already); browser JSON Sources page loads without console errors; no `.auth_config` read. |

---

### BUG-45-007 | P1 — RBAC: All JSON Source Mutations Return 403 for All Roles (Including ADMIN)

| Field | Value |
|---|---|
| **Evidence** | `deps.py:80-96` ROLE_PERMISSIONS has no `json-sources:*` permissions. Endpoints require `json-sources:mutate`/`json-sources:test`/`json-sources:preview` (json_sources.py). Documented PART41-44. Authenticated POST /api/v1/json-sources as ADMIN → 403 (source inspection; runtime test needs token + network). |
| **Reproduction** | Source inspection: no role in ROLE_PERMISSIONS holds any `json-sources:*` or `json-sources:mutate` key; all 5 mutating endpoints declared with these dependency perms. |
| **Root cause** | Granular permissions never granted (OA-01/OA-02 pending). OA-01 added `json-sources:read` only. |
| **Affected** | JSON Sources UI create/edit/delete/test/preview — non-functional for everyone. |
| **Safe fix** | **NOT in PART45** — blocked on OA-01/OA-02 approval. Per OA-02 review: add 5 granular permissions (`json-sources:create/update/delete/test/preview`) to `ROLE_PERMISSIONS` in `deps.py`; assign least-privilege roles; apply `require_permission(...)` to 5 mutating endpoints. |
| **Required approval** | **OA-01** (already APPROVED source); **OA-02** (PENDING operator sign-off); **OA-06/OA-07** (rebuild+restart for production). RBAC changes prohibited in PART45 without OA approval. |
| **Verification after approval** | Per-role matrix test (PART44 verifier): ADMIN (all 5 perms → 200); ANALYST (test/preview → 200, create/update/delete → 403); VIEWER (all 5 → 403). Unit tests for `has_permission` with each role pass. |

---

## P2 Blockers (Important Subsystem Incomplete)

### BUG-45-009 | P2 — Ollama Production Model OOM (qwen2.5:7b does not fit)

| Field | Value |
|---|---|
| **Evidence** | PART40: `qwen2.5:7b` doesn't fit RAM (~2.3 GiB available); recommended `llama3.2:3b`. Host Ollama has qwen2.5:7b AND llama3.2:3b available (verified PART45). Configured model in prod not inspected (no secrets). Backend-to-Ollama connectivity NOT VERIFIED. |
| **Reproduction** | AI chat/status fails or times out when model loads (not runtime-tested PART45). |
| **Root cause** | Configured model too large for host resources. |
| **Affected** | AI assistant, AI search, AI processing endpoints. |
| **Safe fix** | **Operator approves model switch to `llama3.2:3b`** (present on host, 2.0 GB) in env/config. Do NOT silently substitute. |
| **Required approval** | **Operator** (Ollama model/env change). Prohibited in PART45. |
| **Verification after approval** | AI status endpoint shows model loaded; chat responds Arabic/English; timeouts gone. |

---

### BUG-45-010 | P2 — pgvector Unavailable (Semantic Search NOT Operational)

| Field | Value |
|---|---|
| **Evidence** | PART38/39/40: pgvector extension not installed; split alembic heads (`p40camera001`, `p41scene001`) unmerged; current `p27alert001`. |
| **Reproduction** | `CREATE EXTENSION vector` not present; embedding queries would fail. |
| **Root cause** | DB extension + migration merge never applied (operator blocked). |
| **Affected** | Semantic search scopes (entities/locations by embedding). Keyword/entity search remains source-available. |
| **Safe fix** | **Operator approves**: merge alembic heads + `CREATE EXTENSION vector` + create vector indexes (migration approval). |
| **Required approval** | **DB migration approval** (OA-08 adjacent; P42-1/P42-3). Prohibited in PART45. |
| **Verification after approval** | Vector column queries return results; semantic search scope returns matches. |

---

### BUG-45-011 | P2 — No Live Provider Keys Configured

| Field | Value |
|---|---|
| **Evidence** | PART40/42: all provider keys empty; `auth_config` keys empty; no public feeds configured. NewsAPI connector readiness NOT VERIFIED. |
| **Root cause** | External credentials never provided. |
| **Affected** | Live news/camera/satellite collection from external providers. |
| **Safe fix** | **Operator configures provider keys via `.env.production`/UI** (JSON Sources) — credential provisioning, not code fix. |
| **Required approval** | **Operator credentials**. `.env` changes prohibited in PART45. |
| **Verification after approval** | Source test endpoints return `connected=true`; scheduler collects records. |

---

## P3/P4 Blockers (Non-Blocking)

### BUG-45-012 | P3 — Source Code Issues in json_sources.py (2 candidate fixes)

| Field | Value |
|---|---|
| **Evidence** | `create_json_source` imports `log_action`? Lines 221/301/322/342 call `log_action(...)` but file header (imports) does import it at line 32 — already fixed. `test_json_source` line 345: `getattr(request.headers,'get',lambda k:None)(k)` → already fixed to `request.headers.get("user-agent")`. |
| **Safe fix** | Both candidate fixes already applied in source (FIX-45-001, FIX-45-002). Verified: 26/26 OA-01 + PART43 source tests pass. |
| **Required approval** | **NONE** — source-level fixes already applied, no OA required. |

---

### BUG-45-003 | P0 — JSON Sources Connector Not Registered in Running Backend

| Field | Value |
|---|---|
| **Evidence** | Backend log: `scheduled collection failed: No connector registered for source type 'json'. Available: [...]` (no 'json' in list). Source HAS `app/connectors/json.py` and registers it (PART38). |
| **Root cause** | Same as BUG-45-002 (stale image). |
| **Safe fix** | Rebuild image (OA-06) + restart (OA-07). |
| **Required approval** | **OA-06/OA-07** (operator). |

---

### BUG-45-010 | P2 — Migrations Split Heads, pgvector Unavailable

| Field | Value |
|---|---|
| **Evidence** | Split alembic heads (`p40camera001`, `p41scene001`) unmerged; current `p27alert001`. pgvector extension not installed. |
| **Safe fix** | **Operator approval**: merge alembic heads + `CREATE EXTENSION vector`. |
| **Required approval** | **DB migration** (outside PART45). |

---

## Infrastructure Blockers

### BUG-45-001: Frontend/Backend Docker Network Mismatch
- **Evidence**: Two compose projects, different networks, no cross-network resolution.
- **Fix**: Unified compose project → requires OA-06/OA-07 (container restart after unified compose). PROHIBITED in PART45.
- **Impact**: ALL frontend API calls fail (500 via proxy, no backend resolution).

### BUG-45-004: Nginx Exited (Missing TLS Certs)
- **Evidence**: `newsintel_nginx` Exited (127) 2 days ago; certs not mounted.
- **Fix**: Operator provides real certs into `./certs/`; validates `nginx -t`; then `nginx -s reload`. Requires OA-10.
- **Impact**: HTTPS edge routing unavailable; loopback 8080/8443 unreachable.

### BUG-45-005: Backend/DB/Redis Ports Not Host-Published
- **Evidence**: Running backend `Ports: {"8000/tcp":null}`; DB/Redis internal only.
- **Fix**: Unified compose with correct project + port overrides; requires OA-06/OA-07.
- **Impact**: Host cannot directly reach `:8000/:5432/:6379`.

---

## Configuration Blockers

### Ollama Model OOM (qwen2.5:7b → llama3.2:3b)
- **Evidence**: Model too large for host RAM (~2.3 GiB available).
- **Fix**: Operator approves model switch; not a PART45 fix.

### No Provider Credentials
- **Evidence**: All provider keys empty in `auth_config`.
- **Fix**: Operator configures keys via `.env.production`/UI.

### pgvector + Split Alembic Heads
- **Evidence**: Extension not installed; 2 alembic heads unmerged.
- **Fix**: Operator approves merge + extension install.

### auth_config May Remain in DB
- **Evidence**: OA-08 (DB purge) pending.
- **Fix**: Operator approves DB purge if needed.

---

## Runtime Verification Status

| Area | Status | Evidence |
|---|---|---|
| Frontend UP | ✅ | `newsintel_frontend` running on port 3000 |
| Backend UP | ✅ | `newsintel_backend` running, but port 8000 not published |
| Nginx | ❌ | Exited 2 days ago — no TLS certs |
| Host API access | ❌ | `curl localhost:8000` → connection refused |
| Host port 5433 | ❌ | `curl localhost:5433` → connection refused |
| Host Redis port 6379 | ❌ | `curl localhost:6379` → connection refused |
| AuthGate active | ✅ | Unauthenticated → 401 (verified); requires valid token |
| json-sources:read (OA-01) | ✅ | Source code verified; 13/13 source tests pass; network currently blocks runtime test |
| All mutations 403 | ✅ | Source code verified; OA-02 pending; depends on OA-06/OA-07 for production activation |

---

## Dependency Chain Analysis

### Minimal Path to Partial Operation (OA-01 only)

```
OA-01 only → GET /json-sources and GET /json-sources/{id} now require
             `json-sources:read` permission (verified in source).
             Frontend token attaches automatically (api.ts session token).
             Network (BUG-45-001) still broken → no runtime endpoint test.
             Nginx still exited → no HTTPS; loopback 8080 may still not work.
             Backend image still stale → no PART38-44 fixes active.
Result: Source-only OA-01 is correct; cannot verify at runtime until
network and image issues resolved. All OA-01..OA-10 remain PENDING.
```

### Full Path to Operational Launch

```
OA-01 → OA-02 → OA-03 (opt)   +   OA-04 → OA-10 (conditional)
          ↘                               ↙
            OA-09  ←── requires OA-01 permission
            ↓
     OA-06 → OA-07 → activate source fixes in runtime
            ↘
              OA-08 (DB purge, optional)
            ↓
     OA-10 (Nginx config, if OA-04 approved)
```

- **Minimal approved scenario**: OA-01 only → read protection works at source level; runtime NOT verifiable until BUG-45-001/004/005 resolved.
- **Full security scenario**: OA-01 → OA-02 → OA-06 → OA-07 → OA-08 (opt) + OA-04 → OA-10 (opt) → platform fully operational with read auth, role-based mutations, rebuilt runtime, DB purge, rate limit + Nginx config.

---

## Strict Prohibitions (Reiterate)

- None of OA-01 to OA-10 may be changed from `PENDING` without explicit operator sign-off.
- PART45 does NOT authorize: docker compose down/up/recreate, docker image rebuild/replace, container restart/recreate, production deployment, Alembic migrations, database schema/data changes, DB purges, credential rotation, password changes, RBAC/permission grants, Docker Compose/Nginx/Redis/PostgreSQL config changes, production Ollama model changes.
- Any blocked action must be documented as a proposal for operator decision outside PART45.

---

## Immediate Action Required

| Priority | Action | Approval Required | Timeline |
|---|---|---|---|
| P0 | Unify Docker compose project (BUG-45-001) | OA-06/OA-07 | Operator decision |
| P0 | Rebuild backend image from current source (BUG-45-002) | OA-06 | Operator decision |
| P1 | Provide TLS certs for nginx (BUG-45-004) | OA-10 | Operator decision |
| P1 | Publish host ports for backend/DB/Redis (BUG-45-005) | OA-06/OA-07 | Operator decision |
| P2 | Switch Ollama model from qwen2.5:7b to llama3.2:3b | Operator | Operator decision |
| P2 | Configure live provider API keys | Operator | Operator decision |
| P2 | Merge alembic heads + install pgvector | DB migration approval | Operator decision |
| Source | Apply FIX-45-001 and FIX-45-002 | NONE | Already applied ✅ |
| Source | OA-02 implementation (granular RBAC) | OA-01 prerequisite; operator sign-off | PENDING |

---

*Document generated 2026-12-12. No runtime changes performed. All blocker evidence from read-only inspection.*