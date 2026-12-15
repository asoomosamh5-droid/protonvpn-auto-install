# ABBAD INTEL — PART40: Backend and Frontend Image Alignment

## Project: `/home/null/التنزيلات/عباد/`

## Objective
PART40 Phase 2: Source code and running container alignment. Produces a feature-by-feature comparison of the running container image versus the host source tree, identifying gaps, drifts, and required rebuilds.

---

## 1. Backend Image Alignment

### 1.1 Image State (Running Container)

- **Image**: `newsintel_backend:latest` (sha256:461e39680a5d)
- **Built**: 2026-12-09 (3 days before PART39 start)
- **Contents of `/app/app/connectors/`**: 12 connector modules (gdelt, newsapi, rss, reddit, telegram, tiktok, x, youtube, meta, facebook, instagram, json is **MISSING** from container).
- **Contents of `/app/app/`**: Has `main.py`, `ai.py`, `collector.py`, `services/`, `db/models/`, etc. — but `connectors/json.py` absent from running container.

### 1.2 Host Source Tree (PART39 Complete)

- `backend/app/connectors/json.py` — Universal JSON Intelligence Connector with all PART38+PART39 fixes:
  - `[*]` wildcard support in `_walk_segments`
  - `_source_name`/`_source_endpoint` preservation in `normalize`
  - `normalize_article` drops `raw` key before routing
  - `_normalize_camera` recognizes `provider_camera_id` (field-mapped)
  - `_normalize_satellite` maps all 20+ fields including `acquisition_time`
  - `JSONSourceConfig`, `JSONFieldMapping`, `JSONSourceCategory` classes
  - `JSONFieldMapper.apply` with transforms (`iso8601`, `float`, `int`, `strip`)
- `backend/app/services/json_ingest.py` — `route_record_to_pipeline`, dedup, status derivation
- `backend/app/api/v1/json_sources.py` — CRUD + SSRF validation
- `backend/app/services/collector.py` — `_persist_camera_item` with CameraSource get-or-create; `_persist_satellite_item` without `last_seen_at`
- `backend/app/api/v1/ai.py` — search shadowing bug fixed (`ai_status_result` vs `status`)
- All PART38 fixes applied:
  - `json_sources.py:207` — `pagination.model_dump()` on dict → stored directly
  - `json_sources.py:261-264` — explicit NewsSource column mapping + config JSONB
  - `collector.py:_persist_camera_item` — `source_id` references CameraSource by name
- `backend/alembic/versions/p40camera001_camera_persistence.py` and `p41scene001_satellite_persistence.py` — heads not applied (operator approval)
- `backend/app/db/models/__init__.py` — SatelliteScene without `last_seen_at` column (PART39 fix); Camera with `last_seen_at` present

### 1.3 Gap Analysis: Running Container vs. Host Source

| Feature | Running Container | Host Source | Gap | Impact | Rebuild Required |
|---------|------------------|-------------|-----|--------|-----------------|
| JSON Intelligence Connector (`json.py`) | Missing from `/app/app/connectors/` | ✅ Complete (PART38+PART39) | ❌ Missing entirely | Cannot fetch/normalize JSON sources | ✅ Required |
| `_persist_camera_item` CameraSource FK | PART37 behavior (references NewsSource) | ✅ Fixed (get-or-create by name) | ❌ Critical | Camera-source linkage broken | ✅ Required |
| `[*]` wildcard in record path | PART37 behavior (returns None) | ✅ Fixed in `_walk_segments` | ❌ GeoJSON feeds yield zero records | ❌ Data loss from GeoJSON feeds | ✅ Required |
| `normalize_article` metadata preservation | Missing `_source_name`/`_source_endpoint`/`_raw_record`/`_fetched_at` | ✅ Preserved after fix | ⚠️ Downstream consumers lose provenance | ⚠️ Audit trail incomplete | ✅ Required |
| `_normalize_camera` `provider_camera_id` recognition | Legacy lookup only (`camera_id`, `id`, `provider_id`) | ✅ Fixed (checks `provider_camera_id` first) | ❌ Field-mapped records collected as 0 | ❌ Camera E2E fails | ✅ Required |
| `_persist_satellite_item` `last_seen_at` kwarg | Causes TypeError (column missing) | ✅ Fixed (removed) | ❌ Insert/update crashes | ❌ Satellite persistence broken | ✅ Required |
| JSON source admin API (`json_sources.py`) | Stale/absent endpoints | ✅ Complete (CRUD + SSRF) | ⚠️ Admin UI non-functional | ⚠️ Source management broken | ✅ Required |
| Migrations `p40camera001`/`p41scene001` | Heads not applied | ✅ Defined in alembic/versions | 🔒 Blocked (operator approval) | ⚠️ Schema drift persists | ❌ Blocked |
| Camera `last_seen_at` column | Present (from other creation paths) | ✅ Present | — | — | — |
| Satellite `last_seen_at` column | Absent (PART39 fix) | ✅ Absent (model has no such column) | — | — | — |
| Scheduler `collect_all_active` | Queries `is_active=True` | ✅ Present | — | — | — |

### 1.4 Impact Summary

- **Critical gaps**: JSON connector absent, CameraSource FK broken, `[*]` wildcard broken — these prevent any JSON source from functioning.
- **High gaps**: Metadata preservation, `provider_camera_id` recognition, satellite `last_seen_at` crash — these cause silent data loss or runtime errors.
- **Medium gaps**: Migration heads not applied — schema drift documented but not blocking runtime.
- **Low gaps**: Admin API completeness — operational but not UI-verified.

---

## 2. Frontend Image Alignment

### 2.1 Running Container State

