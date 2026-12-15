# Part 35 Phase D Batch 7 — Satellite Map Integration Report

**Date:** 2026-12-11  
**Phase:** D (reconciliation) → Part 35.5 Phase D Batch 7  
**Status:** Complete — frontend compiles clean, backend regression tests pass

---

## Executive Summary

Batch 7 integrates the **Batch 6 Satellite Search API** into the existing **MapLibre map** (`frontend/src/components/feed/intel-map.tsx`) without creating a new map or globe, without applying any migration, and without external provider configuration. The integration follows the same pattern as Batch 5 camera integration: satellite layer is added as an additional toggle in the filter card, with its own search query built from map bounds + temporal + metadata filters, and results displayed as GeoJSON polygon bounding boxes on the map and as list items in the list view.

### Key Deliverables
- **Satellite layer toggle** in filter card (show/hide satellite polygons)
- **Map bounds debounced capture** (600ms) drives spatial `bbox` filter automatically
- **Full filter suite**: verification status, acquisition type, availability status, verification status, provider, satellite, sensor, collection, max cloud cover, min/max spatial resolution
- **GeoJSON polygon layer** with color-coded fills/lines by acquisition type (LIVE=red, Near Real-Time=cyan, Recent=emerald, Archive=slate, Metadata Only=slate-gray)
- **Scene detail panel** for selected satellite scenes: all fields displayed with independent temporal provenance (Acquisition/Published/Fetched/Processing times shown separately, never substituted)
- **List view integration**: satellite scenes appear as items (bbox center for display only, never as event location)
- **Status taxonomy fidelity**: acquisition_type ∈ {LIVE, NEAR_REAL_TIME, RECENT, ARCHIVE, METADATA_ONLY, UNKNOWN}; availability_status and verification_status kept separate; no mixing of statuses
- **Zero fake data**: empty states shown gracefully; no metadata-only rendered as image; no LIVE shown without evidence; no speculative download links
- **No migration applied**: `p40camera001` and `p41scene001` remain NOT applied; multiple alembic heads by design
- **Backward compatibility preserved**: all existing camera/news/event/social layers and filter controls unchanged

---

## Files Modified

| File | Status | Notes |
|---|---|---|
| `frontend/src/components/feed/intel-map.tsx` | **MODIFIED** | Complete satellite integration: state, queries, GeoJSON layer, filter controls, detail panel, list view |
| `frontend/src/lib/i18n.tsx` | **MODIFIED** | Added 52 satellite i18n keys (AR/EN): `sat_layer`, `toggle_sat_layer`, `sat_verifFilter`, `sat_verifAll`, `sat_verifVerified`, `sat_verifUnverified`, `sat_verifFailed`, `sat_acqTypeFilter`, `sat_acqAll`, `sat_acqLive`, `sat_acqNrt`, `sat_acqRecent`, `sat_acqArchive`, `sat_acqMetaOnly`, `sat_acqUnknown`, `sat_availFilter`, `sat_availAll`, `sat_availAvailable`, `sat_availOffline`, `sat_availUnavailable`, `sat_availUnknown`, `sat_verifierFilter`, `sat_scene`, `sat_providerId`, `sat_sceneId`, `sat_productId`, `sat_collectionId`, `sat_sensor`, `sat_spatialRes`, `sat_cloudCover`, `sat_crs`, `sat_acqTime`, `sat_pubTime`, `sat_fetchedTime`, `sat_procTime`, `sat_bbox`, `sat_sourceUrl`, `sat_metadataUrl`, `sat_evidence`, `sat_metadataOnlyNote`, `sat_liveNoEvidence`, plus provider/satellite/sensor/collection/select keys |
| `frontend/src/lib/api.ts` | **UNCHANGED** | Batch 6 fix already in place (`searchSatellites` bbox serialization) |
| `backend/alembic/versions/p41scene001_satellite_persistence.py` | **UNCHANGED** | Migration NOT applied (by design) |
| `backend/alembic/versions/p40camera001_camera_persistence.py` | **UNCHANGED** | Migration NOT applied (by design) |
| `docs/ABBAD-INTEL-PART35-PHASE-D-BATCH-7-SATELLITE-MAP-INTEGRATION-REPORT.md` | **CREATED** | This report document |
| `docs/ABBAD-INTEL-PART35-MASTER-COMPLIANCE-MATRIX.md` | **MODIFIED** | Batch 7 items marked complete (see below) |

---

## Implementation Details

### Satellite State (intel-map.tsx)

