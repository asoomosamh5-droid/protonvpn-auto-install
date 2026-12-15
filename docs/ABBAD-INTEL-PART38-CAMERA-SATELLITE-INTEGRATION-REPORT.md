# ABBAD INTEL — PART38: Camera & Satellite Integration Report

## Project: `/home/null/التنزيلات/عباد/`

## Objective
Document the integration of JSON Intelligence Connector feeds with the existing camera and satellite subsystems (Phase D Batch 4 and Phase D Batch 6, from PART34/ PART35).

---

## 1. Camera Metadata Integration

### 1.1 Existing Camera Infrastructure (from models)
| Component | Path |
|-----------|------|
| `CameraSource` model | `backend/app/db/models/__init__.py:764` |
| `Camera` model | `backend/app/db/models/__init__.py:795` |
| Camera domain model | `backend/app/services/cameras/models.py` |
| Camera API router | `backend/app/api/v1/cameras.py` |
| Camera source statuses | `ACTIVE`, `DEGRADED`, `OFFLINE`, `BLOCKED`, `UNVERIFIED`, `NOT_CONFIGURED` |

### 1.2 JSON Field Mapping (camera schema → JSON connector)

| Camera Model Field | Source JSON Keys (checked in order) | Required? |
|-------------------|-------------------------------------|-----------|
| `provider_camera_id` | `camera_id`, `id`, `provider_id` | Yes |
| `name` | `name`, `title` | Yes (falls back to ID) |
| `source_url` | `stream_url`, `live_url`, `url` | No |
| `metadata_url` | `metadata_url`, fallback = endpoint | No |
| `content_type` | `content_type` | No (default: `metadata_only`) |
| `camera_type` | `camera_type` | No (default: `traffic`) |
| `latitude` | `latitude`, `lat` | No |
| `longitude` | `longitude`, `lon`, `lng` | No |
| `location_name` | `location_name`, `city` | No |
| `country_code` | `country_code`, `country` | No |
| `region` | `region`, `state` | No |
| `status` | `status` | No (default: `unverified`) |
| `verification_status` | `verification_status` | No |

### 1.3 Persistence Path

JSON record → `JSONConnector.normalize()` → `_normalize_camera()` → dict with `kind="camera"` → `collect_with_connector()` → `_persist_camera_item(session, camera_data, source)` → `Camera` row inserted with unique constraint on `(source_id, provider_camera_id)`.

### 1.4 Status Classification

JSON camera records inherit:
- `status` → from source (`unverified` default)
- `verification_status` → from source or None
- CameraSource status is derived by `derive_status()` (inherited from NewsSource pattern).

---

## 2. Satellite Metadata Integration

### 2.1 Existing Satellite Infrastructure
| Component | Path |
|-----------|------|
| `SatelliteScene` model | `backend/app/db/models/__init__.py:853` |
| Satellite domain model | `backend/app/services/satellites/models.py` |
| Satellite API router | `backend/app/api/v1/satellites.py` |
| Acquisition types | `LIVE`, `NEAR_REAL_TIME`, `RECENT`, `ARCHIVE`, `METADATA_ONLY`, `UNKNOWN` |
| Availability statuses | `AVAILABLE`, `OFFLINE`, `UNAVAILABLE`, `UNKNOWN` |
| Verification statuses | `UNVERIFIED`, `VERIFIED`, `FAILED`, `UNKNOWN` |

### 2.2 JSON Field Mapping (satellite schema → JSON connector)

| Satellite Model Field | Source JSON Keys (checked in order) |
|-------------------|-------------------------------------|
| `provider_scene_id` | `scene_id`, `id`, `provider_scene_id` |
| `provider_id` | `provider_id` (fallback: source name) |
| `product_id` | `product_id` |
| `collection_id` | `collection_id` |
| `satellite_name` | `satellite_name`, `satellite` |
| `sensor_name` | `sensor_name`, `sensor` |
| `product_type` | `product_type` |
| `source_url` | `image_url`, `asset_url`, `url` |
| `metadata_url` | `metadata_url` (fallback: endpoint) |
| `bounding_box` | `bounding_box`, `bbox` |
| `geometry` | `geometry` |
| `coordinate_reference_system` | `crs`, `crs_code` |
| `spatial_resolution_meters` | `resolution`, `spatial_resolution` |
| `acquisition_time` | `acquisition_time`, `acquired_at` |
| `published_time` | `published_time`, `published_at` |
| `cloud_cover_percentage` | `cloud_cover`, `cloud_cover_percentage` |
| `availability_status` | `availability`, `status` |
| `acquisition_type` | `acquisition_type` |
| `verification_status` | `verification_status` |

### 2.3 Persistence Path

JSON record → `JSONConnector.normalize()` → `_normalize_satellite()` → dict with `kind="satellite"` → `collect_with_connector()` → `_persist_satellite_item(session, satellite_data, source)` → `SatelliteScene` row inserted with unique constraint on `(provider_id, provider_scene_id)`.

---

## 3. Cross-Cutting Rules (Observed in Code)

### 3.1 Coordinates Are Coverage Geometry Only
- Camera lat/long are optional; map rendering only shows verified coordinates.
- Satellite bounding_box/geometry are coverage geometry — never promoted to event locations.

### 3.2 Nothing Is Invented
- `Camera.source_url` stays `None` if no stream_url/live_url/url provided.
- `SatelliteScene` fields stay `None` if source doesn't report them.
- Acquisition time is never replaced by ingestion time.

### 3.3 Metadata Availability ≠ Content Availability
- A camera record does not prove its stream works; verification is separate.
- A satellite scene record does not prove its asset is downloadable; permissions checked separately.

### 3.4 Content Type Separation
- `LIVE_STREAM` ≠ `SNAPSHOT` ≠ `METADATA_ONLY` (never auto-upgraded).
- Satellite `METADATA_ONLY` is not promoted to `LIVE`.

---

## 4. Operational Status Derivation

Camera source status values:
| Value | Meaning |
|-------|---------|
| `ACTIVE` | Source reachable and recently responding |
| `DEGRADED` | Reachable but partially failing |
| `OFFLINE` | Verification failed |
| `BLOCKED` | Access denied |
| `UNVERIFIED` | No verification performed |
| `NOT_CONFIGURED` | Settings/keys not available |

Satellite source status mirrors same semantics for downstream alerting consistency.

---

## 5. Files Implemented

| File | Role |
|------|------|
| `backend/app/services/collector.py` | Extended with `_persist_camera_item` + `_persist_satellite_item` |
| `backend/app/connectors/json.py` | Camera/satellite normalization functions |
| `backend/app/db/models/__init__.py` | `Camera`, `SatelliteScene`, `CameraSource` models (read-only, no changes) |

---

## 6. Status Verification

| Integration Point | Status |
|-------------------|--------|
| Camera metadata mapping | ✅ IMPLEMENTED_NOT_RUNTIME_VERIFIED |
| Satellite metadata mapping | ✅ IMPLEMENTED_NOT_RUNTIME_VERIFIED |
| Camera uniqueness `(source_id, provider_camera_id)` | ✅ Code-level |
| Satellite uniqueness `(provider_id, provider_scene_id)` | ✅ Code-level |
| Camera verification status lifecycle | ✅ Framework ready |
| Satellite acquisition type classification | ✅ Framework ready |

---

*All evidence from PART38 source-code inspection. No production database changes were performed.*