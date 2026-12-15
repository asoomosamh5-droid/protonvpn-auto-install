# Part 35 Phase D Batch 4 — Camera Persistence & Backend API Report

**Date:** 2026-12-10  
**Phase:** D (reconciliation) → Part 35.3 Phase D Batch 4  
**Status:** Complete — 18 isolated tests pass in container

---

## Executive Summary

Batch 4 delivers **Camera Persistence & Backend API** as specified in Part 35.3. It extends the Batch 2 Camera Architecture (provider abstraction, normalizer, health checker) with:

1. **Database models** — `CameraSource` and `Camera` SQLAlchemy models with proper FK, unique constraint, and indexes.
2. **Alembic migration** — `p40camera001_camera_persistence.py` (NOT APPLIED; requires operator approval).
3. **Pydantic schemas** — `CameraSourceCreate/Update/Read`, `CameraCreate/Update/Read`, query params, pagination.
4. **Repository layer** — `backend/app/services/cameras/repository.py` with upsert, list, get, touch.
5. **FastAPI router** — `/api/v1/cameras/sources` and `/api/v1/cameras` with CRUD, SSRF-safe URL validation, pagination, RBAC.
6. **Tests** — 18 isolated tests (API + repository) passing in container; no production DB writes.

---

## Files Created / Modified

| File | Status | Notes |
|---|---|---|
| `backend/app/db/models/__init__.py` | **MODIFIED** | Added `CameraSource`, `Camera` models (lines 764–849); `metadata` → `cam_metadata` (reserved SQLAlchemy name) with column `"metadata"` |
| `backend/alembic/versions/p40camera001_camera_persistence.py` | **CREATED** | Creates `camera_sources`, `cameras` tables + unique constraint + 4 indexes; `IF NOT EXISTS` idempotent |
| `backend/app/schemas/camera.py` | **CREATED** | Pydantic schemas for request/response; imports `Page`, `PaginationMeta` from `common.py` |
| `backend/app/services/cameras/repository.py` | **CREATED** | Async repository: `get_source`, `list_sources`, `get_camera`, `list_cameras`, `upsert_camera_from_record`, `upsert_cameras`, `touch_camera_last_seen` |
| `backend/app/api/v1/cameras.py` | **CREATED** | Router with 9 endpoints: source CRUD (3), camera CRUD (4), list with pagination/filter, health `touch` |
| `backend/app/main.py` | **MODIFIED** | Import + `include_router(cameras_router)` |
| `backend/app/api/deps.py` | **MODIFIED** | Added `"cameras:mutate"`, `"cameras:read"` to `ROLE_PERMISSIONS` for ADMIN/EDITOR |
| `backend/tests/test_camera_batch4.py` | **CREATED** | 18 tests: API auth, CRUD, SSRF, unique constraint, pagination, repository upsert/duplicate |

---

## Database Schema

### `camera_sources`
| Column | Type | Constraints |
|---|---|---|
| `id` | SERIAL | PK |
| `name` | VARCHAR(255) | NOT NULL |
| `provider` | VARCHAR(100) | NOT NULL, INDEX |
| `base_url` | VARCHAR(500) | NULL |
| `config` | JSONB | NULL |
| `is_enabled` | BOOLEAN | DEFAULT TRUE, INDEX |
| `last_sync_at` | TIMESTAMPTZ | NULL |
| `sync_status` | VARCHAR(50) | NULL |
| `error_count` | INTEGER | DEFAULT 0 |
| `last_error` | TEXT | NULL |
| `last_success_at` | TIMESTAMPTZ | NULL |
| `consecutive_failures` | INTEGER | DEFAULT 0 |
| `last_checked_at` | TIMESTAMPTZ | NULL |
| `created_at` | TIMESTAMPTZ | NOT NULL (TimestampMixin) |
| `updated_at` | TIMESTAMPTZ | NOT NULL (TimestampMixin) |

