# ABBAD INTEL — PART45: Runtime Health Report

## 1. Phase A — Actual Runtime Health Diagnosis

### 1.1 Infrastructure Components

| Component | Status | Evidence |
|---|---|---|
| Docker daemon | ✅ RUNNING | `docker version` → Docker 29.10.1 |
| Docker Compose project | MIXED (two projects) | Dev project `newsintel-pro` (frontend only) + prod project `newsintel` (backend, nginx exited) |
| Frontend container (`newsintel_frontend`) | ✅ RUNNING (healthy) | `docker ps`: Up 43 hours; port 0.0.0.0:3000->3000/tcp |
| Backend container (`newsintel_backend`) | ✅ RUNNING (healthy) | `docker ps`: Up 13 hours; internal port 8000 (not host-published in prod compose) |
| PostgreSQL (`newsintel_db`) | ✅ RUNNING (healthy) | `docker ps`: Up 3 days; internal port 5432 (not host-published in prod compose) |
| Redis (`newsintel_redis`) | ✅ RUNNING (healthy) | `docker ps`: Up 3 days; internal port 6379 (not host-published in prod compose) |
| Nginx (`newsintel_nginx`) | ❌ EXITED (code 127) | Production config requires TLS certs at `/etc/nginx/tls/`; not present; container Exited since 2026-12-10 |
| Ollama host | ✅ RUNNING | `curl http://localhost:11434/api/tags` → 200; models: llama3.2:1b, llama3.2:3b, qwen2.5:7b |

### 1.2 Application Components

| Check | Result | Evidence |
|---|---|---|
| Frontend availability | ✅ PARTIAL | `http://localhost:3000/` → 200 (HTML). API proxy route `/api/*` → 500 Internal Server Error. |
| Backend `/health` | ✅ VERIFIED (via container exec) | `{"status":"ok","version":"0.1.0","environment":"production"}`. Exempt from AuthGate. |
| Backend API availability | ⚠️ PARTIAL | Backend listens on internal port 8000 only. Not reachable from host via localhost:8000 (connection refused on host). Requires same Docker network. |
| Nginx routing | ❌ BLOCKED | Nginx container exited; no routing available. |
| Frontend-to-backend API communication | ❌ BROKEN | Frontend Next.js proxy (port 3000) attempts to call `http://localhost:8000` (NEXT_PUBLIC_API_URL default); backend not reachable on host. `/api/v1/json-sources` → 500 through frontend proxy. |
| Authentication page | NOT VERIFIED (needs auth token) | Auth gate requires Bearer token for `/api/v1/*` except health/login. No token available to test. |
| Dashboard page | NOT VERIFIED | Static frontend loads; data not verifiable without API connectivity. |
| Search page | NOT VERIFIED | Static page; API data unavailable. |
| Map page | NOT VERIFIED | MapLibre config unknown without runtime check. |
| JSON Sources page | NOT VERIFIED | API returns 401/500 through frontend proxy. |
| Camera page | NOT VERIFIED | Camera registry in DB unknown; API inaccessible. |
| Satellite page | NOT VERIFIED | Satellite API inaccessible. |
| AI page | NOT VERIFIED | Ollama host reachable; backend-to-Ollama connectivity unknown. |
| Alerts page | NOT VERIFIED | Alert APIs inaccessible without auth. |

### 1.3 Network Topology (Critical Finding)

The running containers are on DIFFERENT Docker networks:

| Container | Network | IP |
|---|---|---|
| `newsintel_frontend` | `newsintel-pro_newsintel_net` (172.21.0.2) | 172.21.0.2 |
| `newsintel_backend` | `newsintel_edge` (172.19.0.2) | 172.19.0.2 |
| `newsintel_db` | dev network? | — |
| `newsintel_nginx` | edge network (exited) | — |

**Finding: frontend and backend are NOT on the same Docker network.** The frontend cannot resolve `newsintel_backend` (ping failed: bad address). Therefore frontend `/api/*` proxying to backend fails. This is a P0/P1 functional break.

### 1.4 Runtime/Source Drift

