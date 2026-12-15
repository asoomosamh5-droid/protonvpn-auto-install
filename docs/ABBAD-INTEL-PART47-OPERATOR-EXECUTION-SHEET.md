# ABBAD INTEL — PART47: Operator Execution Sheet

## Purpose

Per-item execution plan. **Every approval is listed separately.** No blanket authorization is implied. Each row shows: exact action, exact approval ID, why necessary, mandatory for initial local launch, mandatory for public launch, dependencies, exact future commands, and expected verification.

**All commands are PLANNED ONLY — not executed in PART47.**

---

## Action Register

### Action 1: OA-01 — source (ALREADY DONE, no further action)

| Field | Value |
|---|---|
| Action | `json-sources:read` in all 4 roles + `require_permission` on GET endpoints |
| Approval ID | OA-01 (source; APPROVED per `ABBAD-INTEL-OA-01-IMPLEMENTATION-REPORT.md`) |
| Why necessary | Read access control for JSON Sources list/get; redaction already in source |
| Mandatory for local launch? | **No** (already source-implemented) |
| Mandatory for public launch? | No |
| Dependencies | None (root) |
| Exact future commands | None (source already edited) |
| Expected verification | `grep -c "json-sources:read" backend/app/api/deps.py` → 4; `grep -n 'require_permission("json-sources:read")' backend/app/api/v1/json_sources.py` → lines 139, 238 |

### Action 2: OA-09 — source (SATISFIED BY OA-01, no further action)

| Field | Value |
|---|---|
| Action | `require_permission("json-sources:read")` on `GET /json-sources` + `GET /json-sources/{id}` |
| Approval ID | OA-09 (source; satisfied by OA-01 — DO NOT re-request) |
| Why necessary | Same as OA-01; already present at source |
| Mandatory for local launch? | No (already satisfied) |
| Mandatory for public launch? | No |
| Dependencies | OA-01 (satisfied) |
| Exact future commands | None |
| Expected verification | Same greps as Action 1; `json_sources.py:139` and `:238` |

### Action 3: OA-06 — rebuild backend image

| Field | Value |
|---|---|
| Action | `docker compose -p newsintel build backend` — rebuild `newsintel-backend:latest` from current source (includes PART38–44, FIX-45-001/002, OA-01, redaction, enum validation, json connector registration) |
| Approval ID | OA-06 |
| Why necessary | Production image `sha256:461e39680a5d` predates all source fixes; none of them are active in the running backend |
| Mandatory for local launch? | **Yes** |
| Mandatory for public launch? | Yes (all launches) |
| Dependencies | None (but OA-02/OA-04 source changes should be merged before this build if approved) |
| Exact future commands | `docker compose -p newsintel build backend` (from project root) |
| Expected verification | New image hash ≠ `461e39680a5d`; image contains OA-01 (4× `json-sources:read`) and json connector registration |

### Action 4: OA-07 — restart backend container

| Field | Value | Action | OA-07 |
|---|---|---|---|---|
| Action | `docker compose -p newsintel up -d backend` (restart with new image) |
| Approval ID | OA-07 |
| Why necessary | Activates new image from OA-06; without it source fixes never reach runtime |
| Mandatory for local launch? | **Yes** |
| Mandatory for public launch? | Yes |
| Dependencies | OA-06 (hard) |
| Exact future commands | `docker compose -p newsintel up -d backend` (or `restart backend`) |
| Expected verification | Container `Up` with new image hash; health `GET /api/v1/health` → 200 |

### Action 5: Unified compose topology (network fix + port publication) — part of OA-07 execution scope

