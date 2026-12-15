# Part 35 Phase D Batch 5 — Camera Map Integration Report

**Date:** 2026-12-10  
**Phase:** D (reconciliation) → Part 35.3 Phase D Batch 5  
**Status:** Complete — frontend integration verified via `tsc --noEmit` and `next build`

---

## Executive Summary

Batch 5 delivers the **Camera Map Integration** as specified in Part 35 Phase D. It builds upon Batch 4 (Camera Persistence & Backend API) and provides a fully integrated camera layer within the existing MapLibre intelligence map (`/map` route).

Key deliverables:
1. **Frontend API client** — typed camera schemas and client methods in `frontend/src/lib/api.ts`
2. **MapLibre Camera Layer** — independent camera layer with show/hide, verification filter, content-type filter, markers restricted to documented coordinates
3. **Camera Detail Panel** — rich detail card with live stream/snapshot/metadata handling and strict live player controls
4. **Design Token Compliance** — Teal/Cyan primary, Emerald verified, Amber unverified, Red critical, Graphite neutral; color+icon not color alone

---

## Files Created / Modified

| File | Status | Notes |
|---|---|---|
| `frontend/src/lib/api.ts` | **MODIFIED** | Added `CameraItem`, `CameraSourceItem`, `CameraListResponse`, `CameraQuery` interfaces; `api.getCameraSources`, `api.getCameras`, `api.getCameraDetail` |
| `frontend/src/lib/i18n.tsx` | **MODIFIED** | Added 22 camera-specific i18n keys for AR/EN |
| `frontend/src/components/feed/intel-map.tsx` | **MODIFIED** | Camera layer state, queries, filters, MapLibre layers, detail panel, list view, live player |
| `docs/ABBAD-INTEL-PART35-MASTER-COMPLIANCE-MATRIX.md` | **MODIFIED** | Section 5 row 5.12 updated to **IMPLEMENTED** |

---

## API Integration

### Backend Endpoints Used (Batch 4)
| Endpoint | Method | Auth | Purpose |
|---|---|---|---|
| `/api/v1/cameras/sources` | GET | `cameras:read` | List camera sources for detail panel |
| `/api/v1/cameras` | GET | `cameras:read` | List cameras with pagination, filtering |
| `/api/v1/cameras/{id}` | GET | `cameras:read` | Camera detail |

### Frontend Client Methods (`api.ts`)
```typescript
getCameraSources(query: { active_only?: boolean }) => CameraSourceItem[]
getCameras(query: CameraQuery) => CameraListResponse
getCameraDetail(id: number) => CameraItem
```

`CameraQuery` supports: `page`, `size`, `source_id`, `status`, `content_type`, `camera_type`, `enabled_only`, `country_code`, `region`, `verification_status`.

---

## MapLibre Camera Layer Implementation

### State & Filters (in `intel-map.tsx`)
```typescript
const [showCameras, setShowCameras] = useState(true);
const [camVerif, setCamVerif] = useState<"all" | "verified" | "unverified">("all");
const [camContentType, setCamContentType] = useState<"all" | "LIVE_STREAM" | "SNAPSHOT" | "METADATA_ONLY">("all");
```

### Filter Controls (in Filter Card)
- **Checkbox** — Show/hide camera layer (`showCameras`)
- **Select** — Verification status: All / Verified / Unverified
- **Select** — Content type: All / Live Stream / Snapshot / Metadata Only

### Coordinate Validity (`camValid` function)
Only cameras with **documented coordinates** are plotted:
- `latitude` and `longitude` must be non-null, finite numbers
- Latitude in [-90, 90], Longitude in [-180, 180]
- Non-zero coordinates (0,0 filtered out)

### MapLibre Layers
- **Source** — Added to existing `points` GeoJSON source (shared with news/events/social)
- **Layer `points-camera`** — Circle layer filtered by `kind == "camera"`
- **Color Expression** — `verification_status === "verified"` → Emerald (`#10b981`); otherwise Amber (`#f59e0b`)
- **Stroke** — Dark navy (`#0b1220`), width 1.2
- **Click Handler** — Included in `["points-news", "points-event", "points-social", "points-camera"]`

### Color + Icon Not Color Alone
| Camera State | Circle Color | Detail Panel Icon | Badge Text |
|---|---|---|---|
| Verified | Emerald (`#10b981`) | ✓ Check | `Verified` (Emerald) |
| Unverified | Amber (`#f59e0b`) | ! Alert | `Unverified` (Amber) |
| LIVE_STREAM | — | ▶ Video | `Live Stream` (Cyan) |
| SNAPSHOT | — | 🖼 Image | `Snapshot` (Emerald) |
| METADATA_ONLY | — | ℹ Info | `Metadata Only` (Amber) |

All semantic information is conveyed via **both color and icon/text**, satisfying accessibility requirements.

---

## Camera Detail Panel

When a camera point is clicked (map or list), the right-side detail card renders:

