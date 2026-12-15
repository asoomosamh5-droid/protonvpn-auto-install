# ABBAD INTEL Part 36 — Alembic Migration Safety Review Report

**Version:** 1.0  
**Date:** 2026-12-11  
**Phase:** PART 36 — Production Readiness  
**Scope:** Review of p40camera001 and p41scene001 migrations; dependency graph; current DB revision

---

## 1. Current Alembic State (live backend container)

```
alembic heads:
  p40camera001 (head)
  p41scene001 (head)

alembic current:
  p27alert001

alembic history:
  <base> -> 38c07cb06482
  38c07cb06482 -> p4social001
  p4social001 -> p5ai0002
  p5ai0002 -> p6map001 (branchpoint)
  p6map001 -> p7idx001
  p7idx001 -> p40camera001 (head)
  p7idx001 -> p22abbad001 -> p27alert001
  p27alert001 -> p41scene001 (head)
```

**Two independent heads:** `p40camera001` (from `p7idx001`) and `p41scene001` (after `p27alert001`).

---

## 2. Migration Files Review

### p40camera001 (camera persistence)

`backend/alembic/versions/p40camera001_camera_persistence.py`

- Revision: `p40camera001`, down_revision: `p7idx001`
- Creates `camera_sources`, `cameras` tables
- **Issue:** Migration does NOT include `created_at`/`updated_at` columns (TimestampMixin in models adds them)

### p41scene001 (satellite persistence)

`backend/alembic/versions/p41scene001_satellite_persistence.py`

- Revision: `p41scene001`, down_revision: `p27alert001`
- Creates `satellite_scenes` table
- **Includes** `created_at`/`updated_at` (lines 70-71)

---

## 3. DB Schema vs Migration State

The DB already contains the tables (created outside Alembic, likely via SQLAlchemy create_all from models):

| Table | Exists | Rows | Indexes/Constraints present |
|-------|--------|------|---------------------------|
| camera_sources | YES | 0 | pkey only |
| cameras | YES | 0 | pkey + 4 ix_ + 1 uq_ |
| satellite_scenes | YES | 0 | pkey + 7 ix_ + 1 uq_ |

All indexes/unique constraints from both migrations exist:
- `uq_camera_source_provider_camera_id`, `ix_cameras_provider_status`, `ix_cameras_content_type`, `ix_cameras_country_region`, `ix_cameras_enabled_status`
- `uq_satellite_provider_scene_id`, `ix_satellite_scenes_provider_status`, `ix_satellite_scenes_availability`, `ix_satellite_scenes_acquisition`, `ix_satellite_scenes_acquisition_time`, `ix_satellite_scenes_published_time`, `ix_satellite_scenes_cloud_cover`, `ix_satellite_scenes_verified`

**alembic_version = p27alert001** (migrations not recorded).

### Model/Migration drift
- `Camera`, `CameraSource`, `SatelliteScene` models inherit `TimestampMixin` → DB tables have `created_at`/`updated_at` NOT NULL
- `p40camera001` migration omits those columns → mismatch
- `p41scene001` includes them → matches models

---

## 4. Safety Assessment

| Property | p40camera001 | p41scene001 |
|----------|--------------|-------------|
| Idempotent (IF NOT EXISTS) | YES | YES |
| Downgrade safe (IF EXISTS) | YES | YES |
| Branch dependency | from p7idx001 | after p27alert001 |
| Requires merge for simultaneous apply | YES (two heads) | YES |

The migrations are safe to re-run, but the two-head graph requires a merge strategy (Alembic merge revision) or sequential application. Because schema already exists in DB, applying would be no-op for DDL but would bump alembic_version.

---

## 5. Constraints Honored

- Migrations NOT applied (per constraint)
- alembic_version left at `p27alert001`
- No `CREATE EXTENSION vector` attempted
- No direct DDL executed

---

## 6. Gaps / Next Steps

| Gap | Severity | Next Step |
|-----|----------|-----------|
| p40camera001 missing created_at/updated_at | Medium | Fix migration file to match models (operator edit) |
| Two independent heads | High | Create Alembic merge revision OR apply sequentially with explicit commands |
| alembic_version out of sync with existing schema | Medium | Operator decides: `alembic stamp` the existing schema or apply migrations (no-op DDL) |
| Source ai.py missing Phase F code (differs from container) | High | Sync Phase F code to source |
