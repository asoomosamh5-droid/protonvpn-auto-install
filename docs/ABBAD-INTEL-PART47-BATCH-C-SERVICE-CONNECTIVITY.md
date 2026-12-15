# ABBAD INTEL — PART47: Batch C — Core Service Connectivity

## Purpose

Verify Docker networking, database, Redis, and API connectivity after Batch A (local runtime recovery) and Batch B (image alignment). **Not executed in PART47** — preparation only.

---

## Preconditions

- Batch A (OA-06/OA-07) executed: unified compose running, frontend+backend on shared network, backend port 8000 published to host.
- Batch B images built with source fixes.
- DB (`newsintel_db`) and Redis (`newsintel_redis`) containers still running on `newsintel_data` network.
- No DB migrations or schema changes performed.

## Required Approvals

| Approval | Status | Why Needed Here |
|---|---|---|
| OA-06 / OA-07 | APPROVED (executed in Batch A) | Prerequisite: shared network + published ports already active |
| None additional | — | This batch is **read-only verification** |

## Exact Files / Services Affected

| Service | Network / Port | Check |
|---|---|---|
| `newsintel_backend` | Shared network (e.g., `newsintel_newsintel_net`) + `newsintel_data` | API reachable from host `:8000`; DB/Redis reachable internally |
| `newsintel_frontend` | Shared network + host `:3000` | Frontend loads; proxy to backend works |
| `newsintel_db` | `newsintel_data` | Internal connectivity only (host 5432 is separate) |
| `newsintel_redis` | `newsintel_data` | Internal connectivity only (host 6379 is separate) |

## Commands to Execute Later (read-only verification)

```bash
# C0. Compose state
docker compose -p newsintel ps

# C1. Network membership (frontend + backend must share at least one network)
docker network ls | grep newsintel
docker network inspect newsintel_newsintel_net --format 'Members: {{range .Containers}}{{.Name}} {{end}}'
# Expected: newsintel_frontend newsintel_backend

# C2. Backend internal DB connectivity (from backend container)
docker compose -p newsintel exec backend python -c "
import asyncpg, os
conn = await asyncpg.connect(os.getenv('DATABASE_URL', 'postgresql://postgres:postgres@db:5432/newsintel'))
print('DB OK:', await conn.fetchval('SELECT 1'))
await conn.close()
" 2>&1

# C3. Backend internal Redis connectivity
docker compose -p newsintel exec backend python -c "
import redis, os
r = redis.from_url(os.getenv('REDIS_URL', 'redis://redis:6379/0'))
print('Redis OK:', r.ping())
" 2>&1

# C4. Host-facing API (after OA-07 port publishing)
curl -s http://localhost:8000/api/v1/health
# Expected: 200 JSON {"status":"ok", ...}

# C5. Frontend→backend proxy (from host)
curl -s http://localhost:3000/api/v1/health
# Expected: 200 (proxied via frontend Next.js rewrites/proxy)

# C6. JSON Sources API (requires OA-01 auth activated)
curl -s http://localhost:8000/api/v1/json-sources
# Expected: 401 (no token) or 403 (no perm) — OA-01 active

# C7. Frontend static pages
curl -s -o /dev/null -w "%{http_code}\n" http://localhost:3000/
# Expected: 200

# C8. DB/Redis host services (separate stack) — informational
python3 -c "import socket; s=socket.socket(); r=s.connect_ex(('localhost',5432)); print('PG host 5432:', 'OPEN' if r==0 else 'CLOSED'); s.close()"
python3 -c "import socket; s=socket.socket(); r=s.connect_ex(('localhost',6379)); print('Redis host 6379:', 'OPEN' if r==0 else 'CLOSED'); s.close()"
```

## Expected Results

| Check | Expected | Blocker Resolved |
|---|---|---|
| Backend + Frontend share network | ✅ `docker network inspect` shows both | BUG-45-001 |
| Backend port 8000 published | ✅ `curl localhost:8000/...` → 200 | BUG-45-005 |
| Backend→DB internal | ✅ asyncpg connect works | N/A (already worked) |
| Backend→Redis internal | ✅ redis ping works | N/A (already worked) |
| Frontend proxy to backend | ✅ `curl localhost:3000/api/v1/health` → 200 | BUG-45-001 |
| GET /json-sources auth | ✅ 401/403 (not 200) | OA-01 runtime active |

## Rollback

N/A — this batch is read-only verification. If verification fails, rollback is Batch A's rollback (restore previous image tags + restart containers).

## Verification Evidence (at execution time)

- [ ] `docker compose -p newsintel ps` output
- [ ] `docker network inspect` showing frontend+backend co-resident
- [ ] `curl localhost:8000/api/v1/health` JSON output
- [ ] `curl localhost:3000/api/v1/health` JSON output (proxied)
- [ ] Backend exec DB/Redis ping outputs
- [ ] `curl localhost:8000/api/v1/json-sources` → 401 or 403 (OA-01 working)

## Notes

- Host PostgreSQL (5432) and Redis (6379) are separate from the Docker containers; they are **not** part of the connectivity check for container-to-container traffic.
- No credentials, DB data, or migrations touched.

---

*Batch C prepared, not executed. No commands run in PART47.*
