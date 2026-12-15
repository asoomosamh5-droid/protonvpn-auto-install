# ABBAD INTEL — PART45: Functionality Verification Report

## 1. Phase B — Critical Functionality Verification

Constraint: Backend API only reachable from inside `newsintel_edge` Docker network. Frontend (port 3000) cannot reach backend (different networks; ping `newsintel_backend` from frontend fails). Host access to backend:8000 refused. Live browser/API E2E verification NOT possible.

Verification method: source inspection + test-suite runs + container-internal probes. Runtime feature results marked NOT VERIFIED unless container probe confirmed.

---

## 2. B1. Authentication and RBAC

| Check | Result | Evidence |
|---|---|---|
| Login flow (POST /api/v1/auth/login) | NOT VERIFIED | Requires credentials; none available in sandbox. |
| Session handling | NOT VERIFIED | Source implements access/refresh tokens (`app/core/security.py`). |
| Token expiration | NOT VERIFIED | Source inspection only. |
| Protected API endpoints | VERIFIED (partial) | AuthGateMiddleware (`main.py:82-194`) requires Bearer token on all `/api/v1/*` except health + auth-entry. Unauthenticated `GET /api/v1/json-sources` via container exec → 401 `{"detail":"Not authenticated"}`. |
| Role-based access control | VERIFIED (source) — gaps confirmed | `require_permission` enforced on mutating json_sources endpoints; but `ROLE_PERMISSIONS` (`deps.py:80-96`) lacks `json-sources:*` permissions → all mutations 403 for all roles. Documented in PART42/43/44. |
| Administrator permissions | NOT VERIFIED | No live token test. |
| Operator permissions | NOT VERIFIED | No live token test. |
| JSON Sources permissions | NOT VERIFIED (no grants exist) | create/update/delete require `json-sources:mutate`; test `json-sources:test`; preview `json-sources:preview`. None in ROLE_PERMISSIONS. |
| Unauthorized and forbidden responses | VERIFIED (401) | AuthGate 401 for missing token; 403 path exists in `require_permission`. |

OA-01 to OA-10 remain PENDING; no RBAC grants applied.

---

## 3. B2. News collection

| Check | Result | Evidence |
|---|---|---|
| RSS connector | VERIFIED (source) | `backend/app/connectors/rss.py`; ConnectorRegistry includes rss (backend log warning lists available connectors). |
| GDELT connector | VERIFIED (source) | `backend/app/connectors/gdelt.py`; registry lists gdelt. |
| NewsAPI connector readiness | NOT VERIFIED | Registered; no API key → live fetch not tested. |
| JSON Sources connector | FAILED (runtime) | Backend log: `scheduled collection failed: No connector registered for source type 'json'. Available: ['gdelt','newsapi','rss','reddit','telegram','tiktok','x','twitter','youtube','meta','facebook','instagram']`. JSON connector (`backend/app/connectors/json.py`) exists in source but not registered in running image (image predates PART38). |
| Scheduler execution | DEGRADED (FAILED for json sources) | Scheduler runs; json type collections fail with connector-missing warning. |
| Per-source collection intervals | VERIFIED (source) | `refresh_interval_seconds` respected in scheduler code; not runtime-verified. |
| Error handling / retry | VERIFIED (source) | Retry/backoff in scheduler; not runtime-verified. |
| Duplicate detection | VERIFIED (source) | Dedup logic in `app/services/collector.py`; PART39 E2E 13/13. |
| Source attribution | VERIFIED (source) | Sources tracked. |

Time fields: source models distinguish `published_at`, `fetched_at`/`last_seen_at`, source URL/id (PART39 verified). No production data manufactured.

---

## 4. B3. Frontend and API integration

| Page | Static load | API data load | Result |
|---|---|---|---|
| Dashboard | 200 (host:3000) | NOT VERIFIED | API proxy 500 (network). |
| News feed | 200 static | NOT VERIFIED | `/api/v1/news` via frontend proxy → 500; direct backend → 401 (no token). |
| Search | 200 static | NOT VERIFIED | API unavailable. |
| Map | 200 static | NOT VERIFIED | MapLibre runtime unverified. |
| Camera management | 200 static | NOT VERIFIED | |
| Satellite scenes | 200 static | NOT VERIFIED | |
| JSON Sources | 200 static | NOT VERIFIED | `/api/v1/json-sources` via frontend proxy → 500. |
| AI assistant | 200 static | NOT VERIFIED | Ollama host reachable; backend link unverified. |
| Alerts | 200 static | NOT VERIFIED | |
| Settings | 200 static | NOT VERIFIED | |
| System health | — | NOT VERIFIED | Backend `/health` verified internally only (`{"status":"ok"}`). |

Integration defects (source/infra):
- Frontend/backend on DIFFERENT Docker networks → frontend `/api/*` proxy cannot reach backend (ping `newsintel_backend` from frontend → bad address).
- Frontend `NEXT_PUBLIC_API_URL` default `http://localhost:8000`; backend port not host-published in prod mode → connection refused from host/browser.
- AuthGate requires Bearer token on all `/api/v1/*`; frontend must send Authorization header after login. Not verified end-to-end.

Type mismatches: PART43 fixed `auth_config` → `auth_configured` in frontend types (source). Running frontend image `fd309524a855` predates that fix (per PART44 drift). So running frontend types may still reference `auth_config`.

---

## 5. B4. Geographic functionality

