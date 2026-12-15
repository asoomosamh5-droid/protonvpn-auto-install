# ABBAD INTEL — PART41: JSON API Contract

## Project: `/home/null/التنزيلات/عباد/`

## Objective
PART41 Phase 2: Audit the actual JSON Backend API implementation (models, schemas, endpoints, repository/service layer, normalization, collector/scheduler integration, authentication, RBAC, error handling, health/status). Discover endpoints from code — do not assume paths.

---

## 1. File Discovery

Implemented files:

| Layer | File |
|-------|------|
| Router | `backend/app/api/v1/json_sources.py` (363 lines) |
| Connector | `backend/app/connectors/json.py` (628 lines) |
| Ingest service | `backend/app/services/json_ingest.py` (8,100 bytes) |
| Collector integration | `backend/app/services/collector.py` (558 lines) |
| Scheduler | `backend/app/services/scheduler.py` |
| Normalize (shared) | `backend/app/services/normalize.py` |
| Auth deps | `backend/app/api/deps.py` |
| URL security | `backend/app/core/url_security.py` |

No repository layer exists for JSON sources; the router uses `AsyncSessionLocal` directly. No separate Pydantic schemas module exists for JSON sources — schemas are inline in `json_sources.py` (`JSONSourceCreate`, `JSONSourceUpdate`, `JSONSourceRead`).

---

## 2. Router Registration

Router prefix: `APIRouter(prefix="/json-sources", tags=["json-sources"])` (line 33).

In `main.py` the router must be mounted under `/api/v1`. (Full path: `/api/v1/json-sources`.)

---

## 3. Endpoint Inventory

| # | Operation | Method | Path | Handler | Auth Requirement | Permission | Verified by |
|---|-----------|--------|------|---------|------------------|------------|-------------|
| 1 | List sources | GET | `/json-sources/` | `list_json_sources` | None (no auth dep) | — | Code inspection |
| 2 | List connector configs | GET | `/json-sources/connectors` | `list_json_connector_configs` | None | — | Code inspection |
| 3 | Create source | POST | `/json-sources/` | `create_json_source` | JWT | `json-sources:mutate` | Code inspection |
| 4 | Read source | GET | `/json-sources/{id}` | `get_json_source` | None | — | Code inspection |
| 5 | Update source | PATCH | `/json-sources/{id}` | `update_json_source` | JWT | `json-sources:mutate` | Code inspection |
| 6 | Delete (soft-disable) | DELETE | `/json-sources/{id}` | `delete_json_source` | JWT | `json-sources:mutate` | Code inspection |
| 7 | Test connection | POST | `/json-sources/{id}/test` | `test_json_source` | JWT | `json-sources:test` | Code inspection |
| 8 | Preview records | POST | `/json-sources/{id}/preview` | `preview_json_source` | JWT | `json-sources:preview` | Code inspection |

### 3.1 Observation on Permissions (CRITICAL FINDING)

**Role permissions defined in `backend/app/api/deps.py:80-96` do NOT include `json-sources:mutate`, `json-sources:test`, or `json-sources:preview` for ANY role** (ADMIN, EDITOR, ANALYST, VIEWER).

Defined permissions:
- ADMIN: `users:manage`, `audit:read`, `settings:manage`, `sources:mutate`, `collect:trigger`, `events:review`, `ai:use`, `media:create`, `cameras:mutate`, `cameras:read`, `satellites:mutate`, `satellites:read`
- EDITOR: `sources:mutate`, `events:review`, `ai:use`, `media:create`, `collect:trigger`, `cameras:read`, `satellites:read`
- ANALYST: `events:review`, `ai:use`, `collect:trigger`
- VIEWER: (empty)