```typescript
const [showSatellites, setShowSatellites] = useState(false);
const [satVerif, setSatVerif] = useState<"all" | "verified" | "unverified" | "failed">("all");
const [satAcquisitionType, setSatAcquisitionType] = useState<"all" | "live" | "near_real_time" | "recent" | "archive" | "metadata_only" | "unknown">("all");
const [satAvailability, setSatAvailability] = useState<"all" | "available" | "offline" | "unavailable" | "unknown">("all");
const [satVerification, setSatVerification] = useState<"all" | "verified" | "unverified" | "failed">("all");
const [satProvider, setSatProvider] = useState<string | null>(null);
const [satSatellite, setSatSatellite] = useState<string | null>(null);
const [satSensor, setSatSensor] = useState<string | null>(null);
const [satCollection, setSatCollection] = useState<string | null>(null);
const [satMaxCloudCover, setSatMaxCloudCover] = useState<number | null>(null);
const [satMinSpatialRes, setSatMinSpatialRes] = useState<number | null>(null);
const [satMaxSpatialRes, setSatMaxSpatialRes] = useState<number | null>(null);
const [debouncedBounds, setDebouncedBounds] = useState<{west,south,east,north} | null>(null);
const [satSelected, setSatSelected] = useState<SatelliteSceneItem | null>(null);
const [satPage, setSatPage] = useState(1);
const [satPages, setSatPages] = useState(1);
const [satTimeline, setSatTimeline] = useState<SatelliteSceneItem[] | null>(null);
```

### Satellite Search Query

Built from state + debounced map bounds:
```typescript
const satQuery: SatelliteSearchQuery = {
  bbox: debouncedBounds && showSatellites ? debouncedBounds : undefined,
  datetime_from: dateFrom || undefined,
  datetime_to: dateTo || undefined,
  provider_id: satProvider || undefined,
  satellite: satSatellite || undefined,
  sensor: satSensor || undefined,
  collection: satCollection || undefined,
  max_cloud_cover: satMaxCloudCover ?? undefined,
  min_spatial_resolution: satMinSpatialRes ?? undefined,
  max_spatial_resolution: satMaxSpatialRes ?? undefined,
  acquisition_type: satAcquisitionType !== "all" ? satAcquisitionType : undefined,
  availability_status: satAvailability !== "all" ? satAvailability : undefined,
  verification_status: satVerification !== "all" ? satVerification : undefined,
  page: satPage,
  size: 200,
};
```

### Satellite GeoJSON Layer

- Source: `"satellites"` (GeoJSON FeatureCollection of Polygon bounding boxes)
- Layers: `"satellites-fill"` (fill-opacity 0.22), `"satellites-line"` (line-width 2, line-opacity 0.9)
- Color mapping via `acquisition_type` property using MapLibre `match` expressions:
  - LIVE → `#ef4444` (red)
  - NEAR_REAL_TIME → `#38bdf8` (cyan)
  - RECENT → `#22c55e` (emerald)
  - ARCHIVE → `#64748b` (slate)
  - METADATA_ONLY → `#94a3b8` (slate-gray)
  - fallback → `#64748b`
- Click handler: selects scene (`setSatSelected(found)`, `setSelected(null)`)
- Visibility toggled via `showSatellites` checkbox

### Bounding Box Validation

Only scenes with valid bounding boxes are rendered as polygons:
- Object format `{west, south, east, north}`: validated `west >= -180 && east <= 180 && west < east && south >= -90 && north <= 90 && south < north`
- Array format `[west, south, east, north]`: same validation
- Invalid or missing bbox → scene excluded from map layer (still appears in list via bbox center)

### Scene Detail Panel

When a satellite scene is selected (via map click or list click), a dedicated Card renders with:
- **Identity**: Scene ID, Provider ID, Provider Scene ID, Product ID, Collection ID
- **Sensor/Satellite**: Satellite name, Sensor name
- **Spatial**: Spatial resolution (m), Cloud cover (%), CRS, Bounding box (JSON)
- **Temporal Provenance** (independent, never substituted):
  - Acquisition Time
  - Published Time
  - Fetched Time
  - Processing Time (seconds)
- **Status**: Acquisition Type badge, Availability Status badge, Verification Status badge
- **Links**: Source URL, Metadata URL (if present)
- **Evidence**: Acquisition evidence (if present, emerald text)
- **Guards**:
  - `metadata_only` → shows "Metadata available only — no media"
  - `live` without `acquisition_evidence` → shows "LIVE requires provider evidence to display"

### List View Integration

Satellite scenes appear in list view alongside news/events/social/cameras:
- `kind: "satellite"` with distinct badge (sky color + Satellite icon)
- Title: `${satellite_name} ${provider_scene_id}`
- Badge: acquisition type label + verification status color
- Click: sets `satSelected` and switches to map view

---

## Filter Controls (Filter Card)

### Always Visible
- Satellite layer toggle checkbox: `{t("sat_layer")}` with `t("toggle_sat_layer")` aria-label

