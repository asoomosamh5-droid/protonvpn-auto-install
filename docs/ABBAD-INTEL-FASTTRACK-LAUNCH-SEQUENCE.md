# ABBAD INTEL — FASTTRACK: Launch Sequence

## Overview

This is the **minimum viable launch sequence** — the ordered set of actions required to bring ABBAD INTEL from current state to launch-ready. Items are classified:

- **SAFE** — Source-code or config changes that do not require external state (can be implemented within this session)
- **APPROVAL** — Operator actions requiring explicit instruction (not initiated without approval)
- **RUNTIME** — Docker compose / container / network changes (blocked by OA-06/OA-07 per prohibitions)
- **DB** — Database schema/migration actions (prohibited without OA-08 approval)
- **CREDENTIALS** — Provider/API key configuration (operator-provided)
- **SMOKE** — Post-launch verification tests

All runtime compose/restart/rebuild actions require **OA-06** (image rebuild) + **OA-07** (container restart) per OA-02 decision (recommended APPROVE). No production deployment, Docker restart, image replacement, `.env` change, or RBAC change may occur without explicit operator instruction.

---

## Phase 0: Pre-Launch Prerequisites (Operator-Provided)

| # | Action | Approval | Status |
|---|---|---|---|
| P0.1 | Place real TLS certificates at `./certs/fullchain.pem` + `./certs/privkey.pem` | OA-10 | NOT_STARTED |
| P0.2 | Configure production domain in `nginx.production.conf` (replace `newsintel.example.com`) | OA-10 | NOT_STARTED |
| P0.3 | Set production `environment: production`, `debug: false` in `.env.production` + `app/core/config.py` env override | OA-01/OA-06 | NOT_STARTED |
| P0.4 | Provide production API keys for all NOT_CONFIGURED providers: NewsAPI, Reddit, Telegram, TikTok, X, YouTube, Meta/Facebook/Instagram | OA-06/OA-07 | NOT_STARTED |
| P0.5 | Set production `secret_key` (32+ random chars) in `.env.production` | OA-06 | NOT_STARTED |

---

## Phase 1: Infrastructure Fixes (Requires OA-06/OA-07)

| # | Action | Classification | Required Approval |
|---|---|---|---|
| 1.1 | **Unify compose project**: `docker compose -p newsintel -f docker-compose.yml -f docker-compose.local-prod.yml -f docker-compose.prod.yml up -d` (single project = single network, frontend+backend share) | RUNTIME | OA-06 + OA-07 |
| 1.2 | **Rebuild backend image** from current source: `docker compose -p newsintel build backend` (includes all PART38-44 fixes + OA-01 + FIX-45-001/002) | RUNTIME | OA-06 |
| 1.3 | **Rebuild frontend image** from current source: `docker compose -p newsintel build frontend` (includes PART43 auth_configured type fix) | RUNTIME | OA-06 |
| 1.4 | **Publish host ports** as intended in overrides: backend `8000:8000`, DB `5432:5432` (127.0.0.1), Redis `6379:6379` (127.0.0.1) — use `docker-compose.local-prod.yml` intended overrides | RUNTIME | OA-06 + OA-07 |
| 1.5 | **Restart nginx** after TLS cert placement: `docker compose -p newsintel restart nginx` or `docker compose -p newsintel up -d nginx` | RUNTIME | OA-06 + OA-07 |
| 1.6 | **Switch Ollama model** from `qwen2.5:7b` to `llama3.2:3b` in env config (operator decision; OOM on 7b) | RUNTIME | Operator approval (OA) |

---

## Phase 2: Source Changes (Safe — No Runtime Restart Required)