| Check | Result | Evidence |
|---|---|---|
| MapLibre initialization | NOT VERIFIED | No browser runtime check possible. |
| Map tile provider configuration | NOT VERIFIED | Config in frontend source; not runtime-checked. |
| News/event/camera markers | NOT VERIFIED | Requires API + map runtime. |
| Satellite footprints | NOT VERIFIED | |
| Geographic filtering | NOT VERIFIED | |
| Coordinates validation | VERIFIED (source) | Validation in models/mapping code. |
| Location precision/confidence | NOT VERIFIED | |
| Arabic/English location display | NOT VERIFIED | i18n keys exist (668 ar/en per PART41); not runtime-verified. |

No coordinates invented. Publisher location ≠ event location (by design in source; unverified at runtime).

---

## 6. B5. Camera subsystem

| Check | Result | Evidence |
|---|---|---|
| Provider registry | VERIFIED (source) | Camera registry code present; PART39 E2E 7/7. |
| Source management | VERIFIED (source) | CRUD API in code. |
| Normalization | VERIFIED (source) | `_normalize_camera` (PART39 fix). |
| Persistence | VERIFIED (source/E2E PART39) | FK fix in `_persist_camera_item`. |
| Camera API | NOT VERIFIED | API inaccessible (network/auth). |
| Map overlay | NOT VERIFIED | |
| Status handling | NOT VERIFIED | |
| RBAC | NOT VERIFIED | `cameras:read`/`cameras:mutate` in ADMIN set (deps.py). |
| SSRF protection | VERIFIED (source) | `validate_public_fetch_url`. |

Classification (actual live / registered-no-stream / unverified / unconfigured / offline): all NOT VERIFIED at runtime in PART45. No camera feed claimed live without successful verification.

---

## 7. B6. Satellite subsystem

| Check | Result | Evidence |
|---|---|---|
| Provider registry | VERIFIED (source) | |
| Search query validation | VERIFIED (source) | |
| Bounding box validation | VERIFIED (source) | |
| Scene normalization | VERIFIED (source) | |
| Persistence layer | VERIFIED (source/PART39) | `_persist_satellite_item` (last_seen_at bug fixed PART39). |
| Search API | NOT VERIFIED | API inaccessible. |
| Map footprints | NOT VERIFIED | |
| Acquisition timestamps | VERIFIED (source) | `iso8601` transform mapping. |
| Cloud cover metadata | VERIFIED (source) | Field present in models. |
| Provider readiness | NOT CONFIGURED (live providers) | No live API keys; public feeds unverified. |

Empty search result ≠ real scene. No satellite imagery claimed available.

---

## 8. B7. AI functionality

| Check | Result | Evidence |
|---|---|---|
| Ollama host reachability | VERIFIED | `curl http://localhost:11434/api/tags` → 200; models: llama3.2:1b, llama3.2:3b, qwen2.5:7b. |
| Backend-to-Ollama connectivity | NOT VERIFIED | Backend on edge network; no route to host Ollama verified. |
| Configured model | NOT VERIFIED | Prod config references `qwen2.5:7b` per PART40 (OOM). Env not inspected in PART45 sandbox (no secrets printed). |
| Model availability (host) | VERIFIED | llama3.2:1b (1.2B Q8_0), llama3:latest, qwen2.5:7b, llama3.2:3b present. |
| Model loading | NOT VERIFIED | Per PART40: `qwen2.5:7b` OOM (~2.3 GiB RAM avail; needs more). No model change made (prohibited). |
| AI status endpoint | NOT VERIFIED | API inaccessible. |
| AI chat / search / processing | NOT VERIFIED | |
| Error/timeout handling | VERIFIED (source) | Handling in `app/api/v1/ai.py`. |
| Arabic/English responses | NOT VERIFIED | |

Exact limitation (PART40): `qwen2.5:7b` does not fit production RAM. Recommendation (separate, requires operator approval): switch to `llama3.2:3b` (2.0 GB) which is present on host. No substitution made in PART45.

---

## 9. B8. Search

| Scope | Implemented (source) | Runtime result | Notes |
|---|---|---|---|
| News | Yes | NOT VERIFIED | |
| Events | Yes | NOT VERIFIED | |
| Entities | Yes | NOT VERIFIED | pgvector NOT installed (PART40) → semantic/embedding search NOT available. Keyword/entity search only. |
| Locations | Yes | NOT VERIFIED | |
| Cameras | Yes (PART37) | NOT VERIFIED | |
| Satellite scenes | Yes (PART37) | NOT VERIFIED | |
| Correlations | Yes (PART37) | NOT VERIFIED | |

Semantic search is NOT operational (pgvector unavailable). Available scope is keyword/entity search (source-verified only). Permissions/filters/pagination NOT VERIFIED at runtime.

---

## 10. B9. Alerts and event correlation

| Check | Result | Evidence |
|---|---|---|
| Alert rule APIs | VERIFIED (source) | Implemented in code. |
| Alert creation/listing | NOT VERIFIED | Requires auth + DB. |
| Trigger conditions | VERIFIED (source) | |
| Notification handling | NOT VERIFIED | |
| Event correlation | VERIFIED (source) | |
| Spatial/temporal matching | VERIFIED (source) | |
| Confidence classification | VERIFIED (source) | |
| Human review state | VERIFIED (source) | |

No production alert rules or test alerts created. No test records written to production DB.

---

## 11. Cross-cutting verdict

Frontend/backend network mismatch + no host port publishing + missing TLS for nginx + AuthGate token requirement + stale images → NO live E2E functionality verification possible in PART45.

**All runtime functionality: NOT VERIFIED.** Source-level implementation documented above. Distinguish source success from running-container success in all downstream reports.