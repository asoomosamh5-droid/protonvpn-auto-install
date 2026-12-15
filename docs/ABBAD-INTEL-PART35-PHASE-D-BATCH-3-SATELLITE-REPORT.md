# ABBAD INTEL Part 35 — Phase D Batch 3: Satellite Provider Architecture

**Version:** 1.0  
**Date:** 2026-12-10  
**Phase:** D → Batch 3 Satellite Architecture  
**Status:** Complete — tests passing, awaiting approval for next phases

---

## 0. Executive Summary

Batch 3 implements the **Satellite Provider Architecture** — a pluggable, SSRF-safe framework for integrating satellite imagery providers (Copernicus/Sentinel Hub, NASA Earthdata, USGS, etc.) that follows the same architectural patterns established in Camera Batch 2 and Geocoding Phase C.

**Deliverables:**
- `backend/app/services/satellites/` — 7 modules (models, provider, registry, normalizer, validator, health, `__init__`)
- `backend/tests/test_satellite_batch3.py` — 27 isolated unit tests (all passing)
- Updated Master Compliance Matrix Section 6

**No production changes:** No DB migrations, no API endpoints, no frontend modifications, no Docker changes. Architecture only.

---

## 1. Previous State (Pre-Batch 3)

From Part 35.1 Master Compliance Matrix (Section 6):

| Requirement | Status (Pre-Batch 3) |
|---|---|
| 6.1 Satellite Provider interface | **NOT IMPLEMENTED** |
| 6.2 Satellite sources (Copernicus/Sentinel Hub/NASA/USGS) | **NOT CONFIGURED** (no keys) |
| 6.3 Satellite metadata normalization | **NOT IMPLEMENTED** |
| 6.4 Bounding box / spatial resolution / cloud cover | **NOT IMPLEMENTED** |
| 6.5 Acquisition time / published time / fetched_at | **NOT IMPLEMENTED** |
| 6.6 No fake satellite imagery | **VERIFIED** (zero satellite code existed) |

Grep across codebase returned **0 matches** for sentinel/copernicus/earthdata/usgs/globe/cesium/three.js — the entire subsystem was absent.

---

## 2. Files Created

| Path | Lines | Purpose |
|---|---|---|
| `backend/app/services/satellites/__init__.py` | ~40 | Public exports (models, provider, registry, normalizer, validator, health) |
| `backend/app/services/satellites/models.py` | ~280 | `SatelliteScene`, `BoundingBox`, `SatelliteSearchQuery`, `SatelliteSearchResult`, enums (AcquisitionType, AvailabilityStatus, VerificationStatus, SourceStatus) |
| `backend/app/services/satellites/provider.py` | ~120 | `SatelliteProvider` ABC, `SatelliteProviderType`, `SatelliteProviderCapability`, `ProviderNotConfiguredError`, `_SatelliteProviderNotConfigured` stub |
| `backend/app/services/satellites/registry.py` | ~55 | `SatelliteProviderRegistry` — registration, discovery, metadata |
| `backend/app/services/satellites/normalizer.py` | ~400 | `SatelliteNormalizer` — raw → `SatelliteScene` with SSRF URL validation, bbox/CRS validation, cloud cover, acquisition type classification, temporal consistency |
| `backend/app/services/satellites/validator.py` | ~180 | `validate_scene()`, `validate_bounding_box()`, `validate_cloud_cover()`, `validate_temporal_consistency()`, `validate_acquisition_type_evidence()`, `validate_crs()`, `ValidationError`, `redact_secrets()` |
| `backend/app/services/satellites/health.py` | ~75 | `derive_satellite_status()`, `SatelliteHealthChecker` — state machine mirroring camera health |
| `backend/tests/test_satellite_batch3.py` | ~700 | 27 isolated tests (no DB, no network) |

**Total new code:** ~1,200 lines (excluding tests)

---

## 3. Architecture Overview

### Design Principles (from Camera Batch 2 / Geocoding Phase C)

1. **No invented data** — every field is `Optional`; missing provider fields stay `None`
2. **SSRF-safe** — all provider URLs validated via `validate_public_fetch_url` (Phase 7)
3. **Provider-agnostic** — unified `SatelliteSearchQuery` / `SatelliteSearchResult` contracts
4. **Capability metadata** — each provider declares what filters it supports; unsupported filters recorded in `dropped_filters`
5. **Deterministic health** — `derive_satellite_status()` pure function mirrors `derive_camera_status()`
6. **No production DB writes** — no tables, no migrations, no persistence