### Camera-Specific Fields
- **Name / Title** — from `camera.name`
- **Camera Type** — `camera.camera_type`
- **Provider Camera ID** — `camera.provider_camera_id`
- **Content Type** — badge with icon (Video/Image/Info)
- **Verification Status** — Verified (Emerald) / Unverified (Amber) badge
- **Status** — `camera.status` (e.g., "unverified", "active")
- **Provenance** — `camera.coordinate_source` ("camera-provider")
- **Precision** — "site" if `location_name` present, else "provider"
- **Location** — `camera.location_name` / `place_name`
- **Last Seen** — `camera.last_seen_at` formatted

### Live Player Strict Controls
| Content Type | Behavior |
|---|---|
| `LIVE_STREAM` | "Open live stream" button → `window.open(source_url, "_blank")` with `rel="noopener noreferrer"`. No iframe, no autoplay, no embedding. Stream opens in new tab. Note: "Stream from the original source only — media is not re-hosted." |
| `SNAPSHOT` | "View snapshot" button → opens `source_url` / `metadata_url` in new tab. Label: "This is a still snapshot, not a live stream." |
| `METADATA_ONLY` | Informational note only: "Metadata available only — no media." |

### Source Attribution
- **Source Name** — resolved via `cameraSources` lookup (`source_id` → provider name)
- **Stream URL** — displayed as external link

---

## Design Token Compliance

| Token | HSL Value | Usage |
|---|---|---|
| Primary (Teal/Cyan) | `187 86% 43%` | Primary actions, links |
| Emerald (Success/Verified) | `160 62% 44%` | Verified camera markers, verified badges |
| Amber (Warning/Unverified) | `38 95% 55%` | Unverified camera markers, unverified badges, snapshot/metadata type |
| Red (Critical) | `0 78% 55%` | Reserved for critical/blocked states (not used for cameras currently) |
| Graphite (Neutral) | `217 32% 12%` | Backgrounds, muted text |

All camera UI elements use these tokens exclusively via Tailwind class names (e.g., `bg-emerald-500/20 text-emerald-300 border-emerald-500/40`).

---

## i18n Keys Added (22 per locale)

### Arabic
- `cam_cameras`, `cam_layer`, `cam_verifFilter`, `cam_verifAll`, `cam_verifVerified`, `cam_verifUnverified`
- `cam_typeFilter`, `cam_typeAll`, `cam_liveStream`, `cam_snapshot`, `cam_metadataOnly`
- `cam_verified`, `cam_unverified`, `cam_cameraType`, `cam_providerId`, `cam_status`
- `cam_openLive`, `cam_liveNote`, `cam_noLiveUrl`, `cam_viewSnapshot`, `cam_snapshotNote`, `cam_noSnapshotUrl`, `cam_metadataOnlyNote`

### English
Corresponding translations.

---

## Verification Steps

```bash
# TypeScript type-check
cd frontend && npx tsc --noEmit
# → exit 0

# Next.js production build
cd frontend && npx next build
# → 29 routes compiled, First Load JS 87.9 kB shared
```

### Manual QA Checklist (Post-Deployment)
- [ ] Camera layer toggles on/off via checkbox
- [ ] Verification filter shows Verified / Unverified / All
- [ ] Content type filter shows Live / Snapshot / Metadata / All
- [ ] Only cameras with valid coordinates appear on map
- [ ] Verified cameras = Emerald markers; Unverified = Amber markers
- [ ] Clicking camera opens detail panel with source/stream info
- [ ] Live stream button opens external URL in new tab (no iframe)
- [ ] Snapshot button opens image URL in new tab
- [ ] Arabic/English UI labels render correctly (RTL/LTR)

---

## Next Steps (Awaiting Approval)

1. **Batch 6** — Satellite Search API (persist SatelliteScene, search by bbox/time)
2. **Batch 7** — Camera-Source → Event Correlation
3. **Phase E** — Production hardening (metrics, observability, backup/restore)

---

## Appendix: Key Design Decisions

| Decision | Rationale |
|---|---|
| Share `points` GeoJSON source | Reuses existing clustering, avoids duplicate source management |
| Client-side filtering (`camValid`) | Backend filters by `enabled_only`; client adds verification/content-type for immediate UI response |
| External link for live streams | Strict controls: no mixed-content iframe risk, no autoplay, respects provider terms |
| `color + icon not color alone` | Every camera state has both color (circle) and icon/text (Video/Image/Info, badges) |
| `url: c.source_url ?? c.metadata_url` | Snapshots may only have `metadata_url`; fallback ensures link works |
| `verification_status` for marker color | Aligns with news map "verified only" paradigm; camera has its own verification field |
| No camera clustering layer | Cameras participate in existing cluster system; dedicated camera clustering added if density requires |
| i18n keys grouped under `cam_*` prefix | Consistent with existing `nav_*`, `map_*`, `src_*` prefixes |

---