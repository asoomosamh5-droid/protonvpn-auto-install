# ABBAD INTEL — FASTTRACK: Current State

## Project Identity

| Field | Value |
|---|---|
| Project root | `/home/null/التنزيلات/عباد/` |
| Docs path | `docs/` |
| Sibling dir | `/home/null/التنزيلات/عباد/` — NOT authoritative |
| Another sibling | `/home/null/التنزيلات/عباد/` — NOT authoritative |
| Git repo | No `.git` directory (git commands fail with "not a git repository") |
| Architecture | Next.js/TypeScript (frontend) + Python/FastAPI (backend) + PostgreSQL + Redis + Nginx + Ollama (host) |
| Compose projects | `newsintel-pro` (dev, `docker-compose.yml`) + `newsintel` (prod, `docker-compose.local-prod.yml` + `docker-compose.prod.yml`) |

---

## Fixed Defects (Source-Correct)

| Defect | Status | Evidence |
|---|---|---|
| `json_sources.py`: missing `log_action` import | FIXED in source | Line 32: `from app.services.audit import log_action` present; all 5 call sites (lines 225, 308, 329, 349) resolve |
| `json_sources.py`: undefined variable `k` in `test_json_source` | FIXED in source | Line 352: `user_agent=request.headers.get("user-agent")` — direct header call, no undefined var |
| `json_sources.py`: `auth_config` exposure in `JSONSourceRead` | FIXED in source | Schema (lines 82-104) has NO `auth_config` field; `_from_source()` (lines 106-131) maps only `auth_configured=bool(cfg.get("auth_config", {}))` |
| `json_sources.py`: `method` / `auth_type` not enum-validated | FIXED in source | `JSONSourceCreate` (lines 43, 45) uses `Literal["GET","POST"]` and `Literal["bearer","basic","api_key"]`; same for `JSONSourceUpdate` (lines 68, 70) |
| Frontend `api.ts`: `auth_config: Record<string,string>` type | FIXED in source | `JSONSourceRead` interface includes `auth_configured: boolean`; no page reads `.auth_config` (PART43 verified) |
| OA-01: `json-sources:read` permission missing | FIXED in source (not deployed) | `ROLE_PERMISSIONS` (deps.py:86, 92, 96, 99) includes `json-sources:read` for ADMIN/EDITOR/ANALYST/VIEWER; `list_json_sources` (line 139) and `get_json_source` (line 238) both depend on `require_permission("json-sources:read")` |
| JSON connector not registered in source | FIXED in source | `ConnectorRegistry.list_available()` returns `['gdelt', 'newsapi', 'rss', 'reddit', 'telegram', 'tiktok', 'x', 'twitter', 'youtube', 'meta', 'facebook', 'instagram', 'json']` — `JSON_REGISTERED: True` |

---

## Unfixed Defects (Open)

| Defect | Severity | Location | Root Cause |
|---|---|---|---|
| Frontend/backend Docker network mismatch | P0 | Runtime only | Dev project (`newsintel-pro`, network `newsintel-pro_newsintel_net`) and prod project (`newsintel`, networks `newsintel_edge`/`newsintel_data`) started from different contexts; frontend cannot resolve backend service name → all browser API calls fail (500 via proxy) |
| Backend image stale (lacks PART38-44 + OA-01 + JSON connector) | P0 | Runtime only | Running image `newsintel-backend:latest` = `sha256:461e39680a5d` built 2026-12-10; source has PART38 json connector, PART39 fixes, PART43 redaction+enum, OA-01 read permission, JSON E2E fixes — ALL ABSENT in running image |
| JSON connector not registered in running backend | P0 | Runtime only | Same as above; backend log: "No connector registered for source type 'json'" |
| Nginx exited (missing TLS certs) | P1 | Runtime only | `infrastructure/nginx.production.conf` requires `/etc/nginx/tls/fullchain.pem` + `privkey.pem`; no certs provisioned; container Exited (127) 2 days ago |
| Backend/DB/Redis ports not host-published | P1 | Runtime only | Running backend has `Ports: {"8000/tcp":null}` (no host binding); DB on 5432 internal only; host curl to :8000/:5432/:6379 refused |
| Frontend image stale (PART43 type fix absent) | P1 | Runtime only | Running frontend `newsintel-pro-frontend` = `sha256:fd309524a855` predates PART43 `auth_configured` type fix; source is correct |
| All JSON Source mutations return 403 for all roles | P1 | Source (RBAC) | `ROLE_PERMISSIONS` lacks `json-sources:create/update/delete/test/preview` (OA-02) and `json-sources:mutate` (never granted); endpoints declare these perms but no role holds them → always 403. Requires OA-02 approval |
| Ollama production model OOM (`qwen2.5:7b`) | P2 | Config | Configured model too large for host RAM (~2.3 GiB available); `llama3.2:3b` recommended but not switched (requires operator approval) |
| pgvector unavailable | P2 | DB/schema | Extension not installed; split Alembic heads (`p40camera001`, `p41scene001`) unmerged; current `p27alert001`. Semantic search NOT operational |
| No live provider keys configured | P2 | Config | All provider API keys empty; `auth_config` empty; no public feeds configured. Live ingestion from external providers BLOCKED |
| DB-dependent tests fail without reachable PostgreSQL | P2 | Test infra | 200/306 source tests pass; 56 failed + 81 errors due to `ConnectionRefusedError` to 127.0.0.1:5433 (host port not published). DB-backed tests (JSON E2E, camera/satellite batches) cannot run in this environment |
| Pydantic V1 `@validator` deprecation (json_sources.py:56) | P3 | Source | `@validator("endpoint")` is Pydantic V1 style; works but emits deprecation warning. Migration to `@field_validator` is a safe source fix (not OA-gated) |