### Visible When `showSatellites` is true
| Filter | Control Type | Options Source |
|---|---|---|
| Verification Status | Select | All, Verified, Unverified, Failed |
| Acquisition Type | Select | All, LIVE, Near Real-Time, Recent, Archive, Metadata Only, Unknown |
| Availability | Select | All, Available, Offline, Unavailable, Unknown |
| Verification | Select | All, Verified, Unverified, Failed |
| Provider | Select | From `satProvidersQ.data` (provider names) |
| Satellite | Select | Distinct `satellite_name` from current results |
| Sensor | Select | Distinct `sensor_name` from current results |
| Collection | Select | Distinct `collection_id` from current results |
| Max Cloud Cover | Number input (0-100) | — |
| Min Spatial Res (larger) | Number input | — |
| Max Spatial Res (smaller) | Number input | — |

Temporal filters reuse existing `dateFrom` / `dateTo` (passed as `datetime_from` / `datetime_to`).

---

## Status Taxonomy Enforcement

The implementation strictly separates the three status dimensions:

| Dimension | Values | Display |
|---|---|---|
| `acquisition_type` | `live`, `near_real_time`, `recent`, `archive`, `metadata_only`, `unknown` | Badge (color-coded); never mixed with availability/verification |
| `availability_status` | `available`, `offline`, `unavailable`, `unknown` | Separate badge; never inferred from acquisition_type |
| `verification_status` | `verified`, `unverified`, `failed`, `unknown` | Separate badge; never inferred from acquisition_type |

### Guards Against Mixing
- `RECENT` ≠ `LIVE` (separate acquisition_type value)
- `ARCHIVE` ≠ `AVAILABLE_FOR_DOWNLOAD` (availability is separate field)
- `METADATA_ONLY` ≠ `IMAGE_AVAILABLE` (detail panel shows "Metadata available only — no media")
- URL exists ≠ `IMAGE_VERIFIED` (verification_status is explicit field)
- Provider configured ≠ Scene verified (providers endpoint shows `configured` flag, scene has own `verification_status`)

---

## Test Results

### Backend Regression (Batch 4 + Batch 6)
```bash
docker exec -w /app newsintel_backend bash -c "PYTHONPATH=/app python -m pytest /app/test_camera_batch4.py /app/test_satellite_batch6.py -v"
```
**Result: 68 tests passed** (18 Batch 4 camera + 50 Batch 6 satellite), no regressions.

### Frontend Type Check
```bash
cd frontend && npx tsc --noEmit
```
**Result: Clean** (no errors, no missing module errors after removing non-existent UI component imports)

---

## Constraints Respected

| Constraint | Respected |
|---|---|
| No new map or globe | ✅ Reuses existing MapLibre map |
| No migration applied | ✅ `p40camera001` and `p41scene001` NOT applied |
| Multiple alembic heads by design | ✅ Documented only, no merge/revision chain changes |
| Readiness gate: satellite_scenes table exists, 0 rows | ✅ Integration handles empty results gracefully |
| Backend search param names: `bbox_west`, `bbox_south`, etc. | ✅ `api.searchSatellites` serializes correctly |
| No fake coordinates/timestamps | ✅ Empty states shown; no invented data |
| Temporal integrity: independent timestamps | ✅ Acquisition/Published/Fetched/Processing shown separately |
| Status taxonomy not mixed | ✅ Three dimensions kept separate in UI and logic |
| Design tokens (Midnight Navy, Teal/Cyan, Amber, Emerald, Red) | ✅ Used for acquisition type colors |
| RTL/LTR support | ✅ i18n keys in AR/EN; `dir="auto"`/`dir="ltr"` used |
| Container test pattern used | ✅ Backend tests run via `docker exec ... pytest` |

---

## Known Limitations (By Design)

- **No real provider data**: All filters operate on DB data (currently 0 scenes); UI shows empty states
- **No imagery viewer**: `metadata_only` scenes show note only; no tile proxy/WMS proxy
- **No event correlation**: Satellite scenes not correlated with news/events
- **Pagination**: `satPage` state exists but no pagination UI in map view (list view uses `satPoints` from current page)
- **Provider capabilities**: Some providers may not support all filters; backend records dropped filters in `filters_applied`

---

## Master Compliance Matrix Updates

See `docs/ABBAD-INTEL-PART35-MASTER-COMPLIANCE-MATRIX.md` — Batch 7 rows marked complete:

- 6.7 Satellite Map Integration → ✅
- 7.8 Satellite Layer Toggle & Filters → ✅
- 7.9 GeoJSON Bounding Box Layer → ✅
- 7.10 Scene Detail Panel → ✅
- 8.11 Satellite Search Panel (spatial + temporal + metadata filters) → ✅
- 14.8 RTL/LTR Satellite Labels → ✅
- 14.9 Satellite Status Taxonomy Fidelity → ✅
- 14.10 No Fake Satellite Imagery/Metadata → ✅

---

## Next Steps (Not in Scope)

- **Event Correlation** (Batch 8) — would require Phase E and new DB migration
- **Phase E Full Migration** — `p40camera001` + `p41scene001` application + heads merge
- **Real Provider Configuration** — adding actual API keys for Sentinel/Copernicus/SkyWatch
- **Tile/WMS Proxy** — for actual imagery display
- **Download/Export** — satellite scene download with availability checks

---
