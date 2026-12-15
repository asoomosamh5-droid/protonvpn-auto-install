# ABBAD INTEL — PART47: Runtime Blocker Recheck (Read-Only)

## Purpose

Re-verify the 14 PART46 runtime blockers using read-only diagnostics only. Only evidence that may have changed since PART46 is rechecked. Nothing restarted, rebuilt, or modified.

**Recheck date:** 2026-12-12
**Method:** `docker ps -a`, `docker images`, `docker network ls/inspect`, `docker inspect`, `curl localhost:3000`, `curl localhost:11434/api/tags`, socket-connect to 5432/6379, file existence checks (`./certs/`, `.env`).

---

## 1. Container Status (Rechecked)

| Container | Image | Status | Ports | Changed Since PART46? |
|---|---|---|---|---|
| `newsintel_frontend` | `newsintel-pro-frontend` (`fd309524a855`) | Up 2 days (healthy) | `0.0.0.0:3000->3000/tcp` | No — same image hash, still Up |
| `newsintel_backend` | `newsintel-backend` (`461e39680a5d`) | Up 26 hours (healthy) | `8000/tcp` (internal only) | No — same stale image |
| `newsintel_nginx` | `nginx:1.27-alpine` | **Exited (127) 2 days ago** | — | No — still exited |
| `newsintel_db` | `postgres:16-alpine` | Up 3 days (healthy) | `5432/tcp` | No |
| `newsintel_redis` | `redis:7-alpine` | Up 3 days (healthy) | `6379/tcp` | No |

---

## 2. Blocker-by-Blocker Recheck

### BUG-45-001: Docker Network Mismatch — ✅ STILL PRESENT (P0)

| Evidence | Value |
|---|---|
| Frontend networks | `newsintel-pro_newsintel_net` only |
| Backend networks | `newsintel_data`, `newsintel_edge` |
| Shared network? | **No** — frontend and backend share zero networks |
| Frontend→backend resolution | `backend:8000` unresolvable from frontend container |
| Fix requires | OA-06 (rebuild) + OA-07 (restart with unified compose) |

### BUG-45-002: Backend Image Stale — ✅ STILL PRESENT (P0)

| Evidence | Value |
|---|---|
| Running backend image | `sha256:461e39680a5d` |
| PART46 recorded hash | `sha256:461e39680a5d` (identical) |
| Source fixes in image? | No — image predates PART38–44 + OA-01 |
| Fix requires | OA-06 (rebuild) + OA-07 (restart) |

### BUG-45-003: JSON Connector Not Registered in Runtime — ✅ STILL PRESENT (P0)

| Evidence | Value |
|---|---|
| Source | `json` connector registered in `ConnectorRegistry` (source-verified PART46) |
| Runtime | Stale image lacks registration; `GET /json-sources/health` from host returns empty (port not published) |
| Fix requires | OA-06 + OA-07 |

### BUG-45-004: Nginx Exited (TLS Certs Missing) — ✅ STILL PRESENT (P0)

| Evidence | Value |
|---|---|
| Nginx status | Exited (127) 2 days ago |
| `./certs/` directory | **Does not exist** (`ls: No such file or directory`) |
| Fix requires | I1 (operator-provided certs) + (OA-10 if OA-04) + (re)start |

### BUG-45-005: Backend/DB/Redis Ports Not Published — ✅ STILL PRESENT (P0)

| Service | Exposed | Published to Host? | Host Reachable? |
|---|---|---|---|
| Backend | `8000/tcp` | ❌ No (`map[8000/tcp:[]]`) | ❌ `curl localhost:8000/...` → empty |
| PostgreSQL | `5432/tcp` | ❌ No | ⚠️ Socket connect OPEN (host postgres? — see note) |
| Redis | `6379/tcp` | ❌ No | ⚠️ Socket connect OPEN (host redis? — see note) |

**Note:** Host ports 5432/6379 return OPEN on socket connect despite containers not publishing them. This indicates **host-native PostgreSQL/Redis** instances are running on the same host (separate from Docker containers). Container-to-container traffic uses `newsintel_data` network and is unaffected. PART46's "ports not published" finding stands for the **container** ports; the host services are a different stack (see plan note).

### BUG-45-006: AuthGate on All /api/v1/* — BY DESIGN (not a defect)

| Evidence | Value |
|---|---|
| AuthGateMiddleware | Requires Bearer token on all `/api/v1/*` routes (source-verified) |
| Status | **By design** — authentication is intentional. Not a blocker. |
| Frontend handling | `api.ts:103-108` attaches token when session token exists |

### BUG-45-007: Mutations 403 for All Roles (RBAC Gap) — ✅ STILL PRESENT (P1)

| Evidence | Value |
|---|---|
| Source `ROLE_PERMISSIONS` | `json-sources:mutate` absent from all roles; granular perms absent |
| Endpoints | POST/PATCH/DELETE declare `require_permission("json-sources:mutate")` → always 403 |
| Fix requires | OA-02 (source) + OA-06/OA-07 (runtime) |

### BUG-45-008: Frontend Image Stale — ✅ STILL PRESENT (P0)

| Evidence | Value |
|---|---|
| Running frontend image | `sha256:fd309524a855` (identical to PART46) |
| Frontend serves | `curl http://localhost:3000/` → 200 HTML (Next.js app shell) |
| Issue | Stale image predates frontend fixes; API proxy broken by time/network |
| Fix requires | OA-06 (frontend rebuild included) + OA-07 |

