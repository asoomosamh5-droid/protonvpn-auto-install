# ABBAD-INTEL PART61 — Maps, Satellite, and Camera Audit

## 1. Executive Summary

Read-only audit of geographic intelligence and mapping integrations (P1). Findings:

- Built-in Gazetteer: ✅ OPERATIONAL (local, deterministic)
- Nominatim (OpenStreetMap): ❌ NOT CONFIGURED (opt-in via `ENABLE_NOMINATIM`)
- Satellites (Copernicus/Sentinel, NASA Earthdata): ❌ NOT CONFIGURED (architectural interface only)
- Cameras (traffic/city infrastructure): ❌ NOT CONFIGURED (architectural interface only)

## 2. Category C: Geographic intelligence and mapping (P0)

### 2.1 Gazetteer Provider — ✅ OPERATIONAL
- **Implementation:** `backend/app/services/geocoding/providers.py` (`GazetteerProvider`)
- **Data source:** Built-in reference data (`app/services/geo_seed.py`: `CITY_GAZETTEER`, `COUNTRY_CENTROIDS`)
- **Behavior:** `configured` → always `True`; matches city/country names; never invents coordinates; country centroid fallback is flagged `LOW` confidence
- **Capabilities:** `supports_search=True`, `supports_reverse=False`, `rate_limit_per_minute=0` (unlimited), `requires_auth=False`
- **Status:** ✅ VERIFIED WORKING (always available)

### 2.2 Nominatim (OpenStreetMap) Provider — ❌ NOT CONFIGURED
- **Implementation:** `backend/app/services/geocoding/providers.py` (`NominatimProvider`)
- **Behavior:** `configured` → `bool(getattr(settings, "enable_nominatim", False))`; NOT configured unless `ENABLE_NOMINATIM=true`
- **URL:** `https://nominatim.openstreetmap.org` (search + reverse)
- **Rate limit policy:** ~1 request/second (documented; internal RateLimiter allows 30/min but policy compliance requires 1 req/s)
- **Credentials:** None (policy-based, requires valid User-Agent)
- **Supports:** search + reverse geocode; graceful fallback to gazetteer on failure/429
- **Status:** ❌ NOT CONFIGURED (by design, explicit opt-in only)

### 2.3 Map tiles
- **Finding:** No map tile provider integration found in backend source code. The frontend `intel-map.tsx` component renders map points; no tile API usage was identified in the codebase. Tile service usage is **UNKNOWN** from repository evidence.

### 2.4 Administrative boundaries
- **Finding:** Gazetteer contains country centroids and city matches; no administrative boundary dataset integration found.
- **Nominatim reverse** can resolve boundaries (class=boundary) if enabled.

## 3. Category D: Satellite and Earth observation (P1)

### 3.1 SatelliteProvider Architecture — ❌ NOT CONFIGURED
- **Implementation:** `backend/app/services/satellites/provider.py` (`SatelliteProvider` ABC, `_env_config()`, `search()`, `check_health()`)
- **Provider types (enum):** `COPERNICUS`, `SENTINEL_HUB`, `NASA_EARTHDATA`, `USGS`, `NOMINATIM` (geocoding reuse, not imagery)
- **Capabilities:** query, bbox, datetime, collection, sensor, cloud cover, resolution filters (opt-in per provider capability metadata)
- **Findings:** Only architectural interface exists; no concrete provider implementations; `check_health()` returns `NOT_CONFIGURED` for the not-configured stub
- **DB:** `satellite_scenes` has 0 rows; no `SatelliteSource` records

### 3.2 Actual provider availability (documentation-based, NOT TESTED)
- **Copernicus (Sentinel Hub):** Free, public, OAuth2-free; official services: Copernicus Data Space Ecosystem
- **NASA Earthdata:** Free, OAuth2 login required; provides MODIS, VIIRS, Landsat imagery and STAC metadata
- **USGS:** EarthExplorer has API for some datasets; machine-accessible services vary
- **Commercial:** Maxar, Planet, etc. (paid, restricted)

## 4. Category E: Cameras and video intelligence (P1)

### 4.1 CameraProvider Architecture — ❌ NOT CONFIGURED
- **Implementation:** `backend/app/services/cameras/provider.py` (`CameraProvider` ABC, `get_cameras()`, `check_health()`, `supports_content_type()`)
- **Camera provider types (enum):** `TRAFFIC`, `CITY_INFRASTRUCTURE`, `WEATHER`, `ENVIRONMENTAL`, `PUBLIC_TRANSPORT`
- **Features:** fetch, stream, snapshot, metadata, coordinates
- **DB:** `cameras` has 1 row; no `CameraSource` records from real providers
- **ONVIF:** No ONVIF client implementation found in backend source (no python-onvif dependency)
- **Status:** ❌ NOT CONFIGURED; only architecture exists

## 5. Classification

| Component | Classification | Root cause | Required action |
|-----------|----------------|------------|----------------|
| Gazetteer | ✅ VERIFIED WORKING | None | None |
| Nominatim | ❌ NOT CONFIGURED | Explicit opt-in (`ENABLE_NOMINATIM=false`) | Configure |
| Satellite provider | ❌ NOT CONFIGURED | Architectural interface only, no concrete provider | Implement |
| Camera provider | ❌ NOT CONFIGURED | Architectural interface only, no concrete provider | Implement |
| Map tiles | UNKNOWN | No evidence of tile provider integration | Audit later |

## 6. Conclusion

Geographic infrastructure is partially available: Gazetteer is built-in and working; Nominatim is opt-in and off; no satellite or camera provider integration exists beyond architecture. All P1 geographic integrations require implementation or configuration.