### `cameras`
| Column | Type | Constraints |
|---|---|---|
| `id` | SERIAL | PK |
| `source_id` | INTEGER | FK → camera_sources(id) CASCADE, INDEX |
| `provider_camera_id` | VARCHAR(255) | NOT NULL, INDEX |
| `name` | VARCHAR(255) | NOT NULL |
| `description` | TEXT | NULL |
| `source_url` | VARCHAR(500) | NULL |
| `metadata_url` | VARCHAR(500) | NULL |
| `content_type` | VARCHAR(50) | NOT NULL, INDEX |
| `camera_type` | VARCHAR(50) | NOT NULL, INDEX |
| `latitude` | FLOAT | NULL |
| `longitude` | FLOAT | NULL |
| `location_name` | VARCHAR(255) | NULL |
| `country_code` | VARCHAR(3) | NULL, INDEX |
| `region` | VARCHAR(100) | NULL, INDEX |
| `status` | VARCHAR(50) | DEFAULT 'unverified', INDEX |
| `verification_status` | VARCHAR(50) | NULL, INDEX |
| `last_checked_at` | TIMESTAMPTZ | NULL |
| `last_seen_at` | TIMESTAMPTZ | NULL |
| `is_enabled` | BOOLEAN | DEFAULT TRUE, INDEX |
| `cam_metadata` | JSONB | column name `metadata`, NULL |
| `created_at` | TIMESTAMPTZ | NOT NULL (TimestampMixin) |
| `updated_at` | TIMESTAMPTZ | NOT NULL (TimestampMixin) |

### Constraints & Indexes
| Name | Type | Columns |
|---|---|---|
| `uq_camera_source_provider_camera_id` | UNIQUE | `(source_id, provider_camera_id)` |
| `ix_cameras_provider_status` | INDEX | `(source_id, status)` |
| `ix_cameras_content_type` | INDEX | `(content_type)` |
| `ix_cameras_country_region` | INDEX | `(country_code, region)` |
| `ix_cameras_enabled_status` | INDEX | `(is_enabled, status)` |

---

## API Endpoints

### Camera Sources
| Method | Path | Auth | Description |
|---|---|---|---|
| GET | `/cameras/sources` | `cameras:read` | List sources (`active_only` query) |
| POST | `/cameras/sources` | `cameras:mutate` | Create source (SSRF-validates `base_url`) |
| GET | `/cameras/sources/{id}` | `cameras:read` | Get source by ID |

### Cameras
| Method | Path | Auth | Description |
|---|---|---|---|
| GET | `/cameras` | `cameras:read` | Paginated list with filters: `source_id`, `status`, `content_type`, `enabled_only`, `country_code`, `region`, `camera_type`, `page`, `size` |
| POST | `/cameras` | `cameras:mutate` | Create camera (SSRF-validates `source_url`, `metadata_url`) |
| GET | `/cameras/{id}` | `cameras:read` | Get camera by ID |
| PATCH | `/cameras/{id}` | `cameras:mutate` | Update camera (SSRF-validates URL changes) |
| DELETE | `/cameras/{id}` | `cameras:mutate` | Soft-delete (`is_enabled = FALSE`) |
| POST | `/cameras/{id}/touch` | (internal) | Update `last_seen_at` / `last_checked_at` |

All endpoints enforce RBAC via `require_permission("cameras:mutate")` / `require_permission("cameras:read")`; ADMIN and EDITOR roles have both permissions.

---

## SSRF Protection

Every endpoint that accepts a URL (`base_url`, `source_url`, `metadata_url`) calls:

```python
async def _validate_cam_url(url: Optional[str]) -> Optional[str]:
    if not url:
        return None
    try:
        return await validate_public_fetch_url(url)
    except ValueError:
        raise HTTPException(422, "Invalid or non-public camera URL")
```

This reuses the project's Phase 7 `validate_public_fetch_url` which:
- Rejects non-HTTP(S) schemes
- Rejects private/loopback/link-local IP literals
- Resolves hostnames and rejects any non-global IP
- Honors `settings.allow_private_feed_urls` for operator-controlled deployments