**Consequence (PART41 RBAC finding #1)**: The `json-sources:*` permission-namespace is enforced on the mutation endpoints (create/update/delete/test/preview) but is **not granted to any role**. As written, even superuser ADMIN-equivalent users will receive **403** on JSON-source mutations unless the operator seeds additional role→permission mappings in the DB (see `ROLE_PERMISSIONS` note: "DB role rows decide which roles a user actually has; enforcement never relies on the frontend hiding UI" — but `require_permission` checks the **code-defined** `ROLE_PERMISSIONS` map, so a DB `role_permissions` row alone would not grant access unless enforcement also consulted it; the code only consults `ROLE_PERMISSIONS`).

This is a **gap that must be surfaced to the operator**, not fixed unilaterally in PART41 (fixing requires permission-definition change in Backend — see §12).

**UI consequence**: The UI must handle 403 correctly ("لا تملك صلاحية — insufficient permissions") rather than assuming mutations will succeed. The UI will NOT implement fake success paths.

### 3.2 List/Get Auth Posture

`list_json_sources` and `get_json_source` have **no authentication dependency** — they are publicly callable in the source. They return endpoint URLs, `auth_config` (see §7 below), field mappings, health fields, and `last_error`. This is a **security finding (RBAC finding #2)**: read endpoints should require an authenticated user with a read permission. The PART41 UI will call them and respect current behavior, but this posture is documented here and in the Security/RBAC report. No Backend change is performed in PART41 without operator approval.

---

## 4. Data Model (Storage)

JSON sources are **not a separate table**. They are stored as `NewsSource` rows with `type="json"`. The endpoint's canonical configuration lives in `NewsSource.config` (JSONB):

```json
{
  "endpoint": "...",
  "method": "GET",
  "headers": {"...": "..."},
  "auth_type": "bearer|basic|api_key|null",
  "auth_config": {"token": "...", "username": "...", "password": "...", "header": "...", "value": "..."},
  "record_path": "$.features[*]",
  "field_mappings": [
    {"source_path": "$.properties.mag", "target_field": "magnitude",
     "required": false, "transform": "float"}
  ],
  "pagination": null,
  "refresh_interval_seconds": 3600,
  "max_records_per_fetch": 1000,
  "max_nesting_depth": 10,
  "max_response_bytes": 5000000,
  "enabled": true,
  "category": "news"
}
```

Plus `NewsSource` columns: `name`, `type="json"`, `url` (mirrors `endpoint`), `is_active` (mirrors `enabled`), `config`, `last_sync_at`, `sync_status`, `error_count`, `last_error`, `last_success_at`, `consecutive_failures`, `last_checked_at`, `collect_interval_seconds`.

`JSONSourceRead._from_source()` is the response transformer (PART38 fix: `pagination` dict stored directly; `_source_name`/`_raw_record` preservation handled in connector `normalize`).

---

## 5. Schemas

### 5.1 `JSONSourceCreate` (lines 38-53)
| Field | Type | Required | Constraints |
|-------|------|----------|-------------|
| `name` | `str` | yes | `min_length=1`, `max_length=255` |
| `category` | `JSONSourceCategory` | yes | enum: `news|events|social|geolocation|cameras|satellites|maritime|aviation|disasters|weather|environment|other` |
| `endpoint` | `str` | yes | `max_length=2000`, validator: scheme must be `http`/`https` |
| `method` | `str` | `GET` default | `GET` or `POST` (validated in connector `_validate_config`; `POST` requires `allow_post=true` config flag where `allow_post` is read from `config.config`) |
| `headers` | `dict[str, str]` | `{}` | — |
| `auth_type` | `str \| None` | `None` | `bearer\|basic\|api_key` |
| `auth_config` | `dict[str, str]` | `{}` | bearer → `token`; basic → `username`/`password`; api_key → `header`/`value` |
| `record_path` | `str` | `"$"` | `$` or dot-path or `$.features[*]` |
| `field_mappings` | `List[JSONFieldMapping]` | `[]` | dataclass → Pydantic coercion |
| `pagination` | `dict \| None` | `None` | keys: `type` (page|cursor|link_header), `params`, `page_param`, `size_param`, `max_pages`, `cursor_param`, `next_link_header` |
| `refresh_interval_seconds` | `int` | `3600` | `ge=60`, `le=86400` |
| `max_records_per_fetch` | `int` | `1000` | `ge=1`, `le=10000` |
| `max_nesting_depth` | `int` | `10` | `ge=1`, `le=20` |
| `max_response_bytes` | `int` | `5_000_000` | `ge=1_000`, `le=50_000_000` |
| `enabled` | `bool` | `True` | — |

### 5.2 `JSONSourceUpdate` (lines 63-78)
All fields optional; same bounds. `exclude_unset=True` honored.

### 5.3 `JSONSourceRead` (lines 81-130)
Response fields: `id`, `name`, `category`, `endpoint`, `method`, `auth_type`, `auth_config`, `record_path`, `field_mappings`, `refresh_interval_seconds`, `max_records_per_fetch`, `max_nesting_depth`, `max_response_bytes`, `enabled`, `last_sync_at`, `sync_status`, `error_count`, `last_error`, `last_checked_at`, `collect_interval_seconds`.

**Note**: `auth_config` is returned in reads (line 90, 116). This is a security finding (RBAC #3): bearer tokens / basic passwords are returned to any caller of the unauthenticated GET endpoints. The PART41 UI must **not display** `auth_config` values as if they were safe to show (see UI implementation: mask/omit). Fixing the Backend return value requires operator approval (§12).

### 5.4 `JSONFieldMapping` (connector dataclass, lines 54-59)
| Field | Type | Required |
|-------|------|----------|
| `source_path` | `str` | yes |
| `target_field` | `str` | yes |
| `required` | `bool` | default `False` |
| `transform` | `str \| None` | `None` | values: `iso8601 \| float \| int \| strip` |

---

## 6. JSONPath / Path Syntax (§ Mapping)

The connector implements its own dot-path walker (`_strip_dollar_prefix`, `_split_path`, `_walk_segments`), supporting:

- `$` or empty (root)
- `$.key.subkey`
- `$.features[*]` — wildcard returns the whole list (used for GeoJSON `FeatureCollection`)
- `[*]` or `*` at any segment
- `[0]`, `[1]` numeric indices

Transforms: `iso8601`, `float`, `int`, `strip`.

Field mapping target fields by category (from `_normalize_*` functions in `json.py`):

| Category | Accepted target fields (after mapping) | Falls back to |
|----------|----------------------------------------|---------------|
| news/events/social | `title`, `headline`, `url`, `link`, `summary`, `description`, `content`, `body`, `author`, `published_at`, `date`, `publishedAt`, `language`, `country`, `country_code` | — |
| cameras | `provider_camera_id`, `camera_id`, `id`, `provider_id`, `name`, `title`, `description`, `stream_url`, `live_url`, `url`, `metadata_url`, `content_type`, `camera_type`, `latitude`, `lat`, `longitude`, `lon`, `lng`, `location_name`, `city`, `country_code`, `country`, `region`, `state`, `status`, `verification_status`, `last_seen_at`, `last_updated` | — |
| satellites | `scene_id`, `id`, `provider_scene_id`, `provider_id`, `product_id`, `collection_id`, `satellite_name`, `satellite`, `sensor_name`, `sensor`, `product_type`, `image_url`, `asset_url`, `url`, `metadata_url`, `bounding_box`, `bbox`, `geometry`, `crs`, `crs_code`, `resolution`, `spatial_resolution`, `acquisition_time`, `acquired_at`, `published_time`, `published_at`, `cloud_cover`, `cloud_cover_percentage`, `availability`, `status`, `acquisition_type`, `evidence`, `verification_status` | — |
| geolocation | `latitude`, `lat`, `longitude`, `lon`, `lng`, `title`, `name`, `description`, `location_name`, `place`, `city`, `country_code`, `country`, `event_time`, `time`, `published_at`, `url` | — |
| other | (generic article fallback) | `title`/`name`/`id`, `url`, `description`/`summary` |

---

## 7. Error Handling

| Situation | Status / Behavior |
|-----------|-------------------|
| No auth token (mutation endpoints) | 401 from `get_current_user` (OAuth2PasswordBearer) |
| Authenticated but insufficient permission | 403 + `auth.permission_denied` audit log |
| Account not active | 403 with lifecycle detail |
| Duplicate name | 409 |
| Not found | 404 |
| SSRF validation fails (create/update) | 422 with generic message |
| URL scheme invalid (validator) | 422 |
| Endpoint fetch failures (test/preview) | 200 with `{connected:false, error:"..."}` — errors are surfaced, not raised |

SSRF: `validate_public_fetch_url` (scheme http/https, no userinfo, length ≤2000, DNS resolution with non-global IP rejection) + `fetch_bytes_safely` (per-hop revalidation, redirect cap 5, size cap). `settings.allow_private_feed_urls` can bypass when configured (deployment setting — not changed in PART41).

---

## 8. Collector & Scheduler Integration

- `ConnectorRegistry.register("json", JSONConnector)` (line 618).
- `build_connector()` instantiates `JSONConnector` from `NewsSource(config)` → `_parse_json_config()`.
- `collect_with_connector()` routes by `kind`: `article` → `_persist_article`, `camera` → `_persist_camera_item` (PART38 fix: CameraSource FK via get-or-create by name), `satellite` → `_persist_satellite_item` (PART39 fix: no `last_seen_at` kwarg), else `_persist_social`.
- `collect_all_active()`: `select(...is_active=True)` then per-source `collect_interval_seconds` gating (`collector.py:541-558`). JSON sources are collected on the same schedule; no separate cadence.
- Source health update: on success resets `error_count`, `consecutive_failures`, sets `last_success_at`, `last_sync_at`, `sync_status="ok"`; on failure increments counters and sets `last_error` (collector.py:446-507).

---

## 9. Connector Registry & Categories

`GET /json-sources/connectors` returns: `available_connectors` (from registry), `supported_categories` (12 values), `default_config`, `security` block.

**Path conflict note**: `GET /json-sources/connectors` is registered BEFORE `GET /json-sources/{source_id}` in the file, so it correctly shadows the parameterized route. The parameterized route's `{source_id}` is an `int`, which further prevents collision.

---

## 10. Operations Matrix

| Operation (UI) | Endpoint | Method | Permission | HTTP I/O | Verified / Blocked |
|---|---|---|---|---|---|
| List JSON sources | `/api/v1/json-sources/` | GET | — (currently none; SHOULD be read) | `?[active_only=true]` → `JSONSourceRead[]` | Verified in source |
| Connector metadata | `/api/v1/json-sources/connectors` | GET | — (currently none) | `{available_connectors, supported_categories, default_config, security}` | Verified in source (live call NOT executed in PART41) |
| Create JSON source | `/api/v1/json-sources/` | POST | `json-sources:mutate` | `JSONSourceCreate` → 201 `JSONSourceRead` | Verified in source; **runtime blocked by missing permission grant (§3.1)** |
| Read single source | `/api/v1/json-sources/{id}` | GET | — (currently none) | `JSONSourceRead` | Verified in source |
| Update source | `/api/v1/json-sources/{id}` | PATCH | `json-sources:mutate` | `JSONSourceUpdate` → `JSONSourceRead` | Verified in source; runtime blocked by permission grant |
| Enable/Disable | `/api/v1/json-sources/{id}` | PATCH `{enabled}` | `json-sources:mutate` | → `JSONSourceRead` | Verified in source; runtime blocked by permission grant |
| Delete (soft) | `/api/v1/json-sources/{id}` | DELETE | `json-sources:mutate` | → `{id, is_active:false, detail}` | Verified in source; runtime blocked by permission grant |
| Test connection | `/api/v1/json-sources/{id}/test` | POST | `json-sources:test` | → `{connected, endpoint, status_code, content_type, total_records_found, sample_records, ...}` or `{connected:false, error}` | Verified in source; runtime blocked by permission grant |
| Preview records | `/api/v1/json-sources/{id}/preview?limit=10` | POST | `json-sources:preview` | Same envelope as test | Verified in source; runtime blocked by permission grant |
| Run collection | (No dedicated endpoint in json_sources router) | — | — | General `/sources/{id}/collect` exists for NewsSource; JSON sources are NewsSources with `type=json`, so `collectSource` path from the generic sources API applies | Verified in source via collector integration |
| Collection history | (No dedicated endpoint in json_sources router) | — | — | `CollectionJob` rows exist for the source (general API); source-level history not exposed by this router | Not implemented in this router |

---

## 11. Critical Findings

### Finding #1 — `json-sources:*` permissions not granted to any role (BLOCKING for runtime mutation)
`require_permission("json-sources:mutate"|"test"|"preview")` is enforced on create/update/delete/test/preview, but `ROLE_PERMISSIONS` in `deps.py` does not define these permissions for ADMIN/EDITOR/ANALYST/VIEWER. Even a superuser (effective role ADMIN) receives 403. **PART41 does not change Backend permissions.** UI correctly surfaces 403. Operator decision required (§12).

### Finding #2 — Read endpoints are unauthenticated
`list_json_sources` and `get_json_source` have no auth dependency. They expose `auth_config` (Finding #3). UI calls them as-is; this posture is documented and a fix is proposed for operator approval (§12). PART41 does not add Backend auth (per instructions: "ممنوع تجاوز Authentication أو RBAC" — but also "لا تضف Backend endpoints جديدة إلا… وقدّم اقتراحاً قبل أي تعديل Backend مؤثر"; adding auth to existing endpoints is an affecting change → proposal only).

### Finding #3 — `auth_config` returned in reads
`JSONSourceRead.auth_config` returns stored bearer tokens / basic passwords. The PART41 UI **masks** these (never displays values; shows "configured — value hidden" only), never stores them in web storage, and never logs them.

### Finding #4 — No JSON-source-specific frontend API methods exist yet
`frontend/src/lib/api.ts` has `getSources/createSource/updateSource/deleteSource/collectSource` for the generic `/sources` API only. PART41 adds typed `json-sources` methods (frontend-only change).

### Finding #5 — No Backend `Run Collection` button in json_sources; generic collect exists
The generic `POST /sources/{id}/collect` (via `api.collectSource`) covers `type=json` sources because JSON sources are `NewsSource` rows. The UI wires "Run Collection" to that existing endpoint (it is a real backend operation, not a fake button). Authorization for collect uses `collect:trigger` (ADMIN/EDITOR/ANALYST) at the generic sources router — distinct from `json-sources:mutate`.

---

## 12. Proposed Backend Changes (Require Operator Approval — NOT Executed in PART41)

| # | Proposal | Files Affected | Risk if Done Without Approval | Proposed Approval Text |
|---|----------|---------------|-------------------------------|------------------------|
| P-1 | Grant `json-sources:mutate`, `json-sources:test`, `json-sources:preview` to ADMIN (and optionally EDITOR) in `ROLE_PERMISSIONS` | `backend/app/api/deps.py` | Permission boundary change (intended) | Approve granting ADMIN `json-sources:*`; decide EDITOR inclusion |
| P-2 | Require authentication + read permission on GET endpoints | `backend/app/api/v1/json_sources.py` | Breaks any anonymous consumers (none known) | Approve adding `require_permission("json-sources:read")` (define the permission simultaneously) |
| P-3 | Stop returning `auth_config` values in `JSONSourceRead` (return masked/omitted) | `json_sources.py` + `JSONSourceRead._from_source` | UI cannot display stored secret (by design) | Approve redaction; UI already masks |
| P-4 | Add `GET /json-sources/{id}/history` (collection jobs) | `json_sources.py` + service | Read-only addition | Approve or defer; UI does not depend on it in PART41 |

No Backend file was modified in PART41. All four proposals are documented here and repeated in the Operator Approval Register.

---

## 13. Contract Summary (for UI Implementation)

The PART41 UI implements exactly these verified operations:
- List sources (GET) — search/filter/sort/paginate client-side over the returned array (Backend returns the full list; no server pagination params except `active_only`)
- Connector metadata (GET /connectors) — for category list and defaults
- Create source (POST) — full form incl. mapping editor
- Edit source (PATCH) — same form, partial
- Enable/Disable (PATCH `{enabled}`) — no separate endpoint
- Soft-delete (DELETE) — with explicit confirmation dialog
- Test connection (POST /{id}/test) — shows connectivity + sample
- Preview records (POST /{id}/preview?limit=N) — shows samples
- Run collection (POST /sources/{id}/collect on generic API) — only for `type=json` rows; result summary shown
- Details (GET /{id} + list data) — config, mapping, health, stats

UI-only capabilities (no Backend call): local JSON sample preview in the Mapping Editor (clearly labeled test data, never saved).
