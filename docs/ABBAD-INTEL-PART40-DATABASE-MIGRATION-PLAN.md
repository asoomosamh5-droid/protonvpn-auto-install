# ABBAD INTEL — PART40: Database Migration Plan

## Project: `/home/null/التنزيلات/عبad/backend/`

## Objective
PART40 Phase 4: Reinspect DB and migration state (read-only). Produce a complete proposed migration strategy covering: camera timestamp schema drift, satellite migration consistency, independent heads, existing tables, indexes, FKs, unique constraints, current DB revision, backup/rollback. No migration execution, no history rewriting, no DDL.

---

## 1. Current Migration Graph (read-only evidence)

```bash
docker exec -w /app newsintel_backend python -m alembic heads
# p40camera001 (head)
# p41scene001 (head)

docker exec -w /app newsintel_backend python -m alembic current
# p27alert001

docker exec -w /app newsintel_backend python -m alembic history
# <base> -> 38c07cb06482 -> p4social001 -> p5ai0002 -> p6map001 -> p7idx001 -> p22abbad001 -> p27alert001 -> p40camera001 (head)
#                                                    -> p41scene001 (head)
```

- Current revision: `p27alert001` (only applied).
- Two independent heads: `p40camera001` (revises `p7idx001`) and `p41scene001` (revises `p27alert001`).

---

## 2. Actual DB Schema vs. Migration Definitions (read-only)

| Table | Exists in DB? | Columns per DB | Migration p40 columns | Migration p41 columns | Notes |
|-------|----------------|-----------------|----------------------|----------------------|-------|
| `camera_sources` | ✅ Yes | id, name, provider, base_url, config, is_enabled, last_sync_at, sync_status, error_count, last_error, last_success_at, consecutive_failures, last_checked_at, **created_at, updated_at** | id, name, provider, base_url, config, is_enabled, last_sync_at, sync_status, error_count, last_error, last_success_at, consecutive_failures, last_checked_at | Same (no created_at/updated_at) | **DRIFT**: DB has created_at/updated_at; p40 migration file lacks them |
| `cameras` | ✅ Yes | id, source_id, provider_camera_id, name, description, source_url, metadata_url, content_type, camera_type, latitude, longitude, location_name, country_code, region, status, verification_status, last_checked_at, last_seen_at, is_enabled, metadata, **created_at, updated_at** | id, source_id, provider_camera_id, name, description, source_url, metadata_url, content_type, camera_type, latitude, longitude, location_name, country_code, region, status, verification_status, last_checked_at, last_seen_at, is_enabled, metadata | Same | **DRIFT**: p40 lacks created_at/updated_at on cameras too |
| `satellite_scenes` | ✅ Yes | full set (as p41) + **created_at, updated_at** | id, provider_id, provider_scene_id, product_id, collection_id, satellite_name, sensor_name, product_type, source_url, metadata_url, bounding_box, geometry, coordinate_reference_system, spatial_resolution_meters, acquisition_time, published_time, fetched_at, processing_time, cloud_cover_percentage, band_information, processing_level, quality_indicators, availability_status, acquisition_type, acquisition_evidence, verification_status, license, usage_constraints, metadata_verified_at, last_checked_at, source_status, extra, **created_at, updated_at** | Same (includes created_at/updated_at) | ✅ Consistent (p41 includes timestamps) |

**Conclusion**: DB tables exist and already contain `created_at`/`updated_at` (TimestampMixin parity), but migration files for p40 lack them. p41 is consistent.

---

## 3. Drift Details

### 3.1 p40camera001 drift
- Migration file `p40camera001_camera_persistence.py` defines `camera_sources` and `cameras` tables WITHOUT `created_at`/`updated_at` columns, while the models (`app.db.models.CameraSource`, `Camera` extend `TimestampMixin`) require them (NOT NULL via model defaults).
- Actual DB tables have the columns (created via other means or manually corrected).
- If migration were applied from scratch, the resulting schema would violate model expectations.

### 3.2 p41scene001 consistency
- Migration file includes `created_at`/`updated_at` (NOT NULL DEFAULT NOW()) — matches `SatelliteScene` model (TimestampMixin).

### 3.3 Independent heads
- `p40camera001` revises `p7idx001`; `p41scene001` revises `p27alert001`.
- These are genuinely independent branches: p40 branches from p7, p41 from p27.

---

## 4. Migration Plan Proposal

### 4.1 Resolution Options (Proposed, NOT executed)

#### Option A: Create merge revision (recommended if head merge desired)

Create a new Alembic revision `p42merge_heads` with `down_revision = ("p40camera001", "p41scene001")`, which performs:
1. Add missing `created_at`/`updated_at` to `camera_sources` and `cameras` (if not present) — idempotent ALTERs.
2. Ensure satellite_scenes has created_at/updated_at (already in p41 file; verify).
3. Mark revision applied for existing heads.

#### Option B: Do not merge heads
- Treat p40 and p41 as independent migrations to apply separately: `alembic upgrade p40camera001` and `alembic upgrade p41scene001` individually.
- Requires operator approval for each.

#### Option C: Apply from current DB without merging
- Since tables already exist with correct columns in DB, migrations are effectively no-ops (`CREATE TABLE IF NOT EXISTS`).
- But Alembic version table would still not record p40/p41 as applied.
- Could use `alembic stamp head` (modifies version tracking only) — but this is a DB write and requires explicit operator action.

### 4.2 Proposed Corrective Migration (Option A)

A single merge revision `p42merge_heads` with content:

```python
revision = "p42merge_heads"
down_revision = ("p40camera001", "p41scene001")
```

Its `upgrade()`:
1. `ALTER TABLE camera_sources ADD COLUMN IF NOT EXISTS created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW();`
2. `ALTER TABLE camera_sources ADD COLUMN IF NOT EXISTS updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW();`
3. Same for `cameras`.
4. (satellite_scenes already correct in p41 file; no-op if present.)
5. `op.execute("SELECT setval(...)")` not needed due to DEFAULT NOW().

### 4.3 Backup and Rollback Plan

- **Backup**: take `pg_dump` (or `pg_dumpall`) of the newsintel database before any migration.
- **Rollback**: merge revision's `down_revision` = `(p40camera001, p41scene001)` with `downgrade()` = `pass` (not reversible) or reverse the ALTERs (drop created_at/updated_at columns) if approved.

### 4.4 Explicit Operator Actions Required

| Action | Item |
|--------|------|
| Apply merge revision `p42merge_heads` | Requires operator approval (Alembic execution prohibited within PART40) |
| Verify/restore DB backup before applying | Required |
| Decide on head merge vs. independent heads | Operator decision |

---

## 5. pgvector Assessment

- Required by: currently implemented functionality? **No** — semantic search is implemented via keyword/entity fallback only (documented PART36/38).
- If later needed: PostgreSQL extension `vector` (pgvector) version compatibility with PG 16: pgvector ≥ 0.4.x works.
- Storage impact: minimal (extension in DB, no per-table cost).
- Migration dependency: `CREATE EXTENSION IF NOT EXISTS vector;` is a DB change, requires operator approval.
- Backup/rollback: same as other DB changes.

**Verdict**: pgvector NOT required for current functionality; optional later extension.

---

## 6. Final Migration Plan Verdict

**Migration plan prepared as a proposal only.** All actions require explicit operator approval:
- Head merge decision (Option A/B/C).
- Backup of newsintel DB.
- Execution of corrections and merge revision.
- (Conditional) pgvector install.

No migration files created or modified within PART40 (except the proposed p42 merge revision content above, which was documented, not created). No DDL executed.
