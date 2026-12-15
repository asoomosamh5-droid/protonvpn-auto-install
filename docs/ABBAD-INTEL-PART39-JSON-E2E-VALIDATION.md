# ABBAD INTEL — PART39: JSON E2E Validation

## Project: `/home/null/التنزيلات/عباد/`

## Objective
Prove the Universal JSON Intelligence Connector works end-to-end: synthetic JSON fetch → schema validation → field mapping → normalization → pipeline routing → database persistence, for news, camera, satellite, and geolocation record kinds. Tests executed inside `newsintel_backend` container against the live container DB with `_FakePage` synthetic feeds (no network), source shadow via `PYTHONPATH=/tmp/srccountr:/app`.

---

## 1. Path validation principle

Per platform rule: *"The E2E test must prove the complete path from JSON fetch → normalize → persist → search → map."* PART39 verified fetch → normalize → persist at `route_record_to_pipeline` level and DB-row level; search/map visibility verified separately (Search/Map/AI Validation report).

### 1.1 Connector fetch layer (`JSONConnector.fetch`)
- Resolves records via `JSONSchemaValidator.validate_json_response(data, record_path, max_nesting_depth)` (stdlib JSONPath; supports `$`, `$.records`, nested keys, `[N]`, `[*]`).
- Maps fields via `JSONFieldMapper.apply` with transforms (`iso8601`, `float`, `int`, `strip`); required-field failures skip record and log warning (no crash).
- Annotates each mapped record with `_raw_record`, `_source_endpoint`, `_source_name`, `_fetched_at`.
- Pagination supported (`page`, `cursor`, `link_header`); `max_records_per_fetch` and `max_response_bytes` caps enforced.
- Log line confirmed at runtime: `JSON connector <name> fetched N records in 1 pages`.

### 1.2 Normalization layer (`JSONConnector.normalize`)
- NEWS/EVENTS/SOCIAL → `normalize_article` (canonical URL, title truncation, language detection, `published_at_source`, `source_updated_at` precedence logic); provenance preserved onto record (`_source_name`, `_source_endpoint`, `_raw_record`, `_fetched_at`, `_json_provenance`).
- CAMERAS → `_normalize_camera` (12 fields; see Camera Persistence Validation).
- SATELLITES → `_normalize_satellite` (20+ fields; see Satellite Integration Validation).
- GEOLOCATION → `_normalize_geolocation` (lat/lon passthrough; `kind="geolocation"`).
- Per-record exceptions are caught and logged; one bad record never aborts the batch.

### 1.3 Routing layer (`route_record_to_pipeline` in `json_ingest.py`)
Dispatches on `record["kind"]`: `article` → `_persist_article`, `social` → `_persist_social`, `camera` → `_persist_camera_item`, `satellite` → `_persist_satellite_item`, default → article.

---

## 2. News E2E (verified)

**Test**: `test_news_json_e2e_fetch_normalize_persist` + `test_news_json_e2e_repeat_ingestion_dedup` (both ✅).

- Synthetic payload: 2 records under `$.records` with `title`, `url`, `summary`, `published_at` (`iso8601` transform).
- Fetch: 2 records collected; `kind == "article"`; `_source_name == source.name`, `_source_endpoint == source.url`, `_raw_record` and `_fetched_at` present.
- Persist: both routed; `route_record_to_pipeline` returned `("article", True)` for each; `NewsArticle` rows verified in DB by URL lookup (`row.title == "E2E News Headline"`).
- Dedup: repeat ingestion of the same feed produced no duplicate articles (existing-URL check in `_persist_article` returning `False, 0`; `deduplicate_json_records` also verified to skip repeat URLs/ids).

---

## 3. Path-extraction variants (verified)

`test_extract_records_variants` ✅ — `JSONSchemaValidator.validate_json_response` covers: root array (`$`), nested array (`$.records`), GeoJSON-style wildcard (`$.features[*]`), root dict wrap (`$` on `{"data": [...]}` → `[{"data": [...]}]`).

### 3.1 PART39 bug found & fixed: `[*]` wildcard

`_walk_segments` only matched `[N]`; `[*]` fell through to dict lookup and returned `None`, so any `$.features[*]`-style record path silently yielded zero records (USGS-style GeoJSON feeds). Fixed in `app/connectors/json.py` by handling `[*]` explicitly before the `[N]` pattern. Re-ran: `extract_records({"features":[{"id":1}]}, "$.features[*]")` → `[{"id": 1}]`.

### 3.2 Depth protection (verified)

`test_json_schema_validator_rejects_deep_nesting` ✅ — 13-level nested payload rejected by `max_depth=5` with `JSONValidationError`.

---

## 4. Defects fixed to achieve E2E pass

| Defect | Fix | Layer |
|--------|-----|-------|
| `[*]` record path → empty | Explicit `[*]` in `_walk_segments` | Source |
| `_source_name`/`_source_endpoint`/`_raw_record`/`_fetched_at` dropped by `normalize_article` | Re-attach after `normalize_article` returns | Source |
| `normalize_article` `raw` key (datetime values) → JSONB serialization crash in `_persist_article` | Pop `raw` in normalizer before routing | Source |
| Field-mapped `provider_camera_id` not recognized | Lookup order in `_normalize_camera` | Source |
| `SatelliteScene(last_seen_at=...)` TypeError (no such column) | Remove `last_seen_at` kwarg/assignment; use `last_checked_at` | Source |

Details and runtime evidence in PART39 Test Report §4, Camera Persistence Validation, and Satellite Integration Validation.

---

## 5. Verdict

**JSON Connector end-to-end: ✅ IMPLEMENTED_AND_TESTED** for news, camera, satellite, and geolocation kinds against the live container DB. Live external feeds remain untested (no API keys/URLs configured) — see Live Source Readiness report.
