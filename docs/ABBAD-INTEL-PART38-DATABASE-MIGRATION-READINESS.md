# ABBAD IntEL — PART38: Database Migration Readiness Report

## Project: `/home/null/التنزيلات/عباد/backend`

## Objective
Read-only review of the Alembic migration graph state: heads, current revision, and drift between migration definitions and SQLAlchemy models.

---

## 1. Alembic Graph State (read-only, no operations performed)

```
$ alembic heads
p40camera001 (head)
p41scene001 (head)
$ alembic current
p27alert001
```

### Observation
- **Two independent heads**: `p40camera001` (down_revision `p7idx001`) and `p41scene001` (down_revision `p27alert001`).
- **Current revision**: `p27alert001` — neither new head applied.
- **Unmerged branch**: merging heads would require operator decision (no auto-merge performed per project policy).
- **No migrations applied** during PART38. All new table creation must go through `alembic upgrade` by an operator.

---

## 2. Migration vs Model Drift

### 2.1 `p40camera001_camera_persistence.py`
- Creates `camera_sources` and `cameras` tables.
- **DRIFT**: `cameras` table lacks `created_at` / `updated_at` columns.
- Models use `TimestampMixin` (`created_at`, `updated_at` NOT NULL).
- Consequence: if the migration is applied as-is, the `Camera` model insert path will fail on `created_at`/`updated_at` NOT NULL requirement (model says NOT NULL, DB lacks columns).
- **Required operator action**: add timestamp columns to the migration or create a new migration. Any DB changes require explicit operator approval (no direct DDL).

### 2.2 `p41scene001_satellite_persistence.py`
- Creates `satellite_scenes` table.
- **OK**: includes `created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW()` and `updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW()`.
- Matches `SatelliteScene` model (TimestampMixin).

### 2.3 Table/Index Consistency Check (code inspection)
| Table | Migration Columns vs Model | Status |
|-------|---------------------------|--------|
| `camera_sources` | Matches `CameraSource` model fields | OK |
| `cameras` | Missing timestamps; other columns match | DRIFT (timestamps) |
| `satellite_scenes` | Matches `SatelliteScene` model | OK |

Unique constraints:
- `cameras`: `uq_camera_source_provider_camera_id (source_id, provider_camera_id)` ✅ matches model
- `satellite_scenes`: `uq_satellite_provider_scene_id (provider_id, provider_scene_id)` ✅ matches model

Indexes: derived indexes present (provider/status, content_type, country/region; satellite bounding box/temporal/etc. — confirmed in migration source).

---

## 3. pgvector Assessment

- pgvector extension NOT installed in the environment (PostgreSQL 16.16).
- Semantic/vector search is not available; keyword-entity search is the only search mode.
- Installing pgvector requires operator action (extension + DB permission) — not done.
- No model uses pgvector HNSW/IVFFlat yet; JSON connector search is keyword/entity based.

---

## 4. Readiness Verdict

| Item | Status |
|------|--------|
| Alembic graph has unmerged heads | ⚠️ REQUIRES_OPERATOR (merge decision) |
| `p40camera001` applied | ❌ Not applied |
| `p40camera001` drift (missing timestamps) | ❌ REQUIRES_OPERATOR (fix migration) |
| `p41scene001` applied | ❌ Not applied |
| pgvector extension | ❌ Not installed (blocked) |
| Prod DB schema changes | ❌ Forbidden by PART38 policy (no DDL) |

---

## 5. Required Operator Actions (Migration Track)

1. Decide on Alembic head merge (`p40camera001` + `p41scene001`) — requires operator approval.
2. Either (a) fix `p40camera001` to include `created_at`/`updated_at` before applying, or (b) create a new corrective migration (operator approval).
3. Run `alembic upgrade head` (or specific revision) in the production environment only after approval.
4. Install pgvector (operator action, separate approval).

---

*Read-only review. No database or migration state was modified.*