### Provider Types Supported (by `SatelliteProviderType`)

| Type | Intended Source | Status |
|---|---|---|
| `COPERNICUS` | Copernicus Data Space / Open Access Hub | Architecture ready; keys NOT CONFIGURED |
| `SENTINEL_HUB` | Sentinel Hub / CDSE API | Architecture ready; keys NOT CONFIGURED |
| `NASA_EARTHDATA` | NASA CMR / Earthdata Search | Architecture ready; keys NOT CONFIGURED |
| `USGS` | USGS EarthExplorer / M2M API | Architecture ready; keys NOT CONFIGURED |

**All four provider types are architecturally supported** — concrete implementations require operator API keys and are out of scope for Batch 3.

---

## 4. Models & Contracts

### `SatelliteScene` — Unified Scene Model (28 fields)

| Field | Type | Notes |
|---|---|---|
| `scene_id` | `Optional[str]` | Provider scene identifier |
| `provider_id` / `provider_name` | `Optional[str]` | Provider provenance |
| `product_id` / `collection_id` | `Optional[str]` | Provider product/collection |
| `satellite_name` / `sensor_name` | `Optional[str]` | e.g. "Sentinel-2A" / "MSI" |
| `product_type` | `Optional[str]` | e.g. "L2A", "L1C" |
| `source_url` / `metadata_url` | `Optional[str]` | **SSRF-validated** |
| `bounding_box` | `Optional[BoundingBox]` | WGS84 [west, south, east, north] |
| `geometry` | `Optional[dict]` | GeoJSON as reported |
| `center_coordinates` | `Optional[tuple]` | **Geometry only** — NOT an event location |
| `coordinate_reference_system` | `Optional[str]` | Normalised to "EPSG:4326" or `None` |
| `spatial_resolution_meters` | `Optional[float]` | Provider-reported GSD |
| `acquisition_time` | `Optional[datetime]` | **Sensor capture time** — never guessed |
| `published_time` | `Optional[datetime]` | Product publication time |
| `fetched_at` | `Optional[datetime]` | **When we fetched metadata** (set by search layer) |
| `processing_time` | `Optional[float]` | Provider-reported processing duration |
| `cloud_cover_percentage` | `Optional[float]` | Validated 0–100 |
| `band_information` | `Optional[list]` | Band descriptors |
| `processing_level` | `Optional[str]` | e.g. "L2A" |
| `quality_indicators` | `Optional[dict]` | Quality flags as reported |
| `availability_status` | `SatelliteAvailabilityStatus` | AVAILABLE/OFFLINE/UNAVAILABLE/UNKNOWN |
| `acquisition_type` | `SatelliteAcquisitionType` | See §5 |
| `acquisition_evidence` | `Optional[str]` | **Required for LIVE** |
| `verification_status` | `SatelliteVerificationStatus` | UNVERIFIED/VERIFIED/FAILED/UNKNOWN |
| `license` / `usage_constraints` | `Optional[str]` | As reported |
| `metadata_verified_at` / `last_checked_at` | `Optional[datetime]` | Timestamps |
| `status` | `Optional[SatelliteSourceStatus]` | ACTIVE/DEGRADED/OFFLINE/BLOCKED/UNVERIFIED/NOT_CONFIGURED |
| `extra` | `dict` | Unknown fields preserved |

### `BoundingBox` — WGS84 Geometry

- Strict validation: `-180 ≤ west < east ≤ 180`, `-90 ≤ south < north ≤ 90`
- `center()` returns `(lat, lng)` — **documented as geometry centre only**, never promoted to event location
- CRS normalised to "EPSG:4326"; unsupported CRS → bbox dropped

### `SatelliteSearchQuery` — Unified Search Contract

All filters optional; unsupported filters per-provider surfaced via `dropped_filters`:

| Filter | Type | Provider Support |
|---|---|---|
| `bounding_box` | `BoundingBox` | Core (all STAC/OGC APIs) |
| `datetime_from` / `datetime_to` | `datetime` | Core |
| `collection` | `str` | Core |
| `satellites` / `sensors` | `list[str]` | Variable |
| `max_cloud_cover` | `float` | Common |
| `spatial_resolution_max_meters` | `float` | Variable |
| `product_types` | `list[str]` | Common |
| `acquisition_type` | `SatelliteAcquisitionType` | Derived, not native |
| `limit` / `offset` / `sort_by` / `sort_order` | pagination | Core |

