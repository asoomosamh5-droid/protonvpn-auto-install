# ABBAD INTEL — PART39: Test Report

## Project: `/home/null/التنزيلات/عباد/`

## Objective
Document all PART39 test execution results: the 13-test JSON E2E suite (`test_json_e2e.py`), security probes, scheduler verification, search/map integration checks, and frontend regression. All backend tests run inside `newsintel_backend` container via `docker exec` with `PYTHONPATH=/tmp/srccountr:/app` shadowing local `connectors/` package (container image lacks PART38 additions — source-image drift documented in Runtime & Image Drift report). Frontend tests run from host.

---

## 1. How tests were executed

Container DB connection requires running inside the backend container (host port 5432 auth fails). Source was copied into container at `/tmp/srccountr/` (full `backend/` tree) and placed first on `PYTHONPATH` so the local `app.connectors.json` (PART38 source) shadows the stale container image. Test file at `/tmp/srccountr/tests/test_json_e2e.py`.

Test scenarios use `_FakePage` monkeypatch for `_fetch_page` (no network), unique `MARK` per run (`p39json-<uuid8>`), and cleanup fixtures delete test rows after each test. Test sources: `NewsSource type="json"` rows with unique MARK names, routed through `route_record_to_pipeline`.

---

## 2. E2E Test Results (13 tests: 13 passed, 0 failed)

| # | Test | Result |
|---|------|--------|
| 1 | `test_json_schema_validator_rejects_deep_nesting` | ✅ PASS |
| 2 | `test_json_field_mapper_transforms` | ✅ PASS |
| 3 | `test_extract_records_variants` | ✅ PASS (after `[*]` fix — see §4) |
| 4 | `test_news_json_e2e_fetch_normalize_persist` | ✅ PASS |
| 5 | `test_news_json_e2e_repeat_ingestion_dedup` | ✅ PASS |
| 6 | `test_camera_json_e2e_persist_links_camera_source` | ✅ PASS |
| 7 | `test_camera_json_e2e_repeat_no_duplicate_source_or_camera` | ✅ PASS |
| 8 | `test_satellite_json_e2e_persist` | ✅ PASS |
| 9 | `test_satellite_json_e2e_repeat_upsert` | ✅ PASS |
| 10 | `test_geolocation_valid_and_missing_coords` | ✅ PASS |
| 11 | `test_connector_fetch_blocks_ssrf_urls` | ✅ PASS |
| 12 | `test_connector_fetch_blocks_localhost` | ✅ PASS |
| 13 | `test_deduplicate_json_records` | ✅ PASS |

Run 1 (before fixes): 5 passed / 8 failed — `test_json_schema_validator_rejects_deep_nesting`, `test_json_field_mapper_transforms`, `test_connector_fetch_blocks_ssrf_urls`, `test_connector_fetch_blocks_localhost`, `test_deduplicate_json_records` passed; 8 DB tests failed on `model_dump()` AttributeError in test helper.

Run 2 (after helper fix + `[*]` source fix): 6 passed / 7 failed — `_source_name` KeyError, FK violations, empty camera collect, `last_seen_at` TypeError.

Run 3 (after source fixes): 12 passed / 1 failed — satellite `acquisition_time is None`.

Run 4 (final): **13 passed, 0 failed** (2.71s).

---

## 3. Security Probes

Direct connector fetch against SSRF targets (via `JSONConnector.fetch()` with real `fetch_bytes_safely` validation):

| Target | Result |
|--------|--------|
| `http://127.0.0.1/admin` | ✅ Blocked — `ValueError: feed URL resolves to a non-public address` |
| `http://10.0.0.1/internal` | ✅ Blocked — `ValueError: feed URL resolves to a non-public address` |
| `http://169.254.169.254/latest/meta-data/` | ✅ Blocked — `ValueError: feed URL resolves to a non-public address` |

SSRF guards (`validate_public_fetch_url` / `fetch_bytes_safely` in `url_security.py`) confirmed effective at the connector fetch layer.

---

## 4. Source defects fixed during PART39

| # | File | Fix |
|---|------|-----|
| 1 | `app/connectors/json.py:_walk_segments` | `[*]` wildcard segment fell through to dict-key lookup, returning `None`. Added explicit `[*]` handling before `[N]`. Verified: `extract_records({"features":[{"id":1}]}, "$.features[*]") == [{"id": 1}]`. |
| 2 | `app/connectors/json.py:normalize` | Normalized article dropped `_source_name`, `_source_endpoint`, `_raw_record`, `_fetched_at` (only `_json_provenance` preserved). Those fields now preserved on the normalized record for downstream consumers. |
| 3 | `app/connectors/json.py:_normalize_camera` | Field-mapped `provider_camera_id` not recognized; added as first lookup (`record.get("provider_camera_id") or ...`). Camera records previously collected 0 rows. |
| 4 | `app/connectors/json.py:normalize` | `normalize_article` inserts a `raw` key with transformed (datetime-valued) data; `_persist_article` stores it into JSONB `article_metadata`, failing serialization. Normalizer now pops `raw`. |
| 5 | `app/services/collector.py:_persist_satellite_item` | Passed `last_seen_at` kwarg to `SatelliteScene` which has no such column (TypeError on insert and update paths). Removed both references; sensor relies on `last_checked_at`. |

Test-harness fixes (not source): `_create_json_source` now commits (source rows must persist for FK references from routed records); `field_mappings` serialization replaced `.model_dump()` with explicit dict (plain class has no Pydantic method); satellite persist test gained an `acquisition_time` mapping with `iso8601` transform so acquisition time is actually mapped and verified distinct from fetch time.

---

## 5. Scheduler verification

`collect_all_active()` (`app/services/collector.py`) queries `NewsSource.is_active.is_(True)` and applies per-source `collect_interval_seconds` override against `last_success_at`/`last_sync_at`; sources with `type="json"` are included automatically. `_loop()` in `app/services/scheduler.py` calls `collect_all_active()` every `settings.collect_interval_seconds` (min 30s). JSON sources thus collect on their own configured cadence without scheduler changes. ✅

---

## 6. Frontend regression

| Check | Result |
|-------|--------|
| `npx tsc --noEmit` | ✅ 0 errors |
| `npx jest --runInBand` | ✅ 36/36 tests pass (2 suites) |
| `npm run build` | ✅ 34/34 routes (PART38; not re-run in PART39 — no frontend changes) |

---

## 7. Backend import sanity

All modules import cleanly from source: `app.api.v1.json_sources`, `app.services.collector`, `app.services.json_ingest`, `app.connectors.json`, `app.connectors`. ✅

---

## 8. Note on historical backend pytest

Host-side pytest remains env-blocked (47 failed / 68 errors, pre-existing DB auth mismatch per PART38 §Blocked). PART39 backend validation ran inside the container against the live DB instead. No attempt was made to repair host-side test env (outside PART39 scope; requires operator DB credentials).