| # | Action | Classification | Required Approval |
|---|---|---|---|
| 2.1 | **Verify OA-01 RBAC**: All 13/13 json-sources tests pass; `from app.main import app` PASS; `JSON_REGISTERED: True` in ConnectorRegistry; 8 endpoints registered | SAFE | None (already verified) |
| 2.2 | **Verify OA-02 RBAC additions**: Add `json-sources:mutate`, `test`, `preview` to ROLE_PERMISSIONS in `app/api/deps.py` (ADMIN + EDITOR for mutate; ADMIN for test/preview) — **DO NOT IMPLEMENT without OA-02 operator decision** (recommended APPROVE) | APPROVAL | OA-02 operator decision |
| 2.3 | **Fix CORS origins**: Update `backend_cors_origins` in config to include production domain | SAFE | After P0.3 |
| 2.4 | **Set `trust_proxy_headers: True`** in production config if nginx sits in front (rate limiter will then use X-Forwarded-For) | SAFE | After P0.3 |

---

## Phase 3: Provider Credential Configuration (Requires Keys from Operator)

| # | Action | Classification | Required Approval |
|---|---|---|---|
| 3.1 | Configure **GDELT** ingestion (no key needed) — once network (1.1) and backend (1.2) are running, GDELT collection should start automatically | CREDIENTIALS | After 1.1, 1.2 |
| 3.2 | Configure **RSS** feed URLs — add RSS source via JSON Source UI or API with `auth_config: {}`, desired `endpoint` (feed URL) | CREDIENTIALS | After 1.1 |
| 3.3 | Configure remaining 10 providers with operator-provided keys/tokens (NewsAPI, Reddit, Telegram, TikTok, X, YouTube, Meta/Facebook/Instagram) — each via JSON Source `auth_config` field or `.env.production` provider keys | CREDIENTIALS | After P0.4 |
| 3.4 | Validate provider collection via `POST /json-sources/{id}/test` or `POST /json-sources/{id}/preview` (requires OA-02 granular permissions + OA-06/OA-07 runtime activation) | CREDIENTIALS+SMOKE | After 3.2+3.3 |

---

## Phase 4: Database / Schema Actions (Prohibited Without OA-08)

| # | Action | Classification | Required Approval |
|---|---|---|---|
| 4.1 | **Merge split alembic heads** (`p40camera001`, `p41scene001` into base) — *prohibited without OA-08* | DB | OA-08 |
| 4.2 | **Install pgvector extension** on PostgreSQL — *prohibited without OA-08* | DB | OA-08 |
| 4.3 | **Add vector indexes** on news/source embeddings — *prohibited without OA-08* | DB | OA-08 |

---

## Phase 5: Post-Launch Smoke Tests (Execute After All Above Complete)

| # | Action | Classification |
|---|---|---|
| 5.1 | **Frontend health**: `GET https://<domain>/` → 200 (via nginx) + frontend serves | SMOKE |
| 5.2 | **Backend health**: `GET https://<domain>/api/v1/health` → 200 (via nginx proxy to backend) | SMOKE |
| 5.3 | **JSON Source list**: `GET /api/v1/json-sources` → 200; read access works for all 4 roles | SMOKE |
| 5.4 | **JSON Source mutate**: `POST /api/v1/json-sources` → 201 with `json-sources:mutate` permission (ADMIN/EDITOR) — **pending OA-02** | SMOKE |
| 5.5 | **JSON Source test**: `POST /api/v1/json-sources/{id}/test` → connectivity result with valid credentials (requires OA-02 + provider keys) | SMOKE |
| 5.6 | **JSON Source preview**: `POST /api/v1/json-sources/{id}/preview` → parsed records (requires OA-02 + provider keys) | SMOKE |
| 5.7 | **Rate limiting**: `/api/v1/auth/login` brute-force throttled at 10/min; expensive endpoints at 30/min | SMOKE |
| 5.8 | **CORS**: `Origin: https://<domain>` allowed; `withCredentials` works | SMOKE |
| 5.9 | **Security headers**: `x-content-type-options: nosniff`; `x-frame-options: DENY`; CSP header present in responses | SMOKE |
| 5.10 | **Ollama AI**: `/api/v1/ai/chat` with `llama3.2:3b` available (or `gpt-4o-mini` via OpenAI key) | SMOKE |
| 5.11 | **Provider collection**: at least GDELT + RSS returning live data; remaining providers require their keys to be active | SMOKE |

---

## Sequence Diagram

