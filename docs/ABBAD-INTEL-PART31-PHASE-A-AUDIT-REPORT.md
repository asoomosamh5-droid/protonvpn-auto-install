# ABBAD INTEL Part 31 — Phase A: Current State Audit Report

**Version:** 1.0  
**Date:** 2026-12-10  
**Phase:** A — Current State Audit  
**Status:** Complete  
**Scope:** Whole NewsIntel Pro stack (backend, frontend, Docker, DB migrations)

---

## 1. Purpose

Audit the current state of all system components before Phases B–F of the Part 31 Master Transformation. Establish a factual baseline (what works, what is blocked, what is configured vs missing) so subsequent phases target real gaps rather than assumed ones.

---

## 2. System Inventory

### 2.1 Services & Runtimes

| Service | Image | Status | Port (host) | Notes |
|---|---|---|---|---|
| `newsintel_frontend` | `newsintel-pro-frontend` | Up (healthy) | 3000 | Redesigned dashboard live; `/dashboard` works |
| `newsintel_backend` | `newsintel-backend` | Up (healthy) | 8000 (container only) | `/api/v1/health` OK inside container |
| `newsintel_db` | `postgres:16-alpine` | Up (healthy) | 5432 (container) | Migrations applied through Phase 7 |
| `newsintel_redis` | `redis:7` | Up (healthy) | 6379 (container) | Used by scheduler/rate limiting |
| `newsintel_nginx` | `nginx:1.27-alpine` | Exited (127) | — | Not running; mount path error |

Backend `:8000` is **not listening on host** (`000` from outside). Edge nginx (`127.0.0.1:8080`) returns 502/504 because the nginx container won't start.

### 2.2 Nginx Edge (BLOCKED)

- File: `docker-compose.local-prod.yml:91`
- Mount: `./infrastructure/nginx.local.conf:/etc/nginx/conf.d/default.conf:ro`
- Error: source path references `.../عبده/infrastructure/nginx.local.conf` while actual directory is `.../عباد/infrastructure/nginx.local.conf` (Docker mount typo: `عبده` vs `عباد`).
- Result: OCI/runc mount failure; container exits immediately with code 127.
- Fix needed: correct the mount source path to the real `عباد` directory.

### 2.3 Backend — Core & Config

- `backend/app/core/config.py`: settings with API key defaults empty (`NEWSAPI_KEY=`, `X_BEARER_TOKEN=`, `REDDIT_CLIENT_ID=`, `OPENAI_API_KEY=`, `YOUTUBE_API_KEY=` empty).
- `.env`: `OLLAMA_ENABLED=true`, `OLLAMA_BASE_URL=http://localhost:11434`, `OLLAMA_MODEL=qwen2.5:7b`, `AI_PROVIDER=auto` (prefers Ollama when enabled, then OpenAI-compatible).
- `GDELT_BASE_URL=https://api.gdeltproject.org/api/v2/doc/doc` (free, no key).
- Host port mappings: Postgres `5433`, Redis `6380` (host-facing).

### 2.4 Backend — Connectors (`backend/app/connectors/`)

Registered connectors: `rss`, `gdelt`, `newsapi`, `x`, `reddit`, `telegram`, `tiktok`, `youtube`, `meta`.

- **GDELT**: `doc/doc` v2 ArtList JSON, free, health-checks against GDELT. Live-capable (no key).
- **RSS**: `feedparser`-based, SSRF-guarded via `fetch_bytes_safely`, bounded size/redirects.
- **NewsAPI/X/Reddit/YouTube/Meta/Telegram/TikTok**: registered but all credentials are **empty** in `.env` → `configured` is false for these connectors; cannot collect live social/news without keys.
- Dedup: canonical URL first, then combined/title fingerprint into same-story groups; missing source dates stay NULL (honest timestamps, Part 22 §5).

### 2.5 Backend — Scheduler & Monitoring (`backend/app/services/scheduler.py`)

Single asyncio loop running sequentially:
1. `collect_all_active()` — all active sources
2. `run_due_rules()` — monitoring rules
3. `process_pending_ai_jobs()` — AI jobs
4. `normalize_unlocated_articles(limit=20)` — geo normalization
5. `process_pending_alerts()` — alert processing
6. `run_due_report_schedules()` — scheduled reports

