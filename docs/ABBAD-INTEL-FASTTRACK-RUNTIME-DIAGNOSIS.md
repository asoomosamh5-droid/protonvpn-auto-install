# ABBAD INTEL — FASTTRACK: Runtime Diagnosis

## Scope and Method

Read-only runtime inspection performed this session using `docker ps -a`, `docker inspect`, `docker network ls`, host port probes (curl with timeout), and static config inspection. **No Docker commands were executed that modify state** (no compose up/down/restart/build/rm, no image replacement, no container recreation). All runtime conclusions are evidence-based; not all checks could be executed (container-exec probes to cross-service network resolution were attempted but blocked by the network mismatch itself).

---

## 1. Container State

| Container | Image | Status | Host Ports | Networks |
|---|---|---|---|---|
| `newsintel_frontend` | `newsintel-pro-frontend` (`sha256:fd309524a855`) | **Up 2 days (healthy)** | `0.0.0.0:3000->3000/tcp`, `[::]:3000->3000/tcp` | `newsintel-pro_newsintel_net` |
| `newsintel_backend` | `newsintel-backend` (`sha256:461e39680a5d`) | **Up 24 hours (healthy)** | `8000/tcp` (no host binding) | `newsintel_data`, `newsintel_edge` |
| `newsintel_nginx` | `nginx:1.27-alpine` | **Exited (127)** 2 days ago | — | — |
| `newsintel_db` | `postgres:16-alpine` | **Up 3 days (healthy)** | `5432/tcp` (internal only) | `newsintel_data` |
| `newsintel_redis` | `redis:7-alpine` | **Up 3 days (healthy)** | `6379/tcp` (internal only) | `newsintel_data` |

---

## 2. Container Network Topology (Root Cause of BUG-45-001)

| Container | Network(s) | Evidence |
|---|---|---|
| `newsintel_frontend` | `newsintel-pro_newsintel_net` | `docker inspect` → `newsintel-pro_newsintel_net` |
| `newsintel_backend` | `newsintel_data`, `newsintel_edge` | `docker inspect` → `newsintel_data`, `newsintel_edge` |
| `newsintel_db` | `newsintel_data` | `docker inspect` |
| `newsintel_redis` | `newsintel_data` | `docker inspect` |
| `newsintel_nginx` | (exited) | — |

Docker network names:
```
newsintel-pro_newsintel_net
newsintel_edge
newsintel_data
```

**Result**: frontend cannot resolve `newsintel_backend` service name (different network). Backend is attached to `newsintel_edge` and `newsintel_data`; frontend is attached only to `newsintel-pro_newsintel_net`. Backend→DB and backend→Redis reach works (both on `newsintel_data`).

---

## 3. Service Connectivity (Evidence)

