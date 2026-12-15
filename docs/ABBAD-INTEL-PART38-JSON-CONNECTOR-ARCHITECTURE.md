# ABBAD INTEL — PART38: JSON Connector Architecture

## Project: `/home/null/التنزيلات/عباد/`

## Objective
Document the Universal JSON Intelligence Connector architecture implemented for PART38, its integration with existing ingestion pipelines, and its configuration model.

---

## 1. Architecture Overview

### Design Principles
- **Reuse existing pipeline**: All JSON records flow through the established Connector → Normalize → Persist flow used by RSS/NewsAPI/etc.
- **No duplicate databases**: JSON sources are `NewsSource` rows with `type="json"`. Camera/satellite records reuse `cameras`/`satellite_scenes` tables.
- **Config-driven field mapping**: Admins configure JSONPath mappings via the dashboard; no code changes for new sources.
- **SSRF-protected**: All URLs pass through `validate_public_fetch_url` (private IP blocking, localhost rejection, scheme validation).
- **Bounded resources**: Response size caps, nesting depth limits, record count limits, and timeout enforcement prevent resource exhaustion.

### Component Diagram

```
[Admin Dashboard]
    ↓ POST /json-sources (sources:mutate permission)
[NewsSource Table (type="json")]
    ↓
[collector.py: build_connector()]
    ↓
[JSONConnector (connectors/json.py)]
    ├─ JSONSourceConfig (endpoint, method, headers, auth, mappings)
    ├─ JSONSchemaValidator → extract_records()
    ├─ JSONFieldMapper → normalized fields
    └─ normalize() → category routing
        ├─ NEWS/EVENTS → normalize_article() → _persist_article()
        ├─ CAMERAS → _normalize_camera() → _persist_camera_item()
        ├─ SATELLITES → _normalize_satellite() → _persist_satellite_item()
        └─ GEOLOCATION → _normalize_geolocation()
```

---

## 2. Core Components

### 2.1 JSONSourceConfig (`backend/app/connectors/json.py`)

| Field | Type | Purpose |
|-------|------|---------|
| `endpoint` | `str` | HTTPS URL of JSON API (validated by SSRF guard) |
| `method` | `str` | `GET` (default) or `POST` (requires `allow_post=true`) |
| `headers` | `dict[str, str]` | Custom request headers |
| `category` | `JSONSourceCategory` | `NEWS`, `EVENTS`, `SOCIAL`, `GEOLOCATION`, `CAMERAS`, `SATELLITES`, `MARITIME`, `AVIATION`, `DISASTERS`, `WEATHER`, `ENVIRONMENT`, `OTHER` |
| `auth_type` | `str | None` | `bearer` (Bearer token), `basic` (username/password), `api_key` (custom header) |
| `auth_config` | `dict` | Auth parameters: `token`, `username`, `password`, `header`, `value` |
| `record_path` | `str` | JSONPath-like path to array (e.g. `$.features[*]`, `$.results`) |
| `field_mappings` | `list[JSONFieldMapping]` | Source→platform field translations |
| `pagination` | `dict | None` | Page/cursor/link-header strategy |
| `max_records_per_fetch` | `int` | Hard cap (default 1000) |
| `max_nesting_depth` | `int` | JSON depth limit (default 10) |
| `max_response_bytes` | `int` | Response size cap (default 5 MB) |

### 2.2 JSONFieldMapping

Maps a source JSON field to a normalized platform field.

| Field | Description |
|-------|-------------|
| `source_path` | Dot-notation path: `$.properties.mag`, `properties.title`, `$.coord.lat` |
| `target_field` | Normalized name: `title`, `latitude`, `published_at`, `content_type` |
| `required` | If true, collection fails if field is missing for any record |
| `transform` | Optional: `iso8601` (parse to datetime), `float`, `int`, `strip` |

### 2.3 JSONFieldMapper

