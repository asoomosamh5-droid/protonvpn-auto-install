# ABBAD INTEL — PART49: OA-07 Execution Plan

## ⚠️ PLAN ONLY — DO NOT EXECUTE WITHOUT SEPARATE OPERATOR APPROVAL

This document describes the exact OA-07 execution plan. **No OA-07 commands have been executed in PART49.** OA-07 requires separate explicit operator approval after review of this plan.

---

## OA-07 Scope

**Original definition:** Restart `newsintel_backend` container with new image built in OA-06.
**PART49 scope expansion (unified topology):**

1. **Backend activation**: Replace running backend image (`newsintel-backend:latest` `461e39680a5d`) with OA-06 candidate (`newsintel-backend:oa06-candidate-20261212` `9d602834064e`) via container restart.
2. **Frontend activation**: Replace running frontend image (`newsintel-pro-frontend:latest` `fd309524a855`) with OA-06 candidate (`newsintel-frontend:oa06-candidate-20261212` `1a65b5ead39e`) via container restart.
3. **Unified compose topology** (scoped under OA-07 per PART47):
   - Single compose project (`newsintel`) so frontend + backend share a network.
   - Backend `ports: ["8000:8000"]` published to host.
   - Frontend `ports: ["3000:3000"]` published to host (already published).
4. **Verification**: Health checks, API connectivity, OA-01 runtime behavior, frontend→backend proxy.

**Not in OA-07 scope** (each requires its own approval):
- OA-02 (granular permissions) — mutations remain 403 for all roles
- OA-04 (rate limiting) — not included
- OA-10 (Nginx) — public HTTPS edge not included; nginx remains exited (local HTTP only)
- I1 (TLS certs) — not provided
- I2 (production env) — dev defaults acceptable for local launch
- I3 (provider keys) — RSS/GDELT free providers only
- M1 (Ollama switch) — AI features remain degraded

---

## Current Compose Topology (verified 2026-12-13)

### Existing networks
| Network | Members | Host-published? |
|---|---|---|
| `newsintel-pro_newsintel_net` (dev project) | `newsintel_frontend` only | ❌ No backend |
| `newsintel_data` (prod project) | `newsintel_backend`, `newsintel_db`, `newsintel_redis` | ❌ Internal only |
| `newsintel_edge` (prod project) | `newsintel_backend`, `newsintel_nginx` (exited) | ❌ No frontend |

**BUG-45-001 confirmed**: Frontend and backend share zero networks.

### Proposed unified topology (single project `newsintel`)

| Service | Networks | Host Ports |
|---|---|---|
| `frontend` | `newsintel_newsintel_net` (shared with backend) | `3000:3000` |
| `backend` | `newsintel_newsintel_net` + `newsintel_data` (with DB/Redis) | `8000:8000` |
| `db` | `newsintel_data` | None (internal) |
| `redis` | `newsintel_data` | None (internal) |
| `nginx` | (exited; not started in OA-07 local launch) | — |

**Result:** Frontend can resolve `backend:8000`; backend port published to host; DB/Redis remain internal.

---

## Required Services and Dependencies

| Service | Image | Depends On | Health Condition |
|---|---|---|---|
| `db` | `postgres:16-alpine` | — | `pg_isready` healthy |
| `redis` | `redis:7-alpine` | — | `redis-cli ping` healthy |
| `backend` | `newsintel-backend:oa06-candidate-20261212` (ID `9d602834064e`) | `db`, `redis` | `service_healthy` |
| `frontend` | `newsintel-frontend:oa06-candidate-20261212` (ID `1a65b5ead39e`) | `backend` | `service_healthy` |
| `nginx` | `nginx:1.27-alpine` | `frontend`, `backend` | **NOT STARTED in OA-07 local launch** (TLS certs missing — BUG-45-004) |

**Image references:** OA-07 will use the candidate tags directly (no `:latest` overwrite). Compose `image:` field points to `...:oa06-candidate-20261212` tags.

---

## Volume Preservation

| Volume | Mount | Action |
|---|---|---|
| `newsintel_postgres_data` | `/var/lib/postgresql/data` on `db` | **Preserved** — no `down -v`, no rename |
| `newsintel_redis_data` | `/data` on `redis` | **Preserved** — no `down -v`, no rename |

No volumes deleted or recreated. DB/Redis containers can remain running (or restart with same volumes) without data loss.