Interval: `collect_interval_seconds` (min 30s). Errors are logged and swallowed per step (one step's failure does not stop the loop).

### 2.6 Backend — Geo (`backend/app/services/geo.py` + `geo_seed.py`)

- Gazetteer-driven only; **no external geocoding provider** configured by default.
- Coordinates stored only when gazetteer country/city name matched in text/entities; country centroid used as approximate fallback flagged as centroid.
- `seed_geo()` idempotently seeds `Country` centroids + `Location` city rows from `CITY_GAZETTEER`/`COUNTRY_CENTROIDS`.
- Original matched text preserved in `original_text`/metadata (full provenance).

### 2.7 Backend — AI Providers (`backend/app/ai/providers.py`)

Two providers:
- **OllamaProvider** (`/api/chat`, `format: json` for JSON mode): configured iff `OLLAMA_ENABLED=true`; health checks `/api/tags` and verifies model present.
- **OpenAICompatibleProvider** (`/chat/completions`): configured iff `OPENAI_API_KEY` set.
- `get_provider()` resolves per `AI_PROVIDER` (`auto` prefers Ollama → OpenAI).
- `require_provider()` raises `ProviderNotConfiguredError` when none configured; callers get NOT CONFIGURED rather than fabricated responses.
- Bounded retries (3 attempts) for 429/5xx and transport errors; timeouts via `ai_timeout_seconds` (120s).

### 2.8 Backend — Other Services

| Service | Role |
|---|---|
| `alerts.py` | Alert rule evaluation + pending alert processing |
| `threat.py` | Threat assessment (`assess`) |
| `normalize.py` | Article normalization + dedup fingerprints |
| `media.py` | Media asset persistence |
| `monitoring.py` | Due monitoring rule execution |
| `reports.py` | Due report schedule execution |
| `audit.py` | Audit-log actions |
| `collection.py` | Collector orchestration (detailed above) |

### 2.9 Backend — Database Models (`backend/app/db/models/__init__.py`)

30 tables: `User`, `Role`, `Permission`, `UserRoleAssociation`, `RolePermission`, `Country`, `Location`, `Category`, `NewsSource`, `NewsArticle`, `SocialPost`, `MediaAsset`, `Entity`, `NewsEntity`, `Event`, `EventSource`, `Bookmark`, `SavedSearch`, `Notification`, `SourceIntegration`, `CollectionJob`, `MonitoringRule`, `AuditLog`, `SocialEntity`, `EventSocialSource`, `ArticleSummary`, `ArticleTranslation`, `Claim`, `AIJob`, `AlertRule`, `AlertMatch`, `NotificationPreference`, `Report`, `ReportSchedule`, `ReportExecution`.

Auth: `account_status` (pending|active|rejected|suspended), `must_change_password`, RBAC via code-defined `ROLE_PERMISSIONS` (ADMIN/EDITOR/ANALYST/VIEWER) enforced per-request in `deps.py`.

Migrations (`backend/alembic/versions/`): initial, part22, part27 (alert episode), part4 social, part5 AI, part6 maps/alerts/reports, part7 indexes.

### 2.10 Frontend

Framework: Next.js (App Router), i18n AR/EN, TypeScript.

Pages (AR/EN desktop + AR mobile tested in Part 30): `login`, `register`, `change-password`, `forgot`, `dashboard`, `news`, `news/[id]`, `map`, `entities`, `alerts`, `reports`, `admin`, `admin/audit`, `admin/users`, `ai`, `breaking`, `middle-east`, `yemen`, `social`, `sources`, `notifications`, `settings`, `system-health`, `threats`, `timeline`, `world`, `media`.

- `frontend/src/lib/api.ts`: typed client; `/api/v1` proxy rewrite in browser; refresh-token rotation (Part 22); session-expired event.
- `frontend/src/app/globals.css`: midnight theme + glass utilities + animations (redesigned in Part 30 radical UI).
- `frontend/src/app/dashboard/page.tsx`: redesigned Intelligence Console (map + news split).
- Components: `ui/`, `feed/`, `layout/`, `providers.tsx`.

Build: `tsc --noEmit` passes; `next build` passes (29 routes); `docker compose build frontend` passes; container healthy on `:3000`.

---

## 3. Current-State Summary

| Area | Status |
|---|---|
| Frontend `:3000` | Healthy, redesigned, build OK |
| Backend `:8000` container | Healthy inside container; not exposed on host |
| Edge nginx `:8080` | **BLOCKED** — mount path typo (`عبده` vs `عباد`), container exited (127) |
| DB (Postgres) | Healthy; migrations through Phase 7 applied |
| Redis | Healthy |
| GDELT collector | Live-capable, no key needed |
| Other connectors | Registered but credentials empty (NewsAPI/X/Reddit/YouTube/Meta/Telegram/TikTok) |
| Ollama AI | `OLLAMA_ENABLED=true`, model `qwen2.5:7b`, base `localhost:11434` (host) |
| OpenAI AI | `OPENAI_API_KEY` empty (not configured) |
| Auth | `john123` and `operator@newsintel.dev` both `must_change_password=t`; no valid authenticated session; bypass/prohibited |
| RBAC | Code-defined map present; ADMIN/EDITOR/ANALYST/VIEWER enforced per request |
| Geo | Gazetteer-only, no external geocoding |
| Scheduler | Asyncio loop; sequential; error-isolated per step |

---

## 4. Blockers & Risks

1. **Nginx edge mount typo** (`docker-compose.local-prod.yml:91`): source path `عبده` must be corrected to `عباد`. Prevents edge routing; frontend reachable only directly on `:3000`, backend not reachable on host `:8000`.
2. **No authenticated session**: both known accounts have `must_change_password=t`. Password changes and DB modifications are prohibited (must be completed legitimately by the account owner). Protected pages (dashboard, news, map, alerts, AI, reports, admin) cannot be QA'd end-to-end.
3. **Missing connector credentials**: all social/news provider keys empty; only GDELT + RSS can collect live.
4. **Ollama reachability**: `OLLAMA_BASE_URL=http://localhost:11434` resolves to host from outside containers; inside Docker it would need `host.docker.internal` or the socat forward currently used (fragile).
5. **Reference images missing**: `docs/part31/reference/command-center.webp` and `docs/part31/reference/loading-screen.webp` do not exist (directory `docs/part31/reference/` absent). Cannot verify against design references yet.
6. **Part 30 pre-existing screenshots deleted**: `desktop/` and `after/` under `docs/part30/screenshots` removed by `rm -rf` and not restored; must be disclosed honestly.

---

## 5. Phase A Conclusion

The stack is fundamentally sound: backend services, DB, migrations, scheduler, connectors, geo, AI providers, RBAC, and frontend build are all implemented and consistent. The primary operational blocker is the nginx mount-path typo preventing edge access; the primary QA blocker is the lack of an authenticated session (legitimately owned, not bypassable). Phase A audit is complete and ready to feed into Phase B.

---

**Next:** Phase B (to be defined by user) — proceed sequentially per instruction.