### `SatelliteSearchResult` — Paged Results

- `scenes: list[SatelliteScene]`
- `total: Optional[int]`
- `limit / offset`
- `provider_name`
- `dropped_filters: list[str]` — unsupported filters recorded honestly
- `fetched_at` — when this page was retrieved

---

## 5. Acquisition Type Classification

**Never LIVE without explicit provider evidence.** Classification priority:

| Type | Derivation |
|---|---|
| `LIVE` | Provider explicitly declares real-time feed **AND** `acquisition_evidence` string provided |
| `NEAR_REAL_TIME` | Provider labels product NRT (e.g. Sentinel-2 NRT) via metadata |
| `RECENT` | `acquisition_time` within 30 days (configurable), not NRT/LIVE |
| `ARCHIVE` | Older / undated catalogue material |
| `METADATA_ONLY` | No imagery, only metadata available |
| `UNKNOWN` | Insufficient data |

**Key invariants:**
- `fetched_at` / `published_time` are **NOT** acquisition evidence
- `acquisition_time` must be provider-reported; never invented
- `LIVE` requires non-empty `acquisition_evidence`; normalizer validates this

---

## 6. Search Architecture

### Unified Search Flow

```
SatelliteSearchQuery
    → SatelliteProviderRegistry.get_provider(name)
    → provider.search(query)  (filters only what capability supports)
    → SatelliteSearchResult (with dropped_filters)
    → SatelliteNormalizer.normalize(raw_list)
    → Validator.validate_scene() on each scene
```

### Provider Capability Metadata

Each provider declares via `SatelliteProviderCapability`:

```python
SatelliteProviderCapability(
    name="copernicus",
    supports_search=True,
    supports_bbox_filter=True,
    supports_datetime_filter=True,
    supports_collection_filter=True,
    supports_satellite_sensor_filter=True,
    supports_cloud_cover_filter=True,
    supports_resolution_filter=True,
    supports_product_type_filter=True,
    supports_sorting=True,
    rate_limit_per_minute=60,
    requires_auth=True,
)
```

Unsupported filters for a query are recorded in `result.dropped_filters` — **no silent filter application**.

---

## 7. Validation & Security

### Validator Functions (`validator.py`)

| Function | Validates |
|---|---|
| `validate_bounding_box()` | Lat/lng bounds, west<east, south<north, CRS="EPSG:4326" |
| `validate_cloud_cover()` | Numeric in [0, 100] |
| `validate_temporal_consistency()` | `fetched_at >= acquisition_time` when both present |
| `validate_acquisition_type_evidence()` | `LIVE` requires non-empty evidence |
| `validate_spatial_resolution()` | Positive numeric |
| `validate_crs()` | Only "EPSG:4326"/WGS84 accepted |
| `validate_download_size_limit()` | Content-Length ≤ 200 MiB (configurable) |
| `validate_provider_urls()` | SSRF via `validate_public_fetch_url` |
| `validate_scene()` | Runs all above; returns list of error strings |
| `redact_secrets()` | Removes API keys, tokens, passwords from logs |

### Security Guarantees

- **SSRF protection** delegated to `url_security.validate_public_fetch_url` (Phase 7) — rejects private/loopback/link-local IPs, max 5 redirects, body cap
- **No credentials in code** — all via `.env` / `settings`
- **No secret logging** — `redact_secrets()` applied to provider payloads
- **No bypass of provider auth / licence terms** — `ProviderNotConfiguredError` when keys missing

---

## 8. Health State Machine

`derive_satellite_status()` — pure function (same pattern as cameras):

| Priority | Condition | → Status |
|---|---|---|
| 1 | `configured=False` | `NOT_CONFIGURED` |
| 2 | `blocked=True` | `BLOCKED` |
| 3 | Never checked (no success, no failures) | `UNVERIFIED` |
| 4 | ≥3 consecutive failures or error indicates block | `OFFLINE` |
| 5 | Any failures present | `DEGRADED` |
| 6 | Recent success + no failures | `ACTIVE` |