---

## Nginx and TLS Requirements

| Item | Status | OA-07 Handling |
|---|---|---|
| Nginx container | Exited (127) 2 days ago | **Remains exited** — not started in OA-07 |
| TLS certs (`./certs/`) | Missing (directory does not exist) | Local HTTP only; HTTPS deferred (I1 + OA-10 + Batch F) |
| Nginx config | `infrastructure/nginx.local.conf` (for local-prod) | Not modified in OA-07 |
| Local alternative | Frontend `:3000` direct (already published) | Local launch uses `http://localhost:3000` |

---

## Ports and Health Checks

### Host port mappings (OA-07)
| Host Port | Container Port | Service | Notes |
|---|---|---|---|
| 3000 | 3000 | frontend | Already published in dev project; preserved in unified project |
| 8000 | 8000 | backend | **Newly published** in OA-07 (BUG-45-005 resolved) |
| (none) | 5432 | db | Internal only (`newsintel_data`) |
| (none) | 6379 | redis | Internal only (`newsintel_data`) |

### Health endpoints
| Service | Health URL | Expected |
|---|---|---|
| Backend | `GET /api/v1/health` | `{"status":"ok", "db":"ok", "redis":"ok"}` 200 |
| Backend ready | `GET /api/v1/health/ready` | 200 (dependencies ready) |
| Frontend | `GET http://localhost:3000/` | 200 HTML |

---

## Environment Configuration

| File | Status | OA-07 Handling |
|---|---|---|
| `.env` (dev) | `ENVIRONMENT=development`, `DEBUG=true`, dev secret | **Used** — acceptable for local launch |
| `.env.production.local` | Exists (2026-12-10) with generated secret | Not used in local launch; available for future public launch |

No credential changes in OA-07.

---

## Exact Proposed Commands (PLANNED — NOT EXECUTED)

> **WARNING:** The following commands must only be run after explicit operator approval of OA-07. Each step is documented for review; none are executed in PART49.

### Step 0 — Pre-flight (read-only checks)

```bash
# Record current state for rollback reference
docker ps -a --format 'NAME {{.Names}} IMAGE {{.Image}} STATUS {{.Status}}'
docker images --format '{{.Repository}}:{{.Tag}} {{.ID}}' | grep -E "oa06|newsintel"

# Verify candidate images exist
docker image inspect newsintel-backend:oa06-candidate-20261212 --format '{{.Id}} {{.RepoTags}}'
docker image inspect newsintel-frontend:oa06-candidate-20261212 --format '{{.Id}} {{.RepoTags}}'
```

### Step 1 — Unified compose (operator-approved topology change)

Create unified `docker-compose.local.yml` (or overlay) from existing configs with:

- `name: newsintel` (single project)
- `backend.image: newsintel-backend:oa06-candidate-20261212` (no build needed — image already exists)
- `frontend.image: newsintel-frontend:oa06-candidate-20261212` (no build needed)
- `backend.networks: [newsintel_net, newsintel_data]` (shared frontend+backend network + DB/Redis network)
- `frontend.networks: [newsintel_net]`
- `backend.ports: ["8000:8000"]` (host-published)
- `frontend.ports: ["3000:3000"]`
- `db`/`redis` volumes preserved with explicit names
- `nginx` excluded/omitted (local HTTP only)

### Step 2 — Restart services with new images

```bash
# Stop existing split-project containers (preserves volumes — NO -v flag)
docker compose -p newsintel-pro down          # dev project (frontend)

# Start unified project with candidate images
docker compose -p newsintel \
  -f docker-compose.local.yml \
  up -d backend frontend

# (db / redis already running on newsintel_data; or restart if needed)
docker compose -p newsintel \
  -f docker-compose.local.yml \
  up -d db redis
```

**Expected:** Containers Up with candidate image IDs; backend healthy; frontend healthy.

### Step 3 — Verification (Batches C–E from PART47)