1. Walks `record` via `_walk_segments()` using dot-notation + bracket-index support.
2. Applies transform if specified.
3. Stores result as `normalized[target_field] = value`.
4. Enforces `required` constraint by raising `JSONValidationError` if missing.

### 2.4 JSONSchemaValidator

1. Calls `extract_records(data, record_path)` to locate the array.
2. Validates it's a list.
3. Checks nesting depth ≤ `max_depth`.
4. Returns list of records.

### 2.5 JSONField Mapping Examples

| Source Structure | Mapping Source | Target Field |
|------------------|---------------|--------------|
| `title` | `$.title` | `title` |
| `headline` (alternative) | `$.headline` | `title` |
| `latitude` | `$.latitude` | `latitude` (float) |
| `lat` (alternative) | `$.lat` | `latitude` |
| `lon` / `lng` | `$.lon` | `longitude` |
| Nested coords | `$.coord.lat` | `latitude` |
| GeoJSON features | `$.features[*]` | (record_path) |
| Magnitude (earthquake) | `$.properties.mag` | `magnitude` |

---

## 3. Category Routing

### 3.1 NEWS / EVENTS / SOCIAL

Uses existing `normalize_article()` to produce standard article dict. Provenance attached:

```json
{
  "title": "...",
  "url": "...",
  "kind": "article",
  "_json_provenance": {
    "source_name": "My API",
    "source_endpoint": "https://api.example.com/feed",
    "fetched_at": "2026-12-11T22:00:00Z",
    "original_record_id": "12345",
    "raw": { /* original record */ }
  }
}
```

### 3.2 CAMERAS

Normalized to `Camera` model fields:

| Platform Field | Source Keys Checked |
|----------------|---------------------|
| `provider_camera_id` | `camera_id`, `id`, `provider_id` |
| `name` | `name`, `title`, fallback to ID |
| `source_url` | `stream_url`, `live_url`, `url` |
| `metadata_url` | `metadata_url`, fallback to endpoint |
| `content_type` | `content_type` or `"metadata_only"` |
| `camera_type` | `camera_type` or `"traffic"` |
| `latitude` | `latitude`, `lat` |
| `longitude` | `longitude`, `lon`, `lng` |
| `country_code` | `country_code`, `country` |
| `status` | `status` or `"unverified"` |

### 3.3 SATELLITES

Normalized to `SatelliteScene` fields:

| Platform Field | Source Keys Checked |
|----------------|---------------------|
| `provider_scene_id` | `scene_id`, `id`, `provider_scene_id` |
| `provider_id` | `provider_id` or source name |
| `satellite_name` | `satellite_name`, `satellite` |
| `sensor_name` | `sensor_name`, `sensor` |
| `source_url` | `image_url`, `asset_url`, `url` |
| `bounding_box` | `bounding_box`, `bbox` |
| `geometry` | `geometry` |
| `cloud_cover_percentage` | `cloud_cover`, `cloud_cover_percentage` |
| `availability_status` | `availability`, `status` |

### 3.4 GEOLOCATION

Generic event/location records with latitude/longitude/coordinatetext.

---

## 4. Pagination Support

| Type | Config | Behavior |
|------|--------|----------|
| Page | `{"type": "page", "page_param": "page", "size_param": "size", "max_pages": 10}` | Increments page param until empty |
| Cursor | `{"type": "cursor", "cursor_param": "cursor"}` | Uses `next_cursor` from response or header |
| Link Header | `{"type": "link_header", "next_link_header": "Link"}` | Parses RFC 5988 `Link: <url>; rel="next"` |

---

## 5. Deduplication

- **Articles**: By canonical URL → check existing `NewsArticle.url`; by content fingerprint → thread.
- **Cameras**: By `(source_id, provider_camera_id)` unique constraint.
- **Satellites**: By `(provider_id, provider_scene_id)` unique constraint.
- **In-flight deduplication** in `deduplicate_json_records()` tracks seen keys during batch.

---

## 6. Security (Phase 3)