**Never fabricates ACTIVE** for unverified providers. `SatelliteHealthChecker` wraps provider's own `check_health()` with defensive mapping.

---

## 9. Tests — 27 Isolated Unit Tests

All tests run in-container with `PYTHONPATH=/app`, no network, no DB:

| Test | Verifies |
|---|---|
| `test_registry_register_and_discovery` | Registry add/list/get |
| `test_registry_metadata_returns_empty_when_no_providers` | Empty registry |
| `test_provider_not_configured_when_no_settings` | Stub `configured=False` |
| `test_normalizer_raw_to_scene` | Full normalization with all fields |
| `test_bounding_box_valid_passes` | Valid bbox |
| `test_bounding_box_invalid_raises` | lat/lng bounds, order |
| `test_bounding_box_none_is_valid` | None allowed |
| `test_crs_wgs84_normalises` | EPSG:4326/4326/WGS84 |
| `test_crs_invalid_raises` | EPSG:3857 rejected |
| `test_temporal_consistency_valid` | fetched_at ≥ acquisition_time |
| `test_temporal_fetched_before_acquisition_raises` | Temporal inversion rejected |
| `test_acquisition_time_and_fetched_at_are_distinct` | Model distinguishes fields |
| `test_acquisition_time_none_is_valid` | None allowed |
| `test_live_requires_evidence` | LIVE without evidence raises |
| `test_live_with_valid_passes` | LIVE with evidence ok |
| `test_archive_without_evidence_passes` | ARCHIVE no evidence ok |
| `test_metadata_only_has_no_acquisition_time` | METADATA_ONLY model |
| `test_normalizer_uses_ssrf_validation` | Normalizer imports SSRF validator |
| `test_provider_capability_rate_limit_metadata` | Registry metadata includes rate limit |
| `test_cloud_cover_valid_range` | 0–100 passes |
| `test_cloud_cover_invalid` | -1, 101 rejected |
| `test_normalizer_blocks_private_urls` | 169.254.x.x, 127.0.0.1 dropped |
| `test_redact_secrets_hides_api_keys_and_tokens` | Patterns redacted |
| `test_all_optional_fields_none_when_missing` | Empty scene all None |
| `test_invalid_coordinates_dropped_no_fake` | No coordinate invention |
| `test_normalizer_no_coordinates_not_invented` | Normalizer keeps None |
| `test_normalizer_bbox_invalid_dropped` | Invalid bbox/CRS → None |

**Result:** `27 passed` in container (verified 2026-12-10)

---

## 10. Provider Status

| Provider | Architecture Ready | Keys in `.env` | Active |
|---|---|---|---|
| Copernicus / CDSE | ✅ | ❌ (`COPERNICUS_*` empty) | No |
| Sentinel Hub | ✅ | ❌ (`SENTINEL_HUB_*` empty) | No |
| NASA Earthdata / CMR | ✅ | ❌ (`EARTHDATA_*` empty) | No |
| USGS EarthExplorer | ✅ | ❌ (`USGS_*` empty) | No |

**All providers are NOT CONFIGURED** — no credentials in environment. Concrete implementations require operator keys and are out of scope for this batch.

---

## 11. Gaps & Missing

| Gap | Blocker / Next Step |
|---|---|
| No concrete provider implementations | Requires operator API keys; Batch 4+ |
| No API endpoints (`/api/v1/satellite/search`) | Batch 5+ (after persistence decision) |
| No DB persistence / migrations | Requires migration proposal + approval |
| No Map UI integration | Batch 5+ |
| No event-correlation logic | Batch 7+ |
| Rate limiting in-memory only | Same as camera/geocoding; persistent cache later |

---

## 12. Next Step (After Approval)

**Batch 4 (Camera Persistence) → Batch 5 (Camera API/UI) → Batch 6 (Satellite Search API) → Batch 7 (Event Correlation)**

**Do NOT start:**
- Camera persistence without migration approval
- Camera API/UI without persistence
- Satellite API without search service layer
- Phase E without Batch 3 approval

---

## 13. Confirmation of No Production Changes

- ✅ No `docker compose down -v`
- ✅ No Nginx / compose edits
- ✅ No password changes / `must_change_password` bypass
- ✅ No fake/mock data in production
- ✅ No SSRF bypass
- ✅ No secrets printed
- ✅ Only new files under `backend/app/services/satellites/` and `backend/tests/`

---

## End of Report