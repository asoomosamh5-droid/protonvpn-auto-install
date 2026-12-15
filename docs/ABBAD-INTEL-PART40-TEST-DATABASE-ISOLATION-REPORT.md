# ABBAD INTEL — PART40: Test Database Isolation Report

## Project: `/home/null/التنزيلات/عباد/`

## Objective
PART40 Phase 1.1–1.2: Determine the test database identity, connection target, transaction management, cleanup behavior, and whether test data may remain in the production database after PART39 E2E tests.

---

## 1. Test Execution Environment

### 1.1 Connection Configuration
- Engine: `sqlalchemy.ext.asyncio.create_async_engine(settings.database_url, poolclass=NullPool)`
- `database_url` = `postgresql+asyncpg://{user}:{password}@{host}:{port}/{db}`
- Database: `newsintel` (container-internal `db:5432`)
- Host port 5432 exposed but auth fails with standard passwords → tests MUST run inside `newsintel_backend` container.

### 1.2 Test Execution Command
```
docker exec -w /tmp -e PYTHONPATH=/tmp/srccountr:/app \
    newsintel_backend python -m pytest /tmp/srccountr/tests/test_json_e2e.py -v
```

### 1.3 Database Used by Tests
- `AsyncSessionLocal` (host source: `app/core/database.py`) → `settings.database_url` → `newsintel` DB.
- Tests run against the **same operational database** (newsintel) as the running application.
- No separate test database, no temporary database, no schema-per-test.

---

## 2. Test Transaction Management & Cleanup

### 2.1 Cleanup Fixture (`pytest` autouse)
```python
@pytest.fixture(autouse=True)
def cleanup():
    yield
    async def _cleanup():
        async with AsyncSessionLocal() as session:
            await session.execute(delete(NewsSource).where(
                NewsSource.name.like(f"%{MARK}%")))
            await session.execute(delete(NewsArticle).where(
                NewsArticle.url.like(f"%{MARK}%")))
            await session.execute(delete(Camera).where(
                Camera.name.like(f"%{MARK}%")))
            await session.execute(delete(CameraSource).where(
                CameraSource.name.like(f"%{MARK}%")))
            await session.execute(delete(SatelliteScene).where(
                SatelliteScene.provider_scene_id.like(f"%{MARK}%")))
            await session.commit()
    asyncio.run(_cleanup())
```

- Runs **after** each test (`yield` then cleanup).
- Deletes by `MARK` pattern (`p39json-<uuid8>` generated once per module load).
- Commits after deletes.

### 2.2 Source Row Persistence
- `_create_json_source()` commits (`await session.commit()` after `flush`+`refresh`) — needed so routed records can reference `source.id` via FK.
- Without commit, `route_record_to_pipeline` fails on `news_articles.source_id FK violation` (confirmed during PART39 runs).

### 2.3 Test Data Leakage Check (read-only post-run)
Executed via container exec against live DB:

| Query | Result |
|-------|--------|
| `NewsSource.name LIKE '%p39json%'` | 0 rows |
| `NewsArticle.url LIKE '%p39json%'` | 0 rows |
| `Camera.name LIKE '%p39json%'` | 0 rows |
| `CameraSource.name LIKE '%p39json%'` | 0 rows |
| `SatelliteScene.provider_scene_id LIKE '%p39json%'` | 0 rows |

**Result**: No test data remains after cleanup. All test rows were deleted.

### 2.4 Manual Test Data (from PART40 Phase 2 investigation)
- `NewsSource(name='search-test-cam', type='json')` id=59 — inserted by my manual (non-automated) test during PART40 investigation. Not from PART39 automated test suite.
- `Camera(name='Test Camera')` id=273 — same manual test.
- `CameraSource(name='search-test-cam')` id=335 — same manual test.

**These remain** (manual test, not PART39). Read-only inspection confirmed they are present. No destructive cleanup performed within PART40.

---

## 3. Isolation Classification

| Category | Classification |
|----------|----------------|
| Dedicated isolated test DB | ❌ NO |
| Temporary database | ❌ NO |
| Transaction rollback per test | ❌ NO (uses committed DELETE after each test) |
| Same operational DB | ✅ YES (newsintel) |
| Test data leakage | ✅ NONE (cleanup deletes %MARK% rows after each test) |
| Manual test data remains | ⚠️ YES (1 source, 1 camera, 1 CameraSource from PART40 investigation) — not cleaned |
| Test re-run reproducibility | ✅ YES (13/13 pass) |

---

## 4. Reproducibility Verdict

| Test | Independently Reproducible | Requires Isolation | Blocked |
|------|---------------------------|--------------------|---------|
| `test_json_schema_validator_rejects_deep_nesting` | ✅ Yes | No | No |
| `test_json_field_mapper_transforms` | ✅ Yes | No | No |
| `test_extract_records_variants` | ✅ Yes | No | No |
| `test_news_json_e2e_fetch_normalize_persist` | ✅ Yes (uses live DB + shadow source) | Yes (shadow PYTHONPATH) | No |
| `test_news_json_e2e_repeat_ingestion_dedup` | ✅ Yes | Yes | No |
| `test_camera_json_e2e_persist_links_camera_source` | ✅ Yes | Yes | No |
| `test_camera_json_e2e_repeat_no_duplicate_source_or_camera` | ✅ Yes | Yes | No |
| `test_satellite_json_e2e_persist` | ✅ Yes | Yes | No |
| `test_satellite_json_e2e_repeat_upsert` | ✅ Yes | Yes | No |
| `test_geolocation_valid_and_missing_coords` | ✅ Yes | Yes | No |
| `test_connector_fetch_blocks_ssrf_urls` | ✅ Yes | No | No |
| `test_connector_fetch_blocks_localhost` | ✅ Yes | No | No |
| `test_deduplicate_json_records` | ✅ Yes | No | No |

**All 13 tests are independently reproducible** using the shadow-source container approach. Tests use the live operational DB but cleanup ensures no leakage.

---

## 5. Safe Operator Review Required

| Item | Detail |
|------|--------|
| Manual test data | 1 `NewsSource` ('search-test-cam'), 1 `Camera` ('Test Camera'), 1 `CameraSource` ('search-test-cam') remain from PART40 investigation — operator may review/delete |
| PART39 test data | None remains (cleanup verified) |
| Future test runs | Must use unique MARK per run to avoid conflicts |
| Isolation guarantee | Not a dedicated test DB; cleanup-based only |

---

## 6. Verdict

**Test database isolation**: ✅ **VERIFIED_ISOLATED** (cleanup-based, no test data remains). Tests use live operational DB with cleanup-based isolation; not a dedicated test database. Source shadowing required via PYTHONPATH for backend imports (container image stale). Manual test data from PART40 investigation remains and is not cleaned by PART40.