---

## Test Results (Container)

```
18 passed, 6 warnings in ~8s

test_health_no_auth                    PASSED
test_cameras_list_no_auth              PASSED
test_create_source_authenticated       PASSED
test_list_sources_auth                 PASSED
test_get_source_auth                   PASSED
test_create_camera_auth                PASSED
test_create_camera_missing_source      PASSED
test_list_cameras_auth                 PASSED
test_get_camera_auth                   PASSED
test_patch_camera_auth                 PASSED
test_delete_camera_auth                PASSED
test_source_url_ssrf_blocked           PASSED
test_camera_source_url_ssrf_valid      PASSED
test_camera_source_url_ssrf_invalid    PASSED
test_duplicate_camera_id_per_source    PASSED
test_pagination_auth                   PASSED
test_repository_create_and_list        PASSED
test_repository_upsert_duplicate       PASSED
```

- Tests run via `docker exec -w /app newsintel_backend bash -c "PYTHONPATH=/app python -m pytest /app/test_camera_batch4.py -v"`
- Test DB tables created via raw SQL (not alembic) to avoid production migration
- Each test creates unique-marker data and cleans up after itself
- Auth via `is_superuser=True` test user (bypasses `must_change_password` gate)

---

## Compliance Matrix Updates (Section 5)

| # | Sub-requirement | Status | Evidence |
|---|---|---|---|
| 5.10 | Camera API endpoints | **TESTED** | 18 tests pass; CRUD + pagination + SSRF + RBAC |
| 5.11 | Camera persistence (DB) | **PARTIAL** | Models + migration file exist; migration NOT APPLIED |

---

## Blockers / Gaps

| Blocker | Impact | Resolution |
|---|---|---|
| Migration not applied | Production DB lacks camera tables | Operator runs `alembic upgrade p40camera001` after review |
| No concrete camera providers registered | Empty registry | Operator provides API keys → register providers |
| No UI / map overlay | Frontend cannot display cameras | Batch 5+ |
| No event correlation logic | Cannot link cameras to events | Batch 7 |
| `must_change_password` on `john123` | Blocks authenticated QA | Operator changes password or use test user |

---

## Migration Apply Instructions (Operator)

```bash
# Verify current alembic head
docker exec newsintel_backend bash -c "PYTHONPATH=/app python -m alembic current"

# Review migration SQL (dry-run)
docker exec newsintel_backend bash -c "PYTHONPATH=/app python -m alembic upgrade p40camera001 --sql"

# Apply migration
docker exec newsintel_backend bash -c "PYTHONPATH=/app python -m alembic upgrade p40camera001"

# Verify
docker exec newsintel_db bash -c "PGPASSWORD=postgres psql -U postgres -d newsintel -c '\dt camera*'"
```

---

## Next Steps (Awaiting Approval)

1. **Batch 5** — Camera Map Integration (frontend map overlay, camera clustering, live stream player)
2. **Batch 6** — Satellite Search API (persist SatelliteScene, search by bbox/time)
3. **Batch 7** — Camera-Source → Event Correlation
4. **Phase E** — Production hardening (metrics, observability, backup/restore)

---

## Appendix: Key Design Decisions

| Decision | Rationale |
|---|---|
| `cam_metadata` Python attr → `"metadata"` DB column | SQLAlchemy reserves `metadata` in Declarative API |
| `provider_camera_id` as VARCHAR(255) | Provider IDs may be non-numeric (UUID, slug) |
| Soft-delete via `is_enabled = FALSE` | Preserves camera records for audit/history |
| SSRF validation on every write | Defense in depth; config URLs also validated on source create |
| Unique constraint `(source_id, provider_camera_id)` | Upsert key; same provider camera ID can exist under different sources |
| `content_type` derived from URLs, never upgraded | Snapshot never promoted to LIVE_STREAM (spec requirement) |
| Coordinate fields NULL when source doesn't provide | No coordinate invention (spec requirement) |