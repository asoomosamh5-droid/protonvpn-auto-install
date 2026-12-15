# ABBAD INTEL — PART39: Camera Persistence Validation

## Project: `/home/null/التنزيلات/عباد/`

## Objective
Verify camera JSON metadata persists correctly through the full pipeline — connector fetch/normalize → `_persist_camera_item` → `Camera` + `CameraSource` tables — with FK `Camera.source_id` referencing `CameraSource.id` (NOT `NewsSource.id`), unique constraint `(source_id, provider_camera_id)`, and coordinate/geometry fields intact for map markers.

---

## 1. Schema alignment (verified at runtime)

DB tables (live container, `alembic_version=p27alert001`):

```
camera_sources: id, name, provider, base_url, config, is_enabled, last_sync_at, sync_status,
                error_count, last_error, last_success_at, consecutive_failures, last_checked_at,
                created_at, updated_at
cameras: id, source_id (FK→camera_sources.id), provider_camera_id, name, description, source_url,
         metadata_url, content_type, camera_type, latitude, longitude, location_name, country_code,
         region, status, verification_status, last_checked_at, last_seen_at, is_enabled, metadata,
         created_at, updated_at
```

Note: `p40camera001` migration (head, not applied) lacks `created_at`/`updated_at` on `camera_sources`; DB tables already have them (created via other means or corrected migration). Migration correction requires operator approval.

---

## 2. Connector normalization (`_normalize_camera`)

Maps 12+ fields from JSON to `Camera` columns:
- `provider_camera_id` (required; source path `$.camera_id` → target `provider_camera_id`)
- `name` (required; fallback `$.name`/`$.title`)
- `description` (`$.description`)
- `source_url` (`$.stream_url` / `$.live_url` / `$.url`)
- `metadata_url` (`$.metadata_url` or endpoint)
- `content_type` (default `metadata_only`)
- `camera_type` (default `traffic`)
- `latitude`, `longitude` (floats; fallback `lat/lon/lng`)
- `location_name` (fallback `city`)
- `country_code`, `region` (fallback `state`)
- `status` (default `unverified`)
- `verification_status`
- `last_seen_at` (fallback `last_updated`)
- `cam_metadata` JSONB: `{source_name, source_endpoint, fetched_at, original_record_id, raw}`

**PART39 fix**: `_normalize_camera` now checks `provider_camera_id` FIRST (field-mapped name) before legacy keys (`camera_id`, `id`, `provider_id`). Without this, mapped records lost `cam_id` and returned `None` → zero cameras collected.

---

## 3. Persistence logic (`_persist_camera_item`)

### 3.1 CameraSource linkage (PART38 fix verified)
```python
cam_source = await session.execute(
    select(CameraSource).where(CameraSource.name == source.name))
if cam_source is None:
    cam_source = CameraSource(name=source.name, provider="json",
                              base_url=source.url, config=source.config,
                              is_enabled=True)
    session.add(cam_source); await session.flush()
```
- `CameraSource` get-or-created by `NewsSource.name` (not `NewsSource.id`).
- `Camera.source_id` set to `cam_source.id` (FK → `camera_sources.id`).
- Unique constraint: `(source_id, provider_camera_id)` enforced.

### 3.2 Camera upsert / update
- Existing camera matched on `(source_id, provider_camera_id)`.
- On repeat: `last_seen_at = now`, `status`/`source_url`/`verification_status` updated.
- New camera: full insert with `last_seen_at = now` (if `acquisition_time` in data) else `None`.

---

## 4. Test evidence (13-test suite)

| Test | Result | Evidence |
|------|--------|----------|
| `test_camera_json_e2e_persist_links_camera_source` | ✅ PASS | 1 record collected; `len(records)==1`; `route_record_to_pipeline` → `("camera", True)`; `Camera` row created with `provider_camera_id="cam-p39json-...-1"`; `CameraSource` row exists with `name="cam-src-p39json-...` (same MARK); `Camera.source_id == CameraSource.id` confirmed. |
| `test_camera_json_e2e_repeat_no_duplicate_source_or_camera` | ✅ PASS | 2× collection + persist; `Camera` rows count = 1 (no dup camera); `CameraSource` rows count = 1 (no dup source); `last_seen_at` updated. |

Both tests use `_FakePage` with `camera_id`, `name`, `stream_url`, `latitude`, `longitude`, `country_code`, `status`; field mappings for `provider_camera_id`, `name`, `latitude`, `longitude`.

---

## 5. Map marker readiness

- `latitude` / `longitude` stored as `DOUBLE PRECISION` — ready for `/map` endpoint point markers.
- `cam_metadata` preserves original raw record and provenance for audit.
- `CameraSource` created with `provider="json"` distinguishes JSON-source cameras from RTSP/ONVIF.

---

## 6. Verdict

**Camera JSON metadata persistence: ✅ IMPLEMENTED_AND_TESTED** — FK linkage correct, upsert idempotent, coordinates preserved, ready for map markers.
