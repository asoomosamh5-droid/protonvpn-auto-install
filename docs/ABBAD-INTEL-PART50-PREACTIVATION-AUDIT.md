# ABBAD INTEL — PART50: Pre-Activation Audit

**Date:** 2026-12-13
**Phase:** PART50 — OA-07 Execution (Unified Docker Compose Topology + Local Service Activation)
**Scope:** Read-only inventory before any changes. No commands executed that modify state.

---

## 1. Docker Daemon Status

| Item | Value |
|---|---|
| Server version | 29.10.1 |
| Compose version | v5.8.1 |
| Daemon | Running |

---

## 2. Existing Containers

| Container | Image ID (short) | Status | Networks | Host Ports |
|---|---|---|---|---|
| `newsintel_frontend` | `fd309524a855` (newsintel-pro-frontend:latest) | Up 2 days (healthy) | `newsintel-pro_newsintel_net` only | `0.0.0.0:3000`, `[::]:3000` |
| `newsintel_backend` | `461e39680a5d` (newsintel-backend:latest) | Up 29 hours (healthy) | `newsintel_data`, `newsintel_edge` | None (no host ports) |
| `newsintel_nginx` | `6769dc3a703c` (nginx:1.27-alpine) | Exited (127) 2 days ago | `newsintel_edge` | None |
| `newsintel_db` | `1041b4d17c2e` (postgres:16-alpine) | Up 3 days (healthy) | `newsintel_data` | None (`5432/tcp:[]`) |
| `newsintel_redis` | `bb8953020f659` (redis:7-alpine) | Up 3 days (healthy) | `newsintel_data` | None |

**BUG-45-001 confirmed**: Frontend (`newsintel-pro_newsintel_net`) and backend (`newsintel_data` + `newsintel_edge`) share zero networks. Frontend→backend direct traffic through Docker network is impossible.

**BUG-45-005 confirmed**: Backend has no host-published port. Frontend has `0.0.0.0:3000` published.

---

## 3. OA-06 Candidate Images

| Image | ID | Short ID |
|---|---|---|
| `newsintel-backend:oa06-candidate-20261212` | `sha256:9d602834064e...` | `9d602834064e` |
| `newsintel-frontend:oa06-candidate-20261212` | `sha256:1a65b5ead39e...` | `1a65b5ead39e` |

Also present: `newsintel-pro-frontend:latest` (`fd309524a855`), `newsintel-backend:latest` (`461e39680a5d`), `newsintel-pro-backend:latest` (`550182497ce0`), `newsintel-frontend:latest` (`71033c398ad8`).

---

## 4. Docker Compose Files

| File | Project Name | Services | Notes |
|---|---|---|---|
| `docker-compose.yml` | `newsintel-pro` | db, redis, backend, frontend, nginx | Dev topology: all on single `newsintel_net`; backend builds from `./backend`; frontend builds from `./frontend`; db publishes `127.0.0.1:5433`, redis `127.0.0.1:6380`, backend `8000:8000`, frontend `3000:3000`, nginx `8080:80` |
| `docker-compose.local-prod.yml` | `newsintel` (via `-p newsintel`) | db, redis, backend, frontend, nginx | Local-prod overlay: split `edge`/`data` networks; NO host ports except nginx `127.0.0.1:8080`; explicit volume names `newsintel_postgres_data` / `newsintel_redis_data`; nginx uses `nginx.local.conf`; redis requires auth |
| `docker-compose.prod.yml` | — | — | HTTPS production (not used; TLS certs missing) |

**Current running topology** is a mix:
- Frontend container created by dev project `newsintel-pro` (`newsintel-pro_newsintel_net`)
- Backend + db + redis + nginx created by prod/local-prod project `newsintel` (`newsintel_edge` + `newsintel_data`)

This split is the root cause of BUG-45-001.

---

## 5. Docker Networks

| Network | Driver | Internal | Members |
|---|---|---|---|
| `newsintel-pro_newsintel_net` | bridge | No | `newsintel_frontend` only |
| `newsintel_data` | bridge | Yes (internal: true) | `newsintel_backend`, `newsintel_db`, `newsintel_redis` |
| `newsintel_edge` | bridge | No | `newsintel_backend` only (nginx exited) |
| `newsintel_newsintel_net` | bridge | — | Empty (pre-created for OA-07 unified project) |

---

## 6. PostgreSQL

| Item | Value |
|---|---|
| Container | `newsintel_db` |
| Image | `postgres:16-alpine` (`1041b4d17c2e`) |
| Status | Up 3 days (healthy) |
| Healthcheck | `pg_isready` (defined in compose) |
| Network | `newsintel_data` only (internal) |
| Host ports | None (no publication) |
| Volume | `newsintel_postgres_data` → `/var/lib/postgresql/data` ✅ |
| Database name | `newsintel` (from `.env` POSTGRES_DB) |

**Volume preservation verified**: `newsintel_postgres_data` mountpoint `/var/lib/docker/volumes/newsintel_postgres_data/_data`. No other volume is mounted on db.

---

## 7. Redis

| Item | Value |
|---|---|
| Container | `newsintel_redis` |
| Image | `redis:7-alpine` (`bb8953020f659`) |
| Status | Up 3 days (healthy) |
| Healthcheck | `redis-cli ping` |
| Network | `newsintel_data` only |
| Host ports | None |
| Volume | `newsintel_redis_data` → `/data` ✅ |

**Note**: Current running redis container was started WITHOUT `--requirepass` (dev mode via `docker-compose.yml` or manual). The local-prod overlay would add auth at restart — OA-07 will preserve existing auth state (no password) to avoid breaking existing data connections. Volume `newsintel_redis_data` preserved.

---

## 8. Backend Configuration

| Item | Value |
|---|---|
| Container | `newsintel_backend` |
| Current image | `newsintel-backend:latest` (`461e39680a5d`) |
| Target image | `newsintel-backend:oa06-candidate-20261212` (`9d602834064e`) |
| Networks | `newsintel_data` (172.20.0.4), `newsintel_edge` (172.19.0.2) |
| Host ports | None |
| Env file | `.env` (dev defaults: `ENVIRONMENT=development`, `DEBUG=true`, dev secret key) |
| DB/Redis hosts | `db:5432`, `redis:6379` (via Compose env) |
| Health | `GET /api/v1/health` → 200 (logs confirm continuous health pings) |
| Mounts | None (no bind mounts) |

Backend currently healthy but unreachable from frontend (different networks) and from host browser (no port publication).

---

## 9. Frontend Configuration

| Item | Value |
|---|---|
| Container | `newsintel_frontend` |
| Current image | `newsintel-pro-frontend:latest` (`fd309524a855`) |
| Target image | `newsintel-frontend:oa06-candidate-20261212` (`1a65b5ead39e`) |
| Network | `newsintel-pro_newsintel_net` only (172.21.0.2) |
| Host ports | `0.0.0.0:3000` |
| Env | `NEXT_PUBLIC_API_URL=http://localhost:8000` (build arg + runtime env in dev compose) |
| Mounts | None |
| Logs | Repeated `ECONNREFUSED 127.0.0.1:8000` / `::1:8000` — frontend cannot reach backend at localhost:8000 inside container (backend not on same network, and localhost:8000 inside frontend container is itself) |

---

## 10. Nginx Configuration and Failure Root Cause

| Item | Value |
|---|---|
| Container | `newsintel_nginx` (`6769dc3a703c`, nginx:1.27-alpine) |
| Status | Exited (127) |
| Exit error | `failed to create shim task: OCI runtime create failed: runc create failed: unable to start container process: error during container init: error mounting "/home/null/التنزيلات/عبده/infrastructure/nginx.local.conf" to rootfs at "/etc/nginx/conf.d/default.conf": mount src=..., dstFd=/proc/thread-self/fd/14, flags=MS_BIND|MS_REC: not a directory: Are you trying to mount a directory onto a file (or vice-versa)?` |
| Mount source | `/home/null/التنزيلات/عبده/infrastructure/nginx.local.conf` (wrong directory — `عبده` ≠ `عباد`) |
| Mount destination | `/etc/nginx/conf.d/default.conf` |
| Root cause | **Incorrect mount path**: container was created with compose project dir `/home/null/التنزيلات/عبده` (empty stub dir with a single `infrastructure/nginx.local.conf` file) instead of `/home/null/التنزيلات/عباد`. The stub file exists but the bind-mount source resolved to a directory vs file mismatch at recreate time. |
| TLS certs | `./certs/` directory does NOT exist — HTTPS impossible without I1 |
| Config file (correct) | `/home/null/التنزيلات/عباد/infrastructure/nginx.local.conf` — local HTTP only, no TLS, binds `127.0.0.1:8080` via compose overlay |
| Nginx logs (historical) | Successful proxying on 2026-12-10 (frontend chunks 200, API 200s), then upstream timeouts/502s after frontend container was replaced on a different network, then SIGQUIT graceful shutdown, then exit 127 on next start attempt due to mount error |

**Nginx handling in OA-07**: Per PART49 plan, nginx remains **not started** in local launch (direct frontend `:3000` + backend `:8000` published). This avoids the mount-path bug entirely and matches "local HTTP only" scope. Nginx activation with corrected path is deferred to a future OA-10 approval.

---

## 11. Existing Ports and Conflicts

| Host Port | Bound By | Status |
|---|---|---|
| 3000 | `newsintel_frontend` (`0.0.0.0:3000`, `[::]:3000`) | In use — frontend will need this port freed before recreate |
| 8000 | — (backend not published) | **Free** ✅ |
| 8080 | — (nginx exited) | Free |
| 5432 (host) | Host-native PostgreSQL (`127.0.0.1:5432` via ss) | Not our container; internal DB port 5432 is container-only |
| 6379 (host) | Host-native Redis (`127.0.0.1:6379` via ss) | Not our container |

**Port conflict check**: 8000 is free. 3000 is occupied by current frontend — must be freed by stopping old frontend container before starting new one.

---

## 12. TLS Certificate Availability

| Path | Exists |
|---|---|
| `/home/null/التنزيلات/عباد/certs/` | ❌ No such file or directory |

No TLS certificates. HTTPS not possible. Local HTTP only (OA-07 scope).

---

## 13. Environment Variable Names (redacted)

### `.env` (dev, currently used by backend)
`PROJECT_NAME, ENVIRONMENT, DEBUG, LOG_LEVEL, SECRET_KEY, ALGORITHM, ACCESS_TOKEN_EXPIRE_MINUTES, REFRESH_TOKEN_EXPIRE_MINUTES, POSTGRES_USER, POSTGRES_PASSWORD, POSTGRES_DB, POSTGRES_HOST, POSTGRES_PORT, POSTGRES_HOST_PORT, REDIS_HOST, REDIS_PORT, REDIS_PASSWORD (empty), REDIS_HOST_PORT, FRONTEND_URL, NEXT_PUBLIC_API_URL, GDELT_BASE_URL, NEWSAPI_KEY (empty), X_BEARER_TOKEN (empty), REDDIT_CLIENT_ID (empty), REDDIT_CLIENT_SECRET (empty), YOUTUBE_API_KEY (empty), OPENAI_API_KEY (empty), OPENAI_BASE_URL, OPENAI_MODEL, OLLAMA_ENABLED, OLLAMA_BASE_URL, OLLAMA_MODEL, AI_PROVIDER, AI_TIMEOUT_SECONDS, AI_MAX_TOKENS, AI_JOB_BATCH_SIZE, AI_WORKER_CONCURRENCY, AI_MAX_ATTEMPTS`

Values redacted per instructions. Notable: provider API keys empty (I3 unconfigured); `OLLAMA_MODEL=qwen2.5:7b` (OOM risk per prior reports, M1 not in OA-07 scope).

### `.env.production.local` (local-prod template, values present but redacted)
Contains generated secrets (SECRET_KEY, POSTGRES_PASSWORD, REDIS_PASSWORD, etc.). **Not used** in OA-07 local launch per PART49 plan (dev defaults acceptable). Documented for future public launch.

---

## 14. Volume Inventory

| Volume | Mountpoint | Used By |
|---|---|---|
| `newsintel_postgres_data` | `/var/lib/docker/volumes/newsintel_postgres_data/_data` | `newsintel_db:/var/lib/postgresql/data` ✅ |
| `newsintel_redis_data` | `/var/lib/docker/volumes/newsintel_redis_data/_data` | `newsintel_redis:/data` ✅ |
| `newsintel-pro_postgres_data` | (dev project, unused by running containers) | — |
| `newsintel-pro_redis_data` | (dev project, unused) | — |
| 8× anonymous (`2bf316c8...`, etc.) | various | Unrelated/other projects |

**Preservation rule**: OA-07 unified compose will use explicit volume names `newsintel_postgres_data` and `newsintel_redis_data` via `volumes: { postgres_data: { name: newsintel_postgres_data }, redis_data: { name: newsintel_redis_data } }` — identical to local-prod overlay pattern. No `down -v`, no rename, no recreate of volumes.

---

## 15. Pre-Flight Summary

| Check | Result |
|---|---|
| Candidate images present | ✅ Both OA-06 images exist with correct IDs |
| DB volume identifiable | ✅ `newsintel_postgres_data` mounted on running db |
| Redis volume identifiable | ✅ `newsintel_redis_data` mounted on running redis |
| Backend health (current) | ✅ 200 on `/api/v1/health` (continuous in logs) |
| Frontend→backend connectivity | ❌ Broken (BUG-45-001: zero shared networks; frontend logs ECONNREFUSED) |
| Backend host port | ❌ Not published (BUG-45-005); port 8000 free on host ✅ |
| Frontend host port | ✅ `0.0.0.0:3000` published |
| Nginx | ❌ Exited 127 — wrong mount source dir (`عبده` stub); deferred per plan |
| TLS certs | ❌ Missing (`./certs/` absent) — HTTP only |
| Provider keys | ❌ Empty (I3) — free providers (RSS/GDELT) only |
| Port 8000 conflict | ✅ Free |
| Port 3000 conflict | ⚠️ Occupied by old frontend — freed by `down` (no `-v`) |

**Conclusion**: Safe to proceed with OA-07 unified topology activation. All data volumes confidently identified and preservable.

---

*Pre-activation audit complete. No state modified.*