| Field | Value | Action | Unified compose edit (frontend+backend share network; backend port 8000 published; frontend port 3000 published) |
|---|---|---|---|---|
| Approval ID | OA-07 (execution scope) — **Note:** no separate OA ID exists; the unified compose change is part of OA-06/OA-07 execution (per PART46 dependency graph) |
| Why necessary | BUG-45-001 (no shared network) and BUG-45-005 (backend port not published) block frontend→backend and backend host access |
| Mandatory for local launch? | **Yes** |
| Mandatory for public launch? | Yes (for localhost access) |
| Dependencies | OA-06 (image rebuild) + OA-07 (restart after compose change) |
| Exact future commands | Compose edit: single project `newsintel`; frontend & backend on one shared network (e.g., `newsintel_newsintel_net`); backend `ports: ["8000:8000"]`; frontend `ports: ["3000:3000"]` (exact commands are compose file edits; see PART46 MINIMUM-LAUNCH-SCOPE Batch A notes) |
| Expected verification | `docker network inspect <shared>` shows frontend+backend; `curl localhost:8000/api/v1/health` → 200; `curl localhost:3000/` → 200 |

### Action 6: I2 — production env (for public launch only)

| Field | Value | Action | Provide `.env.production` (or wire into compose env) with: `SECRET_KEY` (32+ random), `ENVIRONMENT=production`, `DEBUG=false`, production `CORS_ORIGINS` |
|---|---|---|---|---|
| Approval ID | I2 (input) |
| Why necessary | `validate_runtime_settings()` blocks insecure defaults only in production mode; current `.env` uses `ENVIRONMENT=development`, `DEBUG=true`, dev secret |
| Mandatory for local launch? | No (dev defaults acceptable) |
| Mandatory for public launch? | **Yes** |
| Dependencies | None (recommended before public launch; required before OA-10 nginx TLS) |
| Exact future commands | Operator creates `.env.production` with values (format per `.env.production.example`); `openssl rand -hex 32` for secret; never recorded in this report |
| Expected verification | `docker compose ... config` shows production env; backend starts with `environment: production`, `debug: false`; `validate_runtime_settings()` passes |

### Action 7: I1 — TLS certs (for public launch only)

| Field | Value | Action | Operator places real certs at `./certs/fullchain.pem` + `./certs/privkey.pem` |
|---|---|---|---|---|
| Approval ID | I1 (input) |
| Why necessary | BUG-45-004: nginx exited (127) because `./certs/` does not exist |
| Mandatory for local launch? | No |
| Mandatory for public launch? | **Yes** |
| Dependencies | None (required for nginx edge; OA-10 conditional) |
| Exact future commands | `cp` operator-provided cert files to `./certs/`; `ls ./certs/` → both files present |
| Expected verification | `ls ./certs/` shows `fullchain.pem` and `privkey.pem`; `openssl x509 -in ./certs/fullchain.pem -noout -dates` valid |

### Action 8: OA-10 — Nginx config (for public launch only)

| Field | Value | Action | Update Nginx config: security headers (`X-Frame-Options`, `Strict-Transport-Security`, `X-Content-Type-Options`), `Retry-After` passthrough, optional rate-limit zone (only if OA-04 approved) |
|---|---|---|---|---|
| Approval ID | OA-10 |
| Why necessary | Nginx must serve TLS and enforce security headers; no Nginx config exists (container exited) |
| Mandatory for local launch? | No |
| Mandatory for public launch? | **Yes** |
| Dependencies | OA-04 (conditional for rate-limit zone) |
| Exact future commands | Edit Nginx config file; `nginx -t`; `nginx -s reload` (via `docker compose -p newsintel exec nginx ...` or host nginx) |
| Expected verification | `nginx -t` → `syntax is ok, test is successful`; security headers present in response |

### Action 9: OA-02 — granular permissions (OPTIONAL FEATURES)

| Field | Value | Action | Add 5 granular perms to `ROLE_PERMISSIONS` (create/update/delete/test/preview) with least-privilege role matrix; re-map POST/PATCH/DELETE endpoints from `json-sources:mutate` to `create`/`update`/`delete`; TEST/PREVIEW already reference `json-sources:test`/`json-sources:preview` |
|---|---|---|---|---|
| Approval ID | OA-02 |
| Why necessary | Currently all mutating endpoints 403 for every role (permissions `json-sources:mutate/test/preview` exist in no role) |
| Mandatory for local launch? | **No** |
| Mandatory for public launch? | No |
| Dependencies | OA-01 (satisfied) |
| Exact future commands | Source edits to `backend/app/api/deps.py` + `backend/app/api/v1/json_sources.py`; then OA-06/OA-07 to activate (if the rebuilt image already includes it) |
| Expected verification | Per-role matrix: ADMIN all 5 → 200; EDITOR create/update/test/preview; ANALYST test/preview; VIEWER read only |

