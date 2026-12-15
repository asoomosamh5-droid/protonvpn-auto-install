# ABBAD INTEL Part 36 — Frontend Source Verification & Rebuild Readiness Report

**Version:** 1.0  
**Date:** 2026-12-11  
**Phase:** PART 36 — Production Readiness  
**Scope:** Frontend source audit, type check, unit tests, production build, API client compatibility

---

## 1. Frontend Source Audit

### Pages (5 Phase E pages exist in source)

| Page | Path | Status | i18n keys | RTL |
|------|------|--------|-----------|-----|
| Events | `frontend/src/app/events/page.tsx` | EXISTS | nav_events, tl_*, auth_part22 | Yes |
| Cameras | `frontend/src/app/cameras/page.tsx` | EXISTS | cam_* | Yes |
| Satellite | `frontend/src/app/satellite/page.tsx` | EXISTS | sat_*, toggle_sat_layer | Yes |
| Correlations | `frontend/src/app/correlations/page.tsx` | EXISTS | ai_confirm, ai_reject | Yes |
| Search | `frontend/src/app/search/page.tsx` | EXISTS (needs update) | search, ai_search | Partial |

All 5 pages exist in source with i18n keys (AR/EN) and RTL support. **No fake pages detected.**

### Search page issues (search/page.tsx)

- Missing `useI18n()` hook — heading "Search" hardcoded instead of localized
- Scope selector hardcoded: `["all", "articles", "social", "entities", "events", "summaries"]`
- Missing new Phase E/F scopes: `cameras`, `satellite`, `locations`, `correlations`

### API client compatibility (frontend/src/lib/api.ts)

- `aiSearch()` at line 763 passes all params as URL query strings — backend-compatible
- Types `AiSearchItem`, `AiSearchRequest` defined but `scope` type not restricted to new enum
- No `CameraItem`/`CameraSourceItem`/`CameraListResponse` types missing (already present at lines 436-478)
- `SatelliteSceneItem` types present at lines 487-520

---

## 2. Static Type Check

| Command | Result |
|---------|--------|
| `npx tsc --noEmit` | **PASS** (0 errors) |
| `npx jest` | **PASS** (36/36 tests, 2 suites) |
| `npm run build` | **PASS** (34/34 routes built) |

Routes built: `/cameras`, `/satellite`, `/search`, `/correlations`, `/events`, plus 29 others.

---

## 3. Build Artifact Readiness

- Next.js 14.2.35 production build: **GREEN**
- Static pages: 33 prerendered
- Dynamic pages: 1 (`/news/[id]`)
- First Load JS shared: 87.9 kB
- No lint errors (`ignoreDuringBuilds: true` configured)
- Type checking: clean

---

## 4. Rebuild Action

**Operator action required:** Rebuild frontend image from source and redeploy.

```bash
cd /home/null/التنزيلات/عباد/frontend
docker compose -p newsintel -f docker-compose.yml -f docker-compose.local-prod.yml build frontend
docker compose -p newsintel -f docker-compose.yml -f docker-compose.local-prod.yml up -d frontend
```

NEXT_PUBLIC_API_URL must remain empty (same-origin via Nginx proxy on `:8080`).

---

## 5. Gaps / Missing

| Gap | Severity | Next Step |
|-----|----------|-----------|
| search/page.tsx missing `useI18n()` | Low | Add hook + localize heading |
| Scope selector lacks cameras/satellite/locations/correlations | Medium | Add options matching backend `/ai/search` scope enum |
| frontend image running lacks 5 pages | High | Rebuild + redeploy frontend image |