### BUG-45-009: Ollama Model OOM (`qwen2.5:7b`) — ✅ STILL PRESENT (P1)

| Evidence | Value |
|---|---|
| Ollama host | Reachable: `curl http://localhost:11434/api/tags` → 200 |
| Models present | `llama3.2:1b`, `llama3:latest`, `qwen2.5:7b`, `llama3.2:3b` (4 models) |
| Configured model | `qwen2.5:7b` — does not fit ~2.3 GiB host RAM |
| Fix requires | M1 (operator decision to switch to `llama3.2:3b`) |

### BUG-45-010: pgvector Missing; Alembic Split Heads — ✅ STILL PRESENT (P1)

| Evidence | Value |
|---|---|
| pgvector extension | Not installed in `postgres:16-alpine` (PART46 finding; unchanged) |
| Alembic heads | Split (`p40camera001`, `p41scene001`) unmerged |
| Impact | Semantic search + real camera feeds unavailable |
| Fix requires | OA-08 + migration (both deferred; NOT for initial launch) |

### BUG-45-011: Provider Keys Not Configured — ✅ STILL PRESENT (P2)

| Evidence | Value |
|---|---|
| 10 paid providers | Keys empty/default in `.env` |
| Free providers | GDELT, RSS, JSON custom — no keys needed, CODE_READY |
| Fix requires | I3 (operator-provided keys) — NOT required for minimum launch |

### BUG-45-012: Rate Limiting Absent — ✅ STILL PRESENT (P2)

| Evidence | Value |
|---|---|
| Source | No limiter on `/json-sources/*` endpoints |
| Fix requires | OA-04 (+ OA-10 conditional) |

### BUG-45-013: Production Env Insecure — ✅ STILL PRESENT (P1)

| Setting | Current (`.env`) | Production Value `.env.production.local` | Production Required |
|---|---|---|---|
| `ENVIRONMENT` | `development` | `production` | `production` |
| `DEBUG` | `true` | `false` | `false` |
| `SECRET_KEY` | `change-me-to-a-long-random-string` | (present, 64-char hex — **not recorded here**) | 32+ random chars |

**Note:** `.env.production.local` **exists** (dated 2026-12-10) with `ENVIRONMENT=production`, `DEBUG=false`, and a generated secret key. It is **not** being used by the running containers (dev `.env` is active). I2 is therefore *partially prepared on disk but not wired into the running deployment*. No secret values reproduced in this report.

### BUG-45-014: CSRF Not Implemented — N/A (P2)

| Evidence | Value |
|---|---|
| Auth scheme | Bearer tokens (not cookies) → CSRF attack surface absent |
| Status | **Not applicable** — OA-05 deferred |

---

## 3. Container-to-Container Connectivity (Rechecked)

| Pair | Shared Network? | Expected Reachable? | Notes |
|---|---|---|---|
| Backend ↔ DB | ✅ `newsintel_data` | Yes | Both Up; DB healthy |
| Backend ↔ Redis | ✅ `newsintel_data` | Yes | Both Up; Redis healthy |
| Frontend ↔ Backend | ❌ None | **No** | BUG-45-001 |
| Frontend ↔ (host :3000) | ✅ Published | Yes | `curl localhost:3000/` → 200 |
| Nginx ↔ Backend | ✅ `newsintel_edge` | Would be, if nginx ran | Nginx exited (BUG-45-004) |

---

## 4. PostgreSQL and Redis Health (Rechecked)

| Service | Container Status | Host Port | Container Port Published? |
|---|---|---|---|
| PostgreSQL (`postgres:16-alpine`) | Up 3 days (healthy) | 5432 OPEN (host service) | No (`5432/tcp` internal) |
| Redis (`redis:7-alpine`) | Up 3 days (healthy) | 6379 OPEN (host service) | No (`6379/tcp` internal) |

Both containers healthy on `newsintel_data`. Host listeners on 5432/6379 belong to separate host-native instances.

---

## 5. Image Drift Summary

| Image | Running Hash | Source State | Drift |
|---|---|---|---|
| Backend `newsintel-backend:latest` | `sha256:461e39680a5d` | PART38–44 + OA-01 + FIX-45-001/002 in source | **Has drifted** (image built 2026-12-10 predates fixes) |
| Frontend `newsintel-pro-frontend:latest` | `sha256:fd309524a855` | Current frontend source | **Has drifted** (stale) |
| Frontend alt `newsintel-frontend:latest` | `sha256:71033c398ad8` | (unused) | — |
| Backend alt `newsintel-pro-backend:latest` | `sha256:550182497ce0` | (unused) | — |

---

## 6. Recheck Verdict

| Blockers | Count | Status |
|---|---|---|
| Still present (P0) | 6 | BUG-45-001, 002, 003, 004, 005, 008 |
| Still present (P1) | 3 | BUG-45-007, 009, 013 (I2 prepared on disk, not wired) |
| Still present (P2) | 2 | BUG-45-011 (keys), BUG-45-012 (rate limit) |
| By design / N/A | 2 | BUG-45-006 (AuthGate), BUG-45-014 (CSRF N/A) |
| Deferred (P1) | 1 | BUG-45-010 (pgvector/alembic) |

**No blocker has been resolved since PART46. All 14 findings stand.** The only new evidence: `.env.production.local` exists on disk (2026-12-10) but is not wired into running containers; Ollama host has 4 models including `llama3.2:3b`.

---

*Read-only recheck. No containers restarted, images rebuilt, ports changed, env modified, or models switched.*