```bash
# API health
curl -s http://localhost:8000/api/v1/health
# Expected: {"status":"ok", ...}

# Frontend loads
curl -s -o /dev/null -w "%{http_code}\n" http://localhost:3000/
# Expected: 200

# Frontend→backend proxy
curl -s http://localhost:3000/api/v1/health
# Expected: 200 (proxied)

# OA-01 runtime auth (GET /json-sources without token)
curl -s -o /dev/null -w "%{http_code}\n" http://localhost:8000/api/v1/json-sources
# Expected: 401 (AuthGate) — OA-01 active

# Mutations (all roles) — OA-02 not active
curl -s -o /dev/null -w "%{http_code}\n" -X POST http://localhost:8000/api/v1/json-sources -H "Authorization: Bearer <admin>" -H "Content-Type: application/json" -d '{"name":"x","url":"http://x","config":{}}'
# Expected: 403 (json-sources:mutate not in any role)

# Network membership
docker network inspect newsintel_newsintel_net --format '{{range .Containers}}{{.Name}} {{end}}'
# Expected: newsintel_frontend newsintel_backend
```

---

## Rollback Strategy (preserves database and volumes)

### Rollback principle
Never `docker compose down -v`. Volumes are preserved explicitly.

### Rollback steps (if OA-07 verification fails)

```bash
# 1. Stop unified project (volumes preserved — no -v)
docker compose -p newsintel -f docker-compose.local.yml down

# 2. Restore previous split-project containers with stale images
# Backend: promote previous image back to :latest (already the running tag)
docker tag 461e39680a5d newsintel-backend:latest
docker compose -p newsintel-pro up -d frontend   # dev project frontend (fd309524a855 via newsintel-pro-frontend:latest)

# Backend was on prod project (newsintel_edge/data networks):
docker compose -p newsintel -f docker-compose.yml -f docker-compose.local-prod.yml up -d backend
# (This restores the pre-OA-07 topology: backend on edge+data, frontend on dev net)

# 3. Verify restoration
docker ps -a --format 'NAME {{.Names}} IMAGE {{.Image}} STATUS {{.Status}}'
# Expected: frontend fd309524a855 Up; backend 461e39680a5d Up; db/redis Up (healthy)
curl -s -o /dev/null -w "%{http_code}\n" http://localhost:3000/
# Expected: 200
```

### Rollback safety properties
- **Volumes preserved**: explicit volume names (`newsintel_postgres_data`, `newsintel_redis_data`) are never deleted.
- **Database untouched**: no migrations in OA-07; rollback only switches container images.
- **Old images retained**: candidate image preserved for retry; previous `:latest` images preserved for rollback.

---

## Risks

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| New backend fails health check | Low | API unavailable | Rollback to previous image (`461e39680a5d`) |
| Port 8000 already in use on host | Low | Backend cannot publish | Pre-check `ss -tlnp | grep 8000`; choose alternate loopback port if needed |
| Frontend build artifacts broken | Low | Frontend 500 errors | Rollback frontend to `fd309524a855` |
| Unified compose misconfiguration | Medium | Containers fail to start | Validate with `docker compose config` before `up`; rollback preserves volumes |
| DB/Redis connectivity after network change | Low | Backend cannot connect | `newsintel_data` network preserved; backend retains membership |
| Rollback required mid-execution | Low | Brief downtime | Rollback steps preserve data |

---

## Execution Order (dependency-aware)

```
1. Pre-flight checks (read-only)
   ↓
2. Unified compose file creation (operator-reviewed)
   ↓
3. Stop old split-project containers (NO -v)
   ↓
4. Start unified project: db + redis (if needed) → backend → frontend
   ↓
5. Health verification (backend /health; frontend :3000)
   ↓
6. Connectivity verification (shared network; frontend→backend proxy)
   ↓
7. Security verification (OA-01 runtime; mutations 403)
   ↓
8. Core functionality (RSS/GDELT, news display, map, search) [PART47 Batch E]
```

---

## Summary Table

| Field | Value |
|---|---|
| Approval ID | OA-07 |
| Status | **READY for operator approval** (PLAN ONLY — not executed) |
| Candidate images | Backend `9d602834064e` ✅; Frontend `1a65b5ead39e` ✅ |
| Mandatory for local launch? | **Yes** |
| Mandatory for public launch? | Yes |
| Dependencies | OA-06 (complete) — hard prerequisite satisfied |
| Risks | Low–Medium (misconfiguration mitigated by `docker compose config` + rollback) |
| Rollback | Image-level (restore previous tags); volumes and DB preserved |
| Verification | Health endpoints, network membership, OA-01 runtime (401/403), frontend proxy |

---

*OA-07 execution plan prepared. No commands executed. Awaiting explicit operator approval.*
