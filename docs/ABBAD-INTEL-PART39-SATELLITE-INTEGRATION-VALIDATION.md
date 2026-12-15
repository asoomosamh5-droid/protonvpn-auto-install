# ABBAD INTEL — PART39: Satellite Integration Validation

## Project: `/home/null/التنزيلات/عباد/`

## Objective
Verify satellite JSON metadata persists correctly through the full pipeline — connector fetch/normalize → `_persist_satellite_item` → `SatelliteScene` table — with unique constraint `(provider_id, provider_scene_id)`, bounding-box/geometry footprints, cloud-cover/acquisition-time fields, and upsert idempotency.

---

## 1. Schema alignment (verified at runtime)

```
satellite_scenes: id, provider_id, provider_scene_id, product_id, collection_id,
                  satellite_name, sensor_name, product_type, source_url, metadata_url,
                  bounding_box (JSONB), geometry (JSONB), coordinate_reference_system,
                  spatial_resolution_meters, acquisition_time, published_time, fetched_at,
                  processing_time, cloud_cover_percentage, band_information (JSONB),
                  processing_level, quality_indicators (JSONB), availability_status,
                  acquisition_type, acquisition_evidence, verification_status,
                  license, usage_constraints, metadata_verified_at, last_checked_at,
                  source_status, extra (JSONB), created_at, updated_at
```

- No `last_seen_at` column (PART39 fix removed it from collector).
- `TimestampMixin` provides `created_at`/`updated_at` NOT NULL.
- Unique: `(provider_id, provider_scene_id)` — 1 row per scene per provider.

---

## 2. Connector normalization (`_normalize_satellite`)

Maps 20+ fields from JSON:
- `provider_id` (fallback `source.name`)
- `provider_scene_id` (required; `$.scene_id`/`$.id`/`$.provider_scene_id`)
- `product_id`, `collection_id`, `satellite_name`, `sensor_name`, `product_type`
- `source_url` (`image_url`/`asset_url`/`url`); `metadata_url` (or endpoint)
- `bounding_box` (JSONB `{west,south,east,north}` or `bbox`); `geometry` (GeoJSON)
- `coordinate_reference_system`, `spatial_resolution_meters`
- `acquisition_time` (`iso8601` transform recommended), `published_time`
- `cloud_cover_percentage` (`float` transform)
- `band_information`, `processing_level`, `quality_indicators`, `availability_status`
- `acquisition_type`, `acquisition_evidence`, `verification_status`
- `extra` JSONB: `{source_name, source_endpoint, fetched_at, original_record_id, raw}`

PART39: field-mapped `provider_scene_id` already recognized (lookup order includes it).

---

## 3. Persistence logic (`_persist_satellite_item`)

### 3.1 Upsert by unique key
```python
exists = await session.execute(select(SatelliteScene).where(
    SatelliteScene.provider_id == provider_id,
    SatelliteScene.provider_scene_id == scene_id))
if exists:
    # Update mutable fields
    now = datetime.now(timezone.utc)
    exists.source_status = satellite_data.get("source_status")
    exists.availability_status = satellite_data.get("availability_status")
    exists.last_checked_at = now
    # last_seen_at REMOVED (no column)
    if satellite_data.get("cloud_cover_percentage"):
        exists.cloud_cover_percentage = satellite_data["cloud_cover_percentage"]
    return False  # skipped (updated)
```

### 3.2 New insert (PART39 fix)
```python
satellite = SatelliteScene(
    provider_id=provider_id,
    provider_scene_id=str(scene_id),
    ...,
    last_checked_at=datetime.now(timezone.utc),
    # last_seen_at removed — model has no such column
    source_status=satellite_data.get("source_status"),
    extra={...}
)
session.add(satellite)
return True
```

---

## 4. Test evidence

| Test | Result | Evidence |
|------|--------|----------|
| `test_satellite_json_e2e_persist` | ✅ PASS | 1 record collected; `kind == "satellite"`; `provider_scene_id`, `satellite_name`, `cloud_cover_percentage` match; routed → `("satellite", True)`; `SatelliteScene` row inserted; `acquisition_time` non-NULL (mapped via `iso8601`). |
| `test_satellite_json_e2e_repeat_upsert` | ✅ PASS | 2× collection + persist; first `True` (inserted), second `False` (updated); row count = 1; `last_checked_at` advances; cloud cover updates. |

---

## 5. Map footprint readiness

- `bounding_box` JSONB stores coverage geometry `{west,south,east,north}` — never promoted to event location.
- `geometry` JSONB available for GeoJSON polygons (footprints).
- `coordinate_reference_system` restricted to WGS84/EPSG:4326 by validator.
- `acquisition_time` distinct from `fetched_at` — both stored, not conflated.

---

## 6. PART39 defect fixed

| Defect | Fix |
|--------|-----|
| `SatelliteScene(last_seen_at=...)` TypeError on insert & update | Removed `last_seen_at` kwarg from constructor and `exists.last_seen_at = ...` assignment. Sensor relies on `last_checked_at` for health tracking. |

---

## 7. Verdict

**Satellite JSON metadata persistence: ✅ IMPLEMENTED_AND_TESTED** — upsert idempotent, footprints preserved, cloud-cover/acquisition-time distinct from fetch time, no column-mismatch crashes.