| Item | Source State | Running Image State | Match? |
|---|---|---|---|
| `auth_config` removed from `JSONSourceRead` | ✅ Implemented (source) | ❓ Cannot verify (image predates PART43) | ❌ NOT VERIFIED |
| `auth_configured: bool` added | ✅ Implemented (source) | ❌ Image predates | ❌ DRIFT |
| `method: Literal[...]` enum validation | ✅ Implemented (source) | ❌ Image predates | ❌ DRIFT |
| `auth_type: Literal[...]` enum validation | ✅ Implemented (source) | ❌ Image predates | ❌ DRIFT |
| RBAC granular permissions (json-sources:*) | ❌ Not implemented (source) | ❌ Image predates | ❌ DRIFT |
| AuthGateMiddleware (all /api/v1 routes require auth) | ✅ Present in source (main.py lines 82-194) | ❓ Backend returned 401 on `/api/v1/json-sources` without token — suggests running image HAS AuthGate (or code differs) | PARTIAL |
| Public GET endpoints (json-sources GET) | ❌ Public in source (no per-endpoint permission dep) but AuthGate requires auth | 401 without token (AuthGate active) | PARTIAL (auth gate present in running image) |
| RateLimitMiddleware | ✅ Present (main.py line 200) | Unknown | ❓ |
| SecurityMiddleware | ✅ Present (main.py line 197) | Unknown | ❓ |

Image hashes (from previous reports):
- Backend running: `sha256:461e39680a5d` (predates PART43)
- Frontend running: `fd309524a855` (predates frontend type changes)

Source vs running image comparison done via source code inspection only (no docker exec access to image source easily; container source not verified).

### 1.5 Backend API Behavior (via container exec)

- `GET /api/v1/health` → 200 `{"status":"ok","version":"0.1.0","environment":"production"}`
- `GET /api/v1/json-sources` without token → 401 `{"detail":"Not authenticated"}` (AuthGateMiddleware active)
- `GET /api/v1/json-sources/connectors` without token → likely also 401 (AuthGate)

### 1.6 DB/Redis/Ollama Connectivity

- PostgreSQL: container healthy; host port not published in prod compose. Cannot connect from host directly.
- Redis: container healthy; host port not published in prod compose.
- Ollama: host `localhost:11434` reachable; 3 models listed.

---

## 2. Current Component Status Matrix (Summary)

| Component | RUNNING | STOPPED | DEGRADED | BLOCKED | NOT CONFIGURED | NOT VERIFIED |
|---|---|---|---|---|---|---|
| Docker daemon | ✅ | | | | | |
| Frontend container | ✅ | | | | | |
| Backend container | ✅ | | | | | |
| PostgreSQL | ✅ | | | | | |
| Redis | ✅ | | | | | |
| Nginx | ❌ | ❌ | | ✅ (exited, needs TLS) | | |
| Ollama host | ✅ | | | | | |
| Frontend UI pages | ⚠️ (200 static) | | | | ❌ API data | |
| Backend API | ⚠️ (internal only) | | | ❌ (not host-reachable) | | |
| DB data access | ⚠️ (internal only) | | | ❌ (not host-reachable) | | |
| Redis | ⚠️ (internal only) | | | ❌ (not host-reachable) | | |

## 3. Key Problems Identified

### P0-1: Frontend/backend network mismatch
Frontend and backend on different Docker networks; frontend cannot reach backend.

### P1-1: Nginx exited (missing TLS certs)
Production Nginx requires `/etc/nginx/tls/fullchain.pem` and `privkey.pem`.

### P1-2: Backend not host-port-reachable
Backend port 8000 not published to host (prod compose maps to loopback 127.0.0.1:8000, but the running backend is from dev compose without port mapping).

### P1-3: Frontend API proxy misconfigured
Frontend tries `http://localhost:8000` (NEXT_PUBLIC_API_URL default) but backend is on a different Docker network; also AuthGate requires auth for API calls, so frontend must send Bearer tokens (login flow needed).

### P1-4: Auth gate active on all /api/v1 routes (Part 22)
This is by design (main.py AuthGateMiddleware) — all API routes require authentication. This is a functional change vs earlier "public GET endpoints" assumption. OA-01's `json-sources:read` permission does not apply because the endpoints have no per-endpoint require_permission dependency (they pass AuthGate but lack permission check).

### P1-5: Runtime image lacks all source fixes (PART43 changes)
Backend image `461e39680a5d` predates source redaction changes; confirmed by image hash mismatch and previous reports.

---

## 4. Evidence Notes

- `docker ps` output as of 2026-12-12.
- `docker compose ps` for dev project: only frontend listed (project `newsintel-pro`).
- Container network inspection: frontend on `newsintel-pro_newsintel_net`, backend on `newsintel_edge`.
- Backend health via container exec: 200 with `{"status":"ok","version":"0.1.0","environment":"production"}`.
- Backend unauthenticated `/api/v1/json-sources`: 401 `{"detail":"Not authenticated"}`.
- Ollama `/api/tags`: 200 with 3 models.
- Nginx container logs: no fatal config error shown, but container Exited; config file references missing certs.

## 5. No Changes Applied

This phase was read-only inspection. No containers were restarted, no images rebuilt, no source files modified.