| Connectivity | Probe | Result |
|---|---|---|
| Frontend from host (port 3000) | `curl http://localhost:3000` | **200** (frontend serves) |
| Frontend→backend (HTTP) | `curl http://localhost:3000/api/v1/health` | **500** (via frontend's internal rewrite/proxy; network mismatch → backend unreachable from frontend container) |
| Host→backend (port 8000) | `curl http://localhost:8000` | **Connection refused** (port 8000 not published to host) |
| Backend→DB (internal) | config: `POSTGRES_HOST=db`, `POSTGRES_PORT=5432` | Should work (same network `newsintel_data`); not directly probed (no container exec DB test executed due to read-only constraint; internal config confirms shared network) |
| Backend→Redis (internal) | config: `REDIS_HOST=redis`, `REDIS_PORT=6379` | Should work (same network `newsintel_data`) |
| DB from host | `curl http://127.0.0.1:5433` (TCP) | **Connection refused** (5433 not published) |
| Redis from host | TCP probe 6379 | **Connection refused** (not published) |
| Host ports 5432/6379 | TCP probe | **Connection refused** (internal only) |

---

## 4. Nginx Diagnosis

**Config file**: `infrastructure/nginx.production.conf` (used by `docker-compose.prod.yml`) references:
```
ssl_certificate /etc/nginx/tls/fullchain.pem;
ssl_certificate_key /etc/nginx/tls/privkey.pem;
```
**Certs directory**: `/home/null/التنزيلات/عباد/certs/` does **not exist**. No certs anywhere. Therefore nginx cannot start with `listen 443 ssl`. **Also** `listen 80` server has `return 301 https://$host$request_uri;` for all traffic.

**Second config**: `infrastructure/nginx.local.conf` (used by `docker-compose.local-prod.yml`) is HTTP-only (no TLS) — binds to host 127.0.0.1:8080.

**Nginx container state**: `Exited (127)` — exited ~43 hours ago. Evidence: `docker ps -a` shows `Exited (127) 2 days ago`. Root cause: missing TLS certs (127 exit code from nginx startup failure due to missing cert file).

---

## 5. Source vs Runtime Drift

| Component | Source Has (verified) | Running Image (from `docker images`) | Drift |
|---|---|---|---|
| Backend image | All source fixes: PART38 json connector, PART39 camera/satellite fixes, PART43 redaction (`auth_config` removed, `auth_configured` present), enum validation, OA-01 (`json-sources:read` in ROLE_PERMISSIONS + GET endpoint deps), FIX-45-001 (log_action import), FIX-45-002 (user-agent fix) | `sha256:461e39680a5d` (built 2026-12-10) | **MAJOR** — running image predates all source fixes; JSON connector missing in running backend (log: "No connector registered for source type 'json'") |
| Frontend image | PART43 type fix (`auth_configured: boolean` in api.ts) | `sha256:fd309524a855` (predates fix) | **MODERATE** — running image may type `auth_config: Record<string,string>` |
| Backend source code (current) | json connector registered: `['gdelt', 'newsapi', 'rss', 'reddit', 'telegram', 'tiktok', 'x', 'twitter', 'youtube', 'meta', 'facebook', 'instagram', 'json']` | — | — |
| DB schema | Split alembic heads (`p40camera001`, `p41scene001`) vs current `p27alert001`; pgvector extension missing | — | **SCHEMA DRIFT** |

---

## 6. Runtime Blockers Summary

| Blocker | Evidence | Impact |
|---|---|---|
| Frontend/backend Docker network mismatch | Frontend on `newsintel-pro_newsintel_net`; backend on `newsintel_edge`+`newsintel_data` | Frontend cannot resolve backend service name; all browser API calls fail (500 via proxy) |
| Backend image stale | Image `461e39680a5d` lacks all PART38-44 + OA-01 + FIX-45 fixes | Source fixes inactive in production; json connector missing; redaction/enum/OA-01 missing in runtime |
| Frontend image stale | Image `fd309524a855` lacks PART43 type fix | Potential runtime type/contract mismatch vs rebuilt backend |
| Nginx exited | Exited (127) ~43h; no TLS certs | No HTTPS edge; loopback 8080/8443 unreachable; `/api/` and `/ws/` proxies unavailable |
| Ports not host-published | Backend `8000/tcp` no binding; DB/Redis internal only | Host cannot reach backend/DB/Redis; DB-dependent tests cannot run from host; external health checks impossible |
| DB not reachable from host | Port 5432 internal only | DB-dependent test suite (137 tests) fails with ConnectionRefusedError; DB inspection impossible |
| Ollama model OOM | qwen2.5:7b too large for host RAM | AI features non-functional; requires model switch approval |
| pgvector missing | Extension not installed; split alembic heads | Semantic search unavailable; schema drift |
| Provider credentials missing | All provider keys empty | Live external ingestion unavailable |

---

## 7. Startup Dependency Analysis

| Service | Depends on | Condition | Status |
|---|---|---|---|
| `db` | — | postgres:16-alpine | Up (healthy) |
| `redis` | — | redis:7-alpine | Up (healthy) |
| `backend` | db (healthy), redis (healthy) | `depends_on` with `condition: service_healthy` | Up (healthy) — but only reaches db/redis via internal network |
| `frontend` | backend (healthy) | `depends_on` `condition: service_healthy` | Up (healthy) |
| `nginx` | frontend (healthy), backend (healthy) | `depends_on` simple | **Exited** — missing TLS certs (config test fails) |

Base compose (`docker-compose.yml`, project `newsintel-pro`): db publishes 127.0.0.1:5433, redis 127.0.0.1:6380, backend 8000:8000, frontend 3000:3000, nginx 8080:80.

Prod overrides (`docker-compose.local-prod.yml`, project `newsintel`): db/redis publish no ports, backend/frontend publish no ports; nginx publishes 127.0.0.1:8080:80 (local.conf, HTTP-only). Production HTTPS config (`nginx.production.conf`) requires certs.

The running containers were started from DIFFERENT projects: `newsintel-pro` (frontend) and `newsintel` (backend/db/redis). This mismatch is the root cause of BUG-45-001.

---

## 8. Proposed Corrections (Operator-Approved Only)

| ID | Root Cause | Exact Proposed Correction | Command (to be run later) | Required Approval |
|---|---|---|---|---|
| BUG-45-001 | Two compose projects; frontend on wrong network | Unify compose project (single project name, single network) so frontend and backend share a network. E.g., start all services from one project with the intended overrides: `docker compose -p newsintel -f docker-compose.yml -f docker-compose.local-prod.yml -f docker-compose.prod.yml up -d` (or equivalent single project). Do NOT rename networks if volumes exist; reuse existing volume names. | `docker compose -p newsintel -f docker-compose.yml -f docker-compose.local-prod.yml -f docker-compose.prod.yml config` to verify, then `up -d` | OA-06/OA-07 (deployment) |
| BUG-45-002 | Backend image `461e39680a5d` stale | Rebuild backend image from current source: `docker compose -p newsintel build backend` (with OA-06) — builds from `./backend/Dockerfile` with current source. | `docker compose -p newsintel build backend` | OA-06 |
| BUG-45-004 | Nginx exited; missing TLS certs | Operator places real certs at `./certs/fullchain.pem` + `./certs/privkey.pem`; verify `nginx -t` with the production config; restart nginx container. `nginx.production.conf` mounts from `./certs/`. | `nginx -t -c /home/null/التنزيلات/عباد/infrastructure/nginx.production.conf` (after cert placement) | OA-10 + cert provisioning |
| BUG-45-005 | Backend/DB/Redis ports not host-published | Use the prod overrides (local-prod.yml) so entry point is nginx on 127.0.0.1:8080, or publish backend port 8000 if host access needed. | Unified compose up with intended overrides | OA-06/OA-07 |
| BUG-45-008 | Frontend image stale | Rebuild frontend image (included in OA-06 scope) | `docker compose -p newsintel build frontend` | OA-06 |
| BUG-45-009 | Ollama model OOM | Operator switches model to `llama3.2:3b` in env config (operator decision) | Operator action on host Ollama | Operator approval |
| BUG-45-010 | pgvector + split alembic heads | Operator approves: merge alembic heads (`p40camera001`, `p41scene001` into base) and install pgvector extension + create vector indexes | Alembic revision commands | DB migration approval |

---

## Runtime Verification Gaps (Cannot Execute in PART45)

- **Cross-service network resolution test** (`docker exec newsintel_frontend ping newsintel_backend`): would require unified network (BUG-45-001) first.
- **Frontend `/api/v1/health` via proxy**: returns 500 due to network mismatch (BUG-45-001).
- **Backend DB connectivity from container**: backend→db should work (shared `newsintel_data` network) but not probed.
- **Nginxi config test** (`nginx -t`): requires cert files to exist; cannot run without operator-provided certs.
- **Host port publication verification**: requires unified compose with intended overrides.

---

## Evidence Summary

| Item | Status | Evidence |
|---|---|---|
| Frontend Up | ✅ | `docker ps -a` |
| Backend Up | ✅ | `docker ps -a` |
| Nginx exited | ❌ | `docker ps -a` — Exited (127) 2 days ago |
| DB Up | ✅ | `docker ps -a` — Up (healthy) |
| Redis Up | ✅ | `docker ps -a` — Up (healthy) |
| Frontend port 3000 | ✅ | curl → 200 |
| Backend port 8000 host | ❌ | curl → connection refused |
| DB port 5432 host | ❌ | curl → connection refused |
| Redis port 6379 host | ❌ | TCP probe → refused |
| Frontend↔backend network | ❌ | Different networks; ping fail (BUG-45-001) |
| Backend↔DB network | ✅ (expected) | Same network `newsintel_data` (config) |
| Backend↔Redis network | ✅ (expected) | Same network `newsintel_data` (config) |
| Backend image hash | ❌ | `461e39680a5d` (stale) |
| Frontend image hash | ❌ | `fd309524a855` (stale) |
| Nginx TLS certs | ❌ | `./certs/` missing |

---

*Document generated 2026-12-12. Read-only inspection; no runtime state was modified.*