### Action 10: OA-04 — rate limiting (OPTIONAL FEATURES)

| Field | Value | Action | Add `slowapi` limiter middleware to `/json-sources/*`: reads 60/min, writes 10/min, test/preview 5/min; return 429 + `Retry-After` |
|---|---|---|---|---|
| Approval ID | OA-04 |
| Why necessary | DoS/abuse surface on JSON endpoints; no rate limiting currently |
| Mandatory for local launch? | No |
| Mandatory for public launch? | No (unless OA-10 rate-limit zone requested) |
| Dependencies | None (independent); OA-10 conditional |
| Exact future commands | Source edits (add limiter + decorators); requires `slowapi` package availability (no pip install allowed unless pre-baked in image) |
| Expected verification | Burst requests → 429; spaced requests → 200; `Retry-After` header present |

### Action 11: I3 — provider API keys (OPTIONAL FEATURES)

| Field | Value | Action | Configure keys for NewsAPI, Reddit, Telegram, TikTok, X, YouTube, Meta/Facebook/Instagram in `.env.production` or JSON Sources `auth_config` |
|---|---|---|---|---|
| Approval ID | I3 (input) |
| Why necessary | Live ingestion from 10 paid providers; RSS/GDELT/JSON custom work without keys |
| Mandatory for local launch? | No |
| Mandatory for public launch? | No (optional features only) |
| Dependencies | None |
| Exact future commands | Operator edits `.env.production` with keys (values never recorded in report) |
| Expected verification | Paid provider endpoints report configured (CODE_READY/NOT_CONFIGURED per provider) |

### Action 12: M1 — Ollama model switch (OPTIONAL FEATURES)

| Field | Value | Action | Switch configured Ollama model from `qwen2.5:7b` to `llama3.2:3b` (verified present on host) |
|---|---|---|---|---|
| Approval ID | M1 (model decision, not OA) |
| Why necessary | `qwen2.5:7b` OOMs on ~2.3 GiB RAM; AI chat/summarize/translate unusable |
| Mandatory for local launch? | No |
| Mandatory for public launch? | No |
| Dependencies | None |
| Exact future commands | `docker exec <ollama-container> ollama pull llama3.2:3b` or host `ollama pull llama3.2:3b`; then switch config (operator action) |
| Expected verification | `curl localhost:11434/api/tags` shows `llama3.2:3b`; qwen2.5:7b may be removed from active config |

---

## Summary Table

| # | Action | Approval ID | Mandatory for Local Launch? | Mandatory for Public Launch? | Status |
|---|---|---|---|---|---|
| 1 | OA-01 source (done) | OA-01 | No | No | DONE |
| 2 | OA-09 source (done) | OA-09 | No | No | DONE (satisfied) |
| 3 | OA-06 rebuild backend image | OA-06 | Yes | Yes | PENDING |
| 4 | OA-07 restart backend container | OA-07 | Yes | Yes | PENDING |
| 5 | Unified compose topology | OA-07 (scope) | Yes | Yes | PENDING |
| 6 | I2 production env | I2 | No | Yes | PENDING (on disk as .env.production.local, not wired) |
| 7 | I1 TLS certs | I1 | No | Yes | PENDING |
| 8 | OA-10 Nginx config | OA-10 | No | Yes | PENDING |
| 9 | OA-02 granular permissions | OA-02 | No | No | PENDING |
| 10 | OA-04 rate limiting | OA-04 | No | No | PENDING |
| 11 | I3 provider keys | I3 | No | No | PENDING |
| 12 | M1 model switch | M1 | No | No | PENDING |

---

## Separate Decision Rule

Each row above is **one** discrete decision. The minimum local launch requires only **Actions 3, 4, and 5** (OA-06, OA-07, unified compose topology). Actions 6–12 are each independently optional and must each receive an explicit operator decision before execution. **No blanket approval.**

---

*Execution sheet prepared. No commands executed in PART47.*