---

## Partially Implemented Features

| Feature | Source Status | Runtime Status | Blocker |
|---|---|---|---|
| JSON Source management UI | Complete (PART41: 36/36 Jest, tsc 0 errors, build success) | Page renders but mutations 403; reads blocked by network mismatch | OA-02 + image rebuild |
| JSON connector ingestion | Complete (13 connectors including `json`) | NOT in running image | OA-06/OA-07 |
| Secret redaction (`auth_config` → `auth_configured`) | Complete (PART43) | NOT in running image | OA-06/OA-07 |
| Enum validation (`method`, `auth_type`) | Complete (PART43) | NOT in running image | OA-06/OA-07 |
| OA-01 read protection | Complete (source + 13/13 tests) | NOT in running image | OA-06/OA-07 |
| MapLibre + markers | Complete (source) | Frontend renders; data loading blocked by network | BUG-45-001 unified startup |
| Camera persistence | Complete (source, PART34-35) | BLOCKED — DB not reachable from host | Host port publication (compose) |
| Satellite persistence | Complete (source, PART35) | BLOCKED — DB not reachable from host | Host port publication (compose) |
| AI chat/processing | Complete (source) | BLOCKED — model OOM + connectivity unverified | Operator model approval |
| Search (keyword/Arabic/English) | Complete (source) | BLOCKED — DB not reachable from host | Host port publication |
| Alerts + correlation | Complete (source) | BLOCKED — DB not reachable from host | Host port publication |
| AuthGate (login-first) | Complete (PART22) | Active in running backend (401 verified) | Frontend login flow must work after network fix |
| Rate limiting | NOT implemented | NOT in source | OA-04 |
| CSRF protection | NOT implemented | NOT in source | OA-05 |
| Wildcard RBAC (`json-sources:*`) | NOT implemented | NOT in source | OA-03 |

---

## Runtime Blockers

| Blocker | Evidence | Affected |
|---|---|---|
| Docker network mismatch (dev vs prod projects) | `docker ps`: frontend on `newsintel-pro_network`, backend on `newsintel_edge`; `curl http://localhost:3000` → 200 (page loads) but API proxy → 500 | All frontend API calls fail |
| Nginx exited | `docker ps -a`: `newsintel_nginx` Exited (127) 2 days ago; no TLS certs | HTTPS edge routing unavailable; loopback 8080/8443 unreachable |
| No host-published ports (backend/DB/Redis) | `curl http://localhost:8000` → 000; `curl http://127.0.0.1:5433` → 000 | Host tooling, DB-backed tests, external health checks |
| Stale images | Backend `461e39680a5d`, frontend `fd309524a855` — both predate PART38-44 source fixes | All source fixes inactive in production |

---

## Configuration Blockers

| Blocker | Evidence |
|---|---|
| Production model `qwen2.5:7b` OOM | PART40: doesn't fit RAM; `llama3.2:3b` available on host but not switched |
| No provider credentials | All API keys empty (PART40/42); live collection blocked |
| TLS certs missing | `infrastructure/nginx.production.conf` requires `./certs/fullchain.pem` + `privkey.pem`; none present |
| pgvector extension missing | DB has no `vector` extension; Alembic heads split |

---

## Security Blockers

| Blocker | Status |
|---|---|
| `auth_config` exposed in API responses | FIXED in source (PART43); runtime still exposes (stale image) |
| RBAC: no `json-sources:*` permissions | OA-01 fixed (read); OA-02 pending (mutations) |
| No rate limiting | OA-04 pending |
| No CSRF protection | OA-05 pending |
| `auth_config` may remain in DB | OA-08 pending (DB purge) |
| SSRF on JSON endpoints | PROTECTED (source verified) |
| Frontend secret display | PROTECTED (no `.auth_config` read in page.tsx) |

---

## Missing External Credentials

| Provider | Code | Credentials | Status |
|---|---|---|---|
| NewsAPI | Present | NOT configured | NOT_CONFIGURED |
| GDELT | Present | Free (no key needed) | CODE_READY (untested live) |
| RSS | Present | Free (URL-based) | CODE_READY (untested live) |
| Reddit | Present | NOT configured | NOT_CONFIGURED |
| Telegram | Present | NOT configured | NOT_CONFIGURED |
| TikTok | Present | NOT configured | NOT_CONFIGURED |
| X/Twitter | Present | NOT configured | NOT_CONFIGURED |
| YouTube | Present | NOT configured | NOT_CONFIGURED |
| Meta/Facebook/Instagram | Present | NOT configured | NOT_CONFIGURED |
| JSON custom endpoints | Present | Per-source `auth_config` | CODE_READY (no sources configured) |

---

## Features That Cannot Work Without External Providers

- **Live news collection** from NewsAPI, Reddit, Telegram, TikTok, X, YouTube, Meta — all require operator-provisioned API keys/tokens. Code exists; credentials absent.
- **Real camera feeds** — provider registry exists; no live camera provider configured with real credentials.
- **Real satellite imagery** — provider registry exists; no live imagery provider configured.
- **AI semantic search** (embedding-based) — requires pgvector extension + merged Alembic heads + model switch.
- **AI chat/processing** — requires Ollama model that fits host RAM (`llama3.2:3b` recommended; operator approval required).

---

## Features Source-Complete But Not Active in Runtime

| Feature | Source Evidence | Runtime Evidence |
|---|---|---|
| JSON connector (`app/connectors/json.py`) | Registered in `ConnectorRegistry` (verified: `'json' in available`) | Backend log: "No connector registered for source type 'json'" |
| Secret redaction (`JSONSourceRead._from_source`) | `auth_configured=bool(...)`; no `auth_config` field | Running image predates PART43; `auth_config` would be exposed |
| Enum validation (`Literal["GET","POST"]`) | Lines 43, 45, 68, 70 | Running image accepts any string |
| OA-01 read permission | `ROLE_PERMISSIONS` includes `json-sources:read` all roles; endpoints depend on it | Running image: GET endpoints public (AuthGate still requires token, but no permission check) |
| Camera persistence (`_persist_camera_item`) | PART39 fix in source | Running image lacks fix |
| Satellite `[*]` wildcard + metadata preservation | PART39 fix in source | Running image lacks fix |
| Frontend `auth_configured` type | PART43 fix in `api.ts` (line 536+) | Running frontend image `fd309524a855` predates fix |
| Ingestion scheduler intervals | Source complete | Scheduler runs but json type fails (connector missing) |

---

## OA Status Summary

| OA | Title | Status |
|---|---|---|
| OA-01 | `json-sources:read` + GET auth | IMPLEMENTED (source); runtime activation pending OA-06/OA-07 |
| OA-02 | Granular create/update/delete/test/preview | PENDING (review complete; recommended APPROVE) |
| OA-03 | Wildcard `json-sources:*` | PENDING |
| OA-04 | Rate limiting middleware | PENDING |
| OA-05 | CSRF protection | PENDING |
| OA-06 | Rebuild backend image | PENDING |
| OA-07 | Restart production backend | PENDING |
| OA-08 | Purge `auth_config` from DB | PENDING |
| OA-09 | Auth on GET endpoints | PENDING (superseded by OA-01 implementation) |
| OA-10 | Nginx/CORS for rate limiting | PENDING |

---
*Document generated 2026-12-12. No source code modifications performed in this FASTTRACK session.*
