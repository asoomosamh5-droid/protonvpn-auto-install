# ABBAD.INTEL PART 15 — Migration Approval Plan

**Ref:** PART 15 / `.kilo/plans/`  
**Project:** ABBAD.INTEL (NewsIntelligence)  
**Status:** Draft — pending operator approval  
**Scope:** Database schema migrations in `backend/alembic/versions/`

---

## 1. Current DB Schema State

Applied alembic revision (in `alembic_version` table): **`p27alert001`**

Tables present in `public` schema with row counts:

| Table | Rows | Notes |
|---|---|---|
| `news_articles` | 214 | live data |
| `events` | 1 | live data |
| `locations` | 54 | live data |
| `countries` | 37 | live data |
| `users` | 42 | `must_change_password=true` on some |
| `alert_rules` | 0 | empty |
| `ai_jobs` | 0 | empty |
| `camera_sources` | 0 | exists, empty |
| `cameras` | 0 | exists, empty |
| `satellite_scenes` | 0 | exists, empty |

`camera_sources`, `cameras`, `satellite_scenes` tables physically exist but are **not recorded** in `alembic_version` — they were created outside alembic (or applied then the version table was reset).

---

## 2. Migration Graph

Revision graph (`revision → down_revision`):

```
38c07cb06482 (initial, head=None)
 └─ p4social001 ← initial
      └─ p5ai0002 ← p4social001
           └─ p6map001 ← p5ai0002
                └─ p7idx001 ← p6map001
                     ├─ p22abbad001 ← p7idx001  (PART 22, applied → chain continues)
                     │     └─ p27alert001 ← p22abbad001  (CURRENT APPLIED HEAD)
                     │           └─ p41scene001 ← p27alert001  ← unapplied HEAD 1
                     └─ p40camera001 ← p7idx001  ← unapplied HEAD 2 (branches off p7idx001)
```

**Alembic heads (not recorded as applied):** `p40camera001`, `p41scene001`  
Two independent heads — `p40camera001` does NOT descend from the applied revision `p27alert001`.

---

## 3. Migration Details

### `p41scene001` — Satellite scene persistence (Batch 6)

- `down_revision`: `p27alert001` (direct child of current applied revision)
- Creates: `satellite_scenes` table + 7 indexes + unique index
- `CREATE TABLE IF NOT EXISTS` / `IF NOT EXISTS` indexes → idempotent
- **Risk:** Low. Table already exists empty. Alembic upgrade would re-run CREATE IF NOT EXISTS (no-op) and record version.
- **Operator action required:** `alembic upgrade p41scene001`

### `p40camera001` — Camera persistence (Batch 4)

- `down_revision`: `p7idx001` (NOT current applied head)
- Creates: `camera_sources`, `cameras` tables + 5 indexes + unique index
- `CREATE TABLE IF NOT EXISTS` / `IF NOT EXISTS` indexes → idempotent
- **Risk:** Medium. Tables already exist empty. Alembic cannot linearize this head because `p7idx001` < `p27alert001` (ancestor). Applying `p40camera001` directly would create a branch; Alembic would error "multiple heads" unless merged.
- **Operator action required:** `alembic merge` then `upgrade`, OR manual version recording since tables already exist.

---

## 4. Recommended Resolution

### Step A — Record `p41scene001` as applied (safe, idempotent)

```bash
cd backend
docker exec -w /app newsintel_backend bash -c "alembic upgrade p41scene001"
```

Because `p41scene001` extends `p27alert001` and its DDL is `IF NOT EXISTS`, this is safe: indexes/tables already exist, no data change.

After this, `alembic_version` = `p41scene001`, and `p40camera001` remains an independent head branching from `p7idx001`.

### Step B — Resolve `p40camera001` head

Since tables already exist empty and DDL is idempotent, the cleanest operator-safe path:

Option 1 (recommended): **Merge heads** so alembic can linearize:
```bash
docker exec -w /app newsintel_backend bash -c "alembic merge p40camera001 p41scene001 -m 'merge camera and satellite heads'"
# then upgrade to merged head
docker exec -w /app newsintel_backend bash -c "alembic upgrade head"
```

Option 2: **Stamp version manually** (tables already exist, skip DDL):
```bash
docker exec -w /app newsintel_backend bash -c "alembic stamp p40camera001"
```
⚠️ This marks p40camera001 as applied without re-running DDL. Safe only because tables already exist with IF NOT EXISTS semantics.

---

## 5. What NOT to do

- Do NOT apply `p40camera001` / `p41scene001` to production without operator sign-off (both migrations carry explicit warnings).
- Do NOT drop/recreate `camera_sources`, `cameras`, `satellite_scenes` — they may hold schema references from Batch 4/6 code paths.
- Do NOT run `alembic downgrade` — not part of this scope, no rollback needed.

---

## 6. Operator Decision Required

| Item | Operator Approval Needed? | Command |
|---|---|---|
| `p41scene001` record as applied | Yes (safe, idempotent) | `alembic upgrade p41scene001` |
| `p40camera001` merge / stamp | Yes (branches from ancestor) | `alembic merge` + `upgrade` OR `alembic stamp` |

## 7. Files Affected

- `backend/alembic/versions/p40camera001_camera_persistence.py`
- `backend/alembic/versions/p41scene001_satellite_persistence.py`
- `backend/alembic/version` table (runtime)

---

**Sign-off:** Operator to confirm which step(s) to execute before Batch 4/6 runtime code paths are enabled in production.