- **Frontend image**: `newsintel-frontend:latest` (71033c398ad8, built 47 hours ago)
- **Phase E pages**: 5 pages (all present) — built and served.
- **API paths**: `/api/v1/ai/search`, `/map/overview`, etc. — wired from prior phases.
- **TypeScript**: 0 errors (`npx tsc --noEmit` passes).
- **Jest**: 36/36 tests pass (2 suites).
- **Build**: `npm run build` — 34/34 routes PASS.
- **Arabic/English i18n**: Wired with 8 new scope keys + AR/EN results/unauthorized/no_permission.
- **Source changes from PART37**: 
  - `frontend/src/app/search/page.tsx` — `useI18n()` added; scopes wired with Arabic/English keys.
  - `frontend/src/lib/i18n.tsx` — 8 new scope keys + AR/EN `results`/`unauthorized`/`no_permission`.
- **Frontend docker image**: Contains compiled source from PART37; no PART38 or PART39 frontend changes (none planned in scope).

### 2.2 Host Source Tree (PART37 State)

- `frontend/src/app/search/page.tsx` — `useI18n()` wired; 4 new scopes with AR/EN keys; i18n context provider.
- `frontend/src/lib/i18n.tsx` — 8 scope keys; `formatDistance`, `truncate`, `useInterval` hooks.
- `frontend/src/components/` — Search page with results table, loading/empty/error states; Camera/Satellite/Media/Geo pages from Phase E.
- No JSON source management UI (PART38 admin API not wired to frontend).
- `npx tsc --noEmit` → 0 errors.
- `npx jest --runInBand` → 36/36 PASS (api.test.ts + satellite-geo.test.ts).
- `npm run build` → 34/34 routes PASS.

### 2.3 Gap Analysis: Frontend

| Feature | Running Container | Host Source | Gap | Impact |
|---------|------------------|-------------|-----|--------|
| `useI18n()` + scope keys | ✅ Present | ✅ Present (same) | None | i18n complete |
| JSON source admin UI | Not implemented | PART38 API designed, no frontend wiring | ⚠️ Feature gap | Admin cannot manage JSON sources from UI |
| Camera/Satellite map pages | ✅ Phase E pages | ✅ Same | None | Map integration complete |
| Arabic/English localization | ✅ Wired | ✅ Same | None | Both languages supported |
| `npx tsc --noEmit` | 0 errors | ✅ Same | None | Type-safe |
| `npx jest --runInBand` | 36/36 PASS | ✅ Same | None | Test suite complete |
| `npm run build` | 34/34 routes | ✅ Same | None | Production build OK |

**Frontend verdict**: No gaps — PART37 frontend changes are all present and passing. No PART38 or PART39 frontend changes were required or implemented.

---

## 3. Source/Image Drift Report (Summary)

### 3.1 Feature-by-Feature Comparison

| # | Feature | Host Source Version | Running Container Version | Drift |
|---|---------|---------------------|-------------------------|-------|
| 1 | JSON Connector (`json.py`) | PART38+PART39 complete | PART37 only (missing) | **CRITICAL** — missing |
| 2 | CameraSource FK linkage | PART38 fixed (get-or-create by name) | PART37 behavior (references NewsSource.id) | **CRITICAL** |
| 3 | `[*]` wildcard record path | PART39 fixed (`_walk_segments`) | PART37 (returns None) | **CRITICAL** — GeoJSON feeds yield zero |
| 4 | `normalize_article` metadata | PART39 fixed (preserve `_source_name` etc.) | PART37 (dropped) | **HIGH** — provenance lost |
| 5 | `_normalize_camera` `provider_camera_id` | PART39 fixed (first lookup) | PART37 (legacy only) | **HIGH** — 0 cameras collected |
| 6 | `_persist_satellite_item` `last_seen_at` | PART39 fixed (removed) | PART37 (causes TypeError) | **HIGH** — crashes on insert/update |
| 7 | JSON source admin API (`json_sources.py`) | PART38 fixed (CRUD + SSRF) | PART37 (stale) | **MEDIUM** — admin non-functional |
| 8 | Migration heads `p40/p41` | PART38 defined, not applied | Same | **LOW** — blocked by operator |
| 9 | Scheduler `collect_all_active` | Present in both | Same | None |
| 10 | Frontend i18n/AR-EN | PART37 wired | PART37 wired | None |
| 11 | Frontend build/tsc/jest | PART37 | PART37 | None |

### 3.2 Drift Root Cause

- Container image `newsintel_backend:latest` was built at PART37 (2026-12-09).
- All PART38 and PART39 source fixes exist only on the **host** at `/home/null/التنزيلات/عباد/backend/`.
- The running container has not been rebuilt since before PART38 began.
- Tests (PART39) use source shadowing (`PYTHONPATH=/tmp/srccountr:/app`) to inject the host source into the container at test time.

### 3.3 Required Actions

| Action | Priority | Approval |
|--------|----------|----------|
| Rebuild backend image from host source | 🔴 Critical | 🔒 Operator (image tag change; no running container restart within PART40) |
| Rebuild frontend image (if needed) | 🟢 Low | Not required (frontend unchanged) |
| Run `docker compose` from project root | 🟢 Medium | 🟡 Awareness only (CWD mount) |
| Apply migration `p40camera001` / `p41scene001` | 🔴 Critical | 🔒 Operator (prohibited within PART40) |
| Install pgvector extension | ⚠️ Optional | 🔒 Operator |

---

## 4. Verdict

**Backend image alignment**: ❌ **NOT ALIGNED** — running container is PART37-stale; all PART38+PART39 fixes exist only on host source; requires image rebuild for production deployment.

**Frontend image alignment**: ✅ **ALIGNED** — running container and host source are in sync; no PART38/PART39 frontend changes required.

**Overall PART40 Phase 2 status**: Backend requires operator-approved image rebuild; frontend is current.