```mermaid
sequenceDiagram
    participant Operator
    participant Docker
    participant Backend
    participant Frontend
    participant Nginx
    participant DB
    participant Redis

    Operator->>+Docker: P0.1-P0.5 (certs, env, keys)
    Docker-->>-Operator: Confirm certs placed, env set
    Operator->>+Docker: 1.1 Unify compose (single project newsintel)
    Docker->>+Backend: Build + start unified network
    Docker->>+Frontend: Build + start unified network
    Docker->>+Nginx: Start with TLS certs
    Docker->>+DB/Redis: Start + publish 127.0.0.1 ports
    Backend-->>-Operator: Health OK (unified net)
    Frontend-->>-Operator: Health OK (unified net)
    Nginx-->>-Operator: HTTPS 443 listening
    Operator->>+Docker: 1.2 Rebuild backend image
    Docker->>+Backend: New image from source
    Operator->>+Docker: 1.5 Restart nginx
    Docker->>+Nginx: TLS + proxy_pass http://backend:8000
    Operator->>+Docker: 3.1-3.4 Add provider credentials
    Backend->>+Redis/Scheduler: Start collection (GDELT/RSS free)
    Operator->>+Docker: 5.1-5.11 Run smoke tests
    Smoke-->>-Operator: All green → LAUNCH READY
```

---

## Launch Readiness Checklist

| Item | Done | Required Before Launch |
|---|---|---|
| OA-01 source implementation intact | ✅ (13/13 tests pass; endpoints registered) | — |
| OA-02 RBAC granular permissions approved | ❌ (pending operator decision; recommended APPROVE) | Required for all source mutations/test/preview |
| OA-06 image rebuild | ❌ (pending; requires OA-02 + operator) | Required to activate all source fixes in runtime |
| OA-07 container restart | ❌ (pending; requires OA-06) | Required after OA-06 |
| TLS certs at `./certs/` | ❌ (missing; nginx Exited 127) | Required for HTTPS edge |
| Unified compose project (single network) | ❌ (frontend/backend on different networks) | Required for frontend→backend connectivity |
| Backend image rebuilt from current source | ❌ (stale `461e39680a5d` predates all fixes) | Required for PART38-44 + OA-01 + FIX-45 fixes |
| Frontend image rebuilt from current source | ❌ (stale `fd309524a855` predates PART43 fix) | Required for PART43 type fix |
| Host ports published (backend 8000, DB 5432, Redis 6379) | ❌ (internal only) | Required for host access + test execution |
| Provider API keys configured | ❌ (empty/default) | Required for live provider ingestion |
| `secret_key` production value | ❌ (dev default) | Required for `validate_runtime_settings` in prod |
| `environment: production`, `debug: false` | ❌ (currently development) | Required for `validate_runtime_settings` to block insecure defaults |
| CORS origins include production domain | ❌ (localhost only) | Required for production frontend access |
| Nginx running with TLS | ❌ (Exited 127) | Required for HTTPS edge routing |

**Launch Ready**: 0 of 14 items complete. **All infrastructure items require operator approval (OA-06/OA-07/OA-10)**. **Source-side items verified at code level only**.

---

## Key Dependencies (Do Not Reorder)

1. **TLS certs (P0.1)** → Nginx can start → HTTPS edge → all HTTPS-dependent features
2. **Unified compose (1.1)** → Frontend↔backend network fix → all API calls work
3. **Backend image rebuild (1.2)** → Source fixes activate (PART38-44 + OA-01 + FIX-45) → JSON connector, redaction, enums, OA-01 perms
4. **Publish host ports (1.4)** → Host can reach backend → test execution, health checks
5. **OA-02 RBAC approval (2.2)** → `json-sources:mutate/test/preview` works for authorized roles
6. **Provider keys (3.3)** → Live ingestion functional
7. **OA-06/OA-07** → All runtime changes activated simultaneously (mandatory pairing per OA-02)

---

*Document generated 2026-12-12. All runtime actions require explicit operator approval. Source-code changes in Phases 2-3 are safe to implement ahead of approval but will have no runtime effect until OA-06/OA-07 are exercised.*
