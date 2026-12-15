# ABBAD INTEL — PART45: Fast Startup Plan

## 1. Purpose

Shortest safe path to bring the ABBAD INTEL platform online. Steps separated by category. Exact commands only where verified against actual project configuration. No invented service names, environment variables, container names, or commands.

Assumption: startup must reuse existing volumes (postgres_data, redis_data) — take verified backup before any volume reuse (docs/BACKUP.md recommended).

## 2. Category A — Already Verified Safe (No Operator Approval Required)

These steps apply source-level verification only; they do not start or change production services.

| # | Step | Command / Detail | Verified? |
|---|---|---|---|
| A1 | Confirm source files compile | `python -m py_compile backend/app/api/v1/json_sources.py backend/app/api/deps.py backend/app/main.py` | ✅ PART45 test run — PASS |
| A2 | Confirm source import sanity | `python -c "import app.connectors.json"` (after loading env) | PART38 — PASS |
| A3 | Confirm frontend typecheck | `cd frontend && npx tsc --noEmit` | PART44 — 0 errors (source) |
| A4 | Confirm frontend build | `cd frontend && npm run build` | PART41 — 34/34 routes PASS |
| A5 | Confirm backend security tests | `pytest backend/tests/test_part43_security.py` | PART43 — 13/13 PASS |

None of these modify production runtime. They are pre-checks before operator-approved deployment.

## 3. Category B — Requires Explicit Operator Approval

These steps change production runtime or configuration. No PART45 execution — listed for operator sign-off.

| # | Step | Approval Needed | Dependency |
|---|---|---|---|
| B1 | Apply source fixes FIX-45-001 (log_action import) + FIX-45-002 (user-agent header) to `backend/app/api/v1/json_sources.py` | Operator decision on source-code defect fixes (not OA-registered) | None |
| B2 | Rebuild backend image `newsintel-backend:latest` from current source | OA-06 | Includes OA-01..OA-05 code changes if approved |
| B3 | Restart backend container `newsintel_backend` with new image | OA-07 | After OA-06 |
| B4 | Add `json-sources:read` permission + require_permission on GET endpoints | OA-01 + OA-09 | — |
| B5 | Add granular create/update/delete/test/preview permissions + role assignments | OA-02 | OA-01 |
| B6 | Add wildcard support (optional) | OA-03 | OA-01, OA-02 |
| B7 | Add rate limiting middleware | OA-04 | — |
| B8 | Add CSRF protection | OA-05 | — |
| B9 | Purge `auth_config` from existing source configs in DB | OA-08 | DB access; backup first |

Order for full deployment: B4 → B5 → B6 → B7 → B8 → B2 → B3 → B9 (optional) + B11 (nginx) if OA-04.

## 4. Category C — Requires Credentials / External Provider Configuration

| # | Step | Requirement | Verified? |
|---|---|---|---|
| C1 | Configure live external provider API keys (NewsAPI, GDELT via provider keys, etc.) | `.env.production` or UI JSON Sources credentials | NOT CONFIGURED (PART40: all keys empty) |
| C2 | Configure OAuth/auth credentials for external services (bearer/basic/api_key) per source | Operator provisioning | NOT CONFIGURED |
| C3 | Provide TLS certificates for production Nginx (`./certs/fullchain.pem`, `./certs/privkey.pem`) | Operator-provided TLS material | NOT PRESENT (nginx exited) |
| C4 | Run production compose with `.env.production` | `docker compose -p newsintel --env-file .env.production -f docker-compose.yml -f docker-compose.prod.yml up -d` | Requires .env.production filled by operator |

## 5. Category D — Requires Database or Migration Approval

| # | Step | Approval Needed | Detail |
|---|---|---|---|
| D1 | Install `pgvector` extension | Operator + DB admin | `CREATE EXTENSION vector`; pgvector not installed (PART40/38) |
| D2 | Merge alembic heads `p40camera001` + `p41scene001` | Operator migration decision | Split heads; current `p27alert001`; p40 drift missing `created_at`/`updated_at` (PART40) |
| D3 | Purge `auth_config` from DB source configs | OA-08 | New Alembic migration + backup first |
| D4 | Apply schema migrations to production | Operator migration decision | Migrations must run at head after merge |

## 6. Category E — Requires Deployment Verification

| # | Step | Verification Command | Status Gate |
|---|---|---|---|
| E1 | Verify backend health internally | Container-exec `python -c "urllib.request.urlopen('http://localhost:8000/api/v1/health')"` | 200 `{"status":"ok","version":"0.1.0","environment":"production"}` |
| E2 | Verify backend/json-sources without token → 401 | Container-exec unauthenticated GET /api/v1/json-sources | 401 `{"detail":"Not authenticated"}` |
| E3 | Verify frontend/backend network | `docker exec newsintel_frontend ping -c1 newsintel_backend` | reachable |
| E4 | Verify JSON connector registered | `docker exec newsintel_backend python -c "from app.connectors import ConnectorRegistry; print('json' in ConnectorRegistry.list_available())"` | True |
| E5 | Verify PART43 security regression after rebuild | `pytest backend/tests/test_part43_security.py` against candidate | 13/13 PASS |
| E6 | Verify frontend proxy /api/v1/health → 200 | `curl http://localhost:3000/api/v1/health` | 200 (after network fix + OA-01..09 applied) |
| E7 | Verify no `auth_config` in JSON Source read responses | Container-exec GET /api/v1/json-sources with valid token + `json-sources:read` | Response has `auth_configured`, no `auth_config` |
| E8 | Verify enum validation rejects invalid method | POST /api/v1/json-sources with `method: "DELETE"` | 422/403 (validated by Pydantic + auth) |

## 7. Ordered Startup Procedure (Full Production Path)

**Phase 1 (Pre-flight, safe)**:
1. Run Category A checks (A1-A5) → all green.
2. Operator reviews Operator Action Plan and issues APPROVE/REJECT/DEFER per OA-01..OA-10.

**Phase 2 (Operator-approved deployment)**:
3. Source fixes FIX-45-001 / FIX-45-002 applied (if B1 approved).
4. Backend image rebuilt (`docker compose -p newsintel -f docker-compose.yml -f docker-compose.prod.yml build backend`) — requires OA-06.
5. Backend container restarted — requires OA-07.
6. Unified compose startup with corrected network topology (fix BUG-45-001) — requires OA-06/OA-07.
7. Nginx restarted with valid TLS certs — requires C3 approval + nginx -t validation (OA-10 conditional).

**Phase 3 (Post-activation verification)**:
8. Run Category E checks (E1-E8). All must pass before declaring platform online.

**Important**: Steps B2/B3 (image rebuild + restart) and B4-B9/B11 (OA-01..OA-10) are mutually gated per dependency chain. If operator rejects OA-01, GET endpoints stay public; if rejects OA-02, mutations stay 403 for all roles. Infrastructure fixes (network, nginx certs) can proceed independently if operator approves them separately.

## 8. Estimated Shortest Path to Launch

If operator approves all OA items + certs:
1. Backup `newsintel_postgres_data` / `newsintel_redis_data` volumes (operator).
2. Apply source fixes FIX-45-001 / FIX-45-002.
3. Rebuild backend image (OA-06).
4. Restart backend (OA-07).
5. Restart frontend + unified compose (network fix).
6. Provide TLS certs + `nginx -t` + start nginx (C3).
7. Run E1-E8 verification.
8. Platform online.

Rollback: restore previous image tags if health check fails; no data loss (DB untouched unless OA-08 approved).