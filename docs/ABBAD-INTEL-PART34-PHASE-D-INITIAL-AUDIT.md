# ABBAD INTEL Part 34 — Phase D: Initial Audit Report

**Version:** 1.0  
**Date:** 2026-12-10  
**Phase:** D — Initial Audit (Batch 1: Camera & Satellite Source Audit)  
**Status:** Complete  
**Scope:** Current project state, reusable Phase C components, existing sources, and absence of camera/satellite integrations.

---

## 1. Purpose

Audit the current state of all system components relevant to Phase D (Live Cameras & Satellite Intelligence Integration) before any implementation work. This is **Batch 1 only** — no implementation of camera/satellite systems will be done in this batch.

---

## 2. Environment & Services (Recap from Phases A–C)

| Service | Status | Notes |
|---|---|---|
| `newsintel_frontend` | Up (healthy) | Port 3000 (host) |
| `newsintel_backend` | Up (healthy) | Port 8000 (container only) |
| `newsintel_db` (Postgres) | Up (healthy) | Port 5433 (host) |
| `newsintel_redis` | Up (healthy) | Port 6380 (host) |
| `newsintel_nginx` | Exited (127) | **BLOCKED** — mount path typo (`docker-compose.local-prod.yml:91`: `./infrastructure/nginx.local.conf` resolves to `.../عبده/...` but actual dir is `.../عباد/...`). Fix requires separate approval. |

- Backend container path for code: `/app` (code baked into image; files under `/app/app/`).
- Host cannot reach DB (`127.0.0.1:5433` refused); DB access only inside the `newsintel_backend` container via `docker exec`.
- No git repository in the project directory (files are managed outside git).

---

## 3. Existing Sources (NewsSource + ConnectorRegistry)

### 3.1 Registered Connectors (`backend/app/connectors/`)

| Connector | File | Status | Notes |
|---|---|---|---|
| `rss` | `rss.py` | **LIVE** | Al Jazeera RSS (source_id=2) — working, real data |
| `gdelt` | `gdelt.py` | **LIVE** (transient 429) | GDELT (source_id=1) — works but rate-limited |
| `newsapi` | `newsapi.py` | **NOT CONFIGURED** | API key empty in `.env` |
| `x` | `x.py` | **NOT CONFIGURED** | Bearer token empty |
| `reddit` | `reddit.py` | **NOT CONFIGURED** | Client ID/secret empty |
| `youtube` | `youtube.py` | **NOT CONFIGURED** | API key empty |
| `meta` | `meta.py` | **NOT CONFIGURED** | Credentials empty |
| `telegram` | `telegram.py` | **NOT CONFIGURED** | Credentials empty |
| `tiktok` | `tiktok.py` | **NOT CONFIGURED** | API key empty |

### 3.2 Actual NewsSource rows in DB

| id | name | type | active |
|---|---|---|---|
| 1 | GDELT World News | gdelt | true |
| 2 | Al Jazeera RSS | rss | true |
| 3 | NewsAPI Top | newsapi | true (but connector NOT CONFIGURED due to empty key) |

### 3.3 Source Management API

- `backend/app/api/v1/sources.py` — list/create/update sources; `derive_status()` computes status: `disabled | auth_required | rate_limited | failed | degraded | connected | healthy | untested`.
- Source statuses in this DB: GDELT (error, 429), Al Jazeera RSS (ok), NewsAPI (untested / NOT CONFIGURED).

---

## 4. Database Audit (Read-only Queries)

### 4.1 Tables (44 total in `public` schema)

`ai_jobs, alembic_version, alert_matches, alert_rules, article_summaries, article_translations, audit_logs, bookmarks, categories, claims, collection_jobs, countries, entities, event_social_sources, event_sources, events, locations, media_assets, monitoring_rules, news_articles, news_entities, news_sources, notification_preferences, notifications, permissions, reports, report_executions, role_permissions, roles, saved_searches, social_entities, social_posts, source_integrations, users, user_roles`

### 4.2 Key data counts (as of Phase B + Phase C)

| Entity | Count | Notes |
|---|---|---|
| NewsArticles | 155 (126 from Phase B + 29 new) | Real data from RSS/GDELT |
| Events | 1 | "الجزائر تستعرض فرص الاستثمار..." |
| Countries | 37 | Yemen, Saudi, UAE, ... (centroid coordinates) |
| Locations | 54 | 54 gazetteer city rows |
| NewsSources | 3 | (see §3) |
| SocialPosts | (present; some from earlier phases) | — |

### 4.3 No Camera or Satellite Infrastructure

- **No table** matching `camera` or `satellite` (checked `information_schema.tables`).
- **No column** matching `camera` or `satellite` (checked `information_schema.columns`).
- **No Python model** (`backend/app/db/models/__init__.py`) for camera/satellite entities.
- **No connector** for cameras or satellite providers.
- **No config** for satellite providers (Copernicus, Sentinel Hub, NASA Earthdata, USGS) in `.env` or docker-compose.

Therefore: **Phase D camera/satellite systems must be built from scratch** (Batch 2+); Batch 1 concludes with "NOT CONFIGURED" for all camera/satellite providers/sources.

---

## 5. Phase C Geocoding Components (Reusable Building Blocks)

The Phase C subsystem (created in the previous phase) is the reusable foundation for Phase D location handling:

Files (new):
- `backend/app/services/geocoding/__init__.py`
- `backend/app/services/geocoding/providers.py` — `GeocodingProvider` ABC, `GazetteerProvider`, `NominatimProvider`, `RateLimiter`, enums `PrecisionTier` (EXACT|CITY|DISTRICT|REGION|COUNTRY|UNKNOWN) and `ConfidenceTier` (HIGH|MEDIUM|LOW|UNVERIFIED|UNKNOWN)
- `backend/app/services/geocoding/cache.py` — `TTLCache`, `ProviderManager`
- `backend/app/services/geocoding/extraction_engine.py` — `extract_record_geo()`, `evaluate_geocode_result()` (maps to Phase C labels: HIGH/MEDIUM/LOW/UNVERIFIED/UNKNOWN)
- Modified: `backend/app/api/v1/map.py` — `_point()` now emits `location_precision`, `geolocation_confidence`, `geolocation_method`, `geolocation_provider`, `geocoded_at`, `location_evidence`, `article_id`, `event_id`

Reusable pieces:
- `ProviderManager` with gazetteer → external → country → UNKNOWN priority order.
- In-memory cache with TTL + rate limiter (Nominatim 30/min limit).
- Precision/confidence evaluation that never invents coordinates.
- Map API enrichment fields.

These will be reused for camera locations, satellite imagery bounding boxes, and correlation.

---

## 6. Frontend Components (Map & Globe Status)

### 6.1 Map

- `frontend/src/components/feed/intel-map.tsx` — MapLibre 2D map (client-side dynamic import).
- Uses `api.getMapOverview`, `api.getMapPoints("news"|"events"|"social")`, `api.getMapUnlocated`.
- Map markers from real API points; `verified_only` filter; deep-link `?article=<id>`.
- Tile source: `NEXT_PUBLIC_MAP_TILE_URL` or `https://tile.openstreetmap.org/{z}/{x}/{y}.png`.
- **No 3D Globe component exists** (no Cesium, no three.js). Phase C report noted this as NOT IN SCOPE.

### 6.2 Frontend API client (`frontend/src/lib/api.ts`)

Map-related types: `MapPoint`, `MapOverview`, methods: `getMapOverview`, `getMapPoints`, `getMapUnlocated`.

The new Phase C fields (`location_precision`, `geolocation_confidence`, `geolocation_method`, `geolocation_provider`, `geocoded_at`, `location_evidence`) are already included in the backend `_point()` output; the frontend `MapPoint` interface may need updating to display them (Batch 8).

---

## 7. Scheduler

`backend/app/services/scheduler.py` — asyncio loop, sequential steps:
1. `collect_all_active()`
2. `run_due_rules()`
3. `process_pending_ai_jobs()`
4. `normalize_unlocated_articles(limit=20)`
5. `process_pending_alerts()`
6. `run_due_report_schedules()`

- Interval: `COLLECT_INTERVAL_SECONDS=300`.
- Each step error-isolated.
- Scheduler does not currently have camera/satellite monitor steps — Phase D will need new steps (Batch 4).

---

## 8. Source System Details (for reuse in Phase D)

- Source model (`NewsSource`): id, name, type, url, language, country_id, is_active, config, last_sync_at, sync_status, error_count, last_error, last_success_at, consecutive_failures, last_checked_at, collect_interval_seconds.
- Status derivation (`derive_status`) in `sources.py`.
- Connectors use `BaseConnector` (fetch/normalize/health_check), with `ConnectorRegistry` for registration and `collect()` with bounded retry (MAX_FETCH_ATTEMPTS=3, retry on 429/5xx with exponential backoff, no retry on missing-credential errors).
- SSRF protection: `fetch_bytes_safely`, `validate_public_fetch_url` (Phase 7) — important for camera/satellite URL validation.

---

## 9. Camera & Satellite Audit Results (Batch 1)

| Requirement | Status | Evidence |
|---|---|---|
| Camera integrations exist in codebase | ❌ **NOT FOUND** | grep for `camera` in backend/frontend (excluding venv) → no matches |
| Satellite integrations exist | ❌ **NOT FOUND** | grep for `sentinel|copernicus|nasa|usgs|earthdata` in backend/frontend (excluding venv) → no matches |
| Camera DB tables/columns | ❌ **NOT FOUND** | information_schema query → none |
| Satellite DB tables/columns | ❌ **NOT FOUND** | information_schema query → none |
| Public camera categories defined (Traffic, City, Weather, Environmental, Infrastructure) | ❌ **NOT DEFINED** | No code |
| Camera provider states (ACTIVE, DEGRADED, OFFLINE, BLOCKED, UNVERIFIED, NOT CONFIGURED) | ❌ **NOT IMPLEMENTED** | No code |
| Satellite provider states / data fields | ❌ **NOT IMPLEMENTED** | No code |
| Event ↔ Camera ↔ Satellite correlation logic | ❌ **NOT IMPLEMENTED** | No code |
| Existing geocoding foundation (reuse) | ✅ **AVAILABLE** | Phase C geocoding subsystem + map API fields |

---

## 10. Constraints Compliance (Batch 1)

| Constraint | Status |
|---|---|
| No production DB writes | ✅ MET (read-only queries only) |
| No schema changes | ✅ MET |
| No `docker compose down -v` | ✅ MET |
| No Nginx/compose edits | ✅ MET (the existing nginx typo remains as documented in Phases A/B) |
| No production migrations | ✅ MET |
| No fake/mock camera or satellite data | ✅ MET (none attempted) |

---

## 11. Blockers & Risks (Phase D specific)

1. **No authenticated session** — protected API QA (e.g., camera/satellite source registration endpoints) is BLOCKED until password change by account owner.
2. **Nginx edge down** — prevents unified access via `127.0.0.1:8080`; frontend/backend accessible directly (frontend :3000, backend via container exec).
3. **No camera/satellite provider credentials** (e.g., Copernicus Data Space API token, Sentinel Hub credentials, NASA Earthdata token, USGS API key) — all Phase D sources must be added as "NOT CONFIGURED" until credentials provided.
4. **No camera/satellite schema** — requires Migration Proposal (Batch 2+) per rules.
5. **3D Globe** — not present; frontend map is MapLibre 2D only.

---

## 12. Batch 1 Conclusion

Phase D Batch 1 is complete. Current state:

- **No camera intelligence sources exist** (0 of the required categories).
- **No satellite intelligence sources exist** (Copernicus, Sentinel Hub, NASA Earthdata, USGS — none configured).
- Existing sources (RSS, GDELT, NewsAPI-not-configured) are unchanged.
- The Phase C geocoding subsystem and map API enrichment provide reusable location/precision/confidence infrastructure for camera/satellite coordinates.
- All required camera/satellite features are **NOT IMPLEMENTED** and must be built in subsequent batches (per the batching plan in the Phase D instructions).

---

## 13. Next Step

Proceed to **Batch 2: Camera Provider Architecture** per the phase instructions (the audit explicitly stops before any implementation).

---

**End of Audit Report**  
**Data Source:** Read-only code inspection, DB information_schema queries, existing Phase B/C reports  
**No Production Writes Performed**