### SSRF Protection
- `validate_public_fetch_url()` — rejects private IPs, localhost, metadata endpoints (169.254.x.x), DNS rebinding via resolved-IP validation.
- `fetch_bytes_safely()` — per-hop redirect validation (max 5), size cap.

### Request Safety
| Control | Setting | Location |
|---------|---------|----------|
| Connect timeout | `timeout` (default 30s) | `ConnectorConfig.timeout` |
| Total timeout | Same | httpx `timeout` |
| Response size cap | `max_response_bytes` (5 MB) | Enforced in `_fetch_page` |
| Max records | `max_records_per_fetch` (1000) | Enforced in `fetch()` |
| Nesting depth | `max_nesting_depth` (10) | `JSONSchemaValidator` |
| Array/object size | Indirect via response bytes | — |
| Rate limiting | `ConnectorConfig.rate_limit` | Base connector framework |
| Retry | Exponential backoff (shared) | `BaseConnector.collect()` |

### Authentication Secrets
- Auth configs stored in `NewsSource.config` (JSONB) — NOT returned to frontend via `JSONSourceRead.auth_config` redaction.
- Headers with `Authorization` / `X-Api-Key` are never logged or returned in error messages.
- `test_json_endpoint()` returns `connected` + `sample_records` only; no headers echoed.

### Untrusted Content
- Imported JSON is parsed as data only; never executed.
- Field values are text-cast for articles; URLs validated via `canonical_url()`.
- No HTML injection: `normalize_article()` strips tags via `clean_text()`.

---

## 7. Integration with Existing Pipelines

| JSON Category | Persistence Function | Table | Unique Key |
|---------------|---------------------|-------|------------|
| NEWS | `_persist_article()` | `news_articles` | `url`, `dedup_fingerprint` |
| EVENTS | `_persist_article()` (generic) | `news_articles` | same |
| SOCIAL | `_persist_social()` | `social_posts` | `url` |
| CAMERAS | `_persist_camera_item()` | `cameras` | `(source_id, provider_camera_id)` |
| SATELLITES | `_persist_satellite_item()` | `satellite_scenes` | `(provider_id, provider_scene_id)` |
| GEOLOCATION | Generic (future) | — | — |
| OTHER | `_persist_article()` | `news_articles` | `url` |

---

## 8. Provenance & Timestamps

All records preserve:
- `source_name` / `source_endpoint` (identity)
- `fetched_at` (when connector ran)
- `original_record_id` (provider's ID)
- `raw` (unmodified source record)

Timestamps are never conflated:
- `published_at` / `acquisition_time` — source-reported time
- `fetched_at` — ingestion time
- `first_seen_at` — when platform first saw the record

---

## 9. Admin API Endpoints

| Method | Path | Permission | Description |
|--------|------|-----------|-------------|
| GET | `/json-sources` | auth | List all JSON sources |
| GET | `/json-sources/{id}` | auth | Get single source |
| POST | `/json-sources` | `json-sources:mutate` | Create source (SSRF-validated) |
| PATCH | `/json-sources/{id}` | `json-sources:mutate` | Update source |
| DELETE | `/json-sources/{id}` | `json-sources:mutate` | Soft-delete (deactivate) |
| POST | `/json-sources/{id}/test` | `json-sources:test` | Test connectivity |
| POST | `/json-sources/{id}/preview` | `json-sources:preview` | Preview parsed records |

---

## 10. Files Implemented

| File | Lines | Role |
|------|-------|------|
| `backend/app/connectors/json.py` | ~620 | Connector, config, validator, mapper |
| `backend/app/services/json_ingest.py` | ~220 | Test endpoint, dedup, routing, status derivation |
| `backend/app/api/v1/json_sources.py` | ~330 | Admin API endpoints |
| `backend/app/services/collector.py` | +80 | Camera/satellite persistence functions |

---

*All evidence derived from PART38 source-code inspection and runtime import checks.*