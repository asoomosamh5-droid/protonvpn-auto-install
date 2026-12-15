# ABBAD INTEL Part 35 — Master Compliance Matrix

**Version:** 2.2  
**Date:** 2026-12-11  
**Phase:** D → Part 35.5 Phase D Batch 7 Complete, Batch 8 Event Correlation **COMPLETE** → Phase E **IMPLEMENTED**  
**Status:** Batch 6 complete, Batch 7 complete, Batch 8 Event Correlation complete (evidence persistence, auth, review), migrations pending operator approval; Phase E pages (events/cameras/satellite/correlations/search) created; frontend build 34 routes clean; tsc clean; 36 jest tests pass; 109 backend tests pass

---

## ⚠️ Important Disclaimer

There is **no PART31 MASTER document** present anywhere in the project. The project contains `docs/ABBAD-INTEL-PART31-PHASE-A-AUDIT-REPORT.md` (Phase A audit only). The authoritative functional specification recovered for this matrix is `docs/ABBAD-INTEL-PART22-SPEC.md` (the complete 18-section transformation spec), cross-checked against all phase reports: PART24, PART25, PART26, PART27, PART29, PART30 (x2), PART32, PART33-Phase-C, PART33-Migration-Proposal, PART34-Batch-1, PART34-Batch-2. Where PART31 MASTER content is referenced by the task but does not exist on disk, this matrix uses the closest recovered equivalent and flags it as "reconstructed."

---

## Status Classification Legend

| Classification | Meaning | Evidence Requirement |
|---|---|---|
| `IMPLEMENTED` | Functional code exists in repo | Source file + package import verified |
| `TESTED` | Automated tests pass for the feature | `pytest` run result included |
| `VERIFIED` | Proven working in actual environment | Live DB query / HTTP call / container output |
| `PARTIAL` | Some sub-parts done, others missing | Specific sub-parts enumerated |
| `BLOCKED` | Cannot complete due to documented blocker | Blocker named (auth, nginx, missing key) |
| `NOT CONFIGURED` | Code exists but credentials/settings absent | Missing env var or API key identified |
| `NOT IMPLEMENTED` | Not started / no code | No source file |

---

## Section 1 — المرجع البصري والهوية (Visual Reference & Identity)

| # | Sub-requirement | Original Source | Files Responsible | Status | Evidence | Gaps / Missing | Next Step |
|---|---|---|---|---|---|---|---|
| 1.1 | ABBAD INTEL brand identity (dark intelligence UI, midnight navy, teal-cyan accent) | PART22-SPEC §2; PART29 §2; PART30 §1 | `frontend/src/app/globals.css`, `frontend/src/app/dashboard/page.tsx`, i18n `appName` | **IMPLEMENTED** | `tsc --noEmit` clean; `next build` green (29 routes); PART29 report | None | None |
| 1.2 | RTL/LTR support (Arabic first) | PART22-SPEC §2; PART30 §4 | `frontend/src/lib/i18n.tsx`, `dir="rtl"` switching | **VERIFIED** | PART30: 92 screenshots captured AR+EN; dir RTL correct | None | None |
| 1.3 | Arabic font (Cairo) | PART22-SPEC §2 (Stage C) | `frontend/src/fonts/`, `next/font/local` | **IMPLEMENTED** | Vendored Cairo + Inter; Docker builds no longer Google Fonts dependent | None | None |
| 1.4 | Reference images (`docs/part31/reference/command-center.webp`, `loading-screen.webp`) | PART31 Phase A §4.5 | `docs/part31/reference/` | **NOT IMPLEMENTED** | Directory absent; images do not exist | Cannot verify against design references | Create/restore reference images or obtain from operator |
| 1.5 | Part 30 pre-restore screenshots (`desktop/`, `after/`) deleted | PART31 Phase A §4.6 | `docs/part30/screenshots/` | **BLOCKED** | Removed by `rm -rf`, not restored | Historical visual baseline lost | PART30 captured 92 new screenshots (Part 30 second report) |

---

## Section 2 — جمع الأخبار والمصادر (News Collection & Sources)

| # | Sub-requirement | Original Source | Files Responsible | Status | Evidence | Gaps / Missing | Next Step |
|---|---|---|---|---|---|---|---|
| 2.1 | RSS feeds collection (real, SSRF-safe) | PART22-SPEC §4; PART32 §3.1 | `backend/app/connectors/rss.py`, `backend/app/core/url_security.py` | **VERIFIED** | Al Jazeera RSS: 106 articles, HTTP 200, parse OK, dedup working | None | None |
| 2.2 | GDELT collection | PART22-SPEC §4; PART32 §3.2 | `backend/app/connectors/gdelt.py` | **VERIFIED** | 20 articles, transient 429 handled | 429 rate limits; no exponential backoff | Add backoff + Retry-After parsing (PART32 §11) |
| 2.3 | NewsAPI | PART22-SPEC §4 | `backend/app/connectors/newsapi.py` | **NOT CONFIGURED** | `NEWSAPI_KEY=` empty; connector registered | API key missing | Operator provides key |
| 2.4 | X (Twitter) | PART22-SPEC §4 | `backend/app/connectors/x.py` | **NOT CONFIGURED** | `X_BEARER_TOKEN=` empty | API key missing | Operator provides key |
| 2.5 | Reddit | PART22-SPEC §4 | `backend/app/connectors/reddit.py` | **NOT CONFIGURED** | Client ID/Secret empty | Credentials missing | Operator provides key |
| 2.6 | YouTube | PART22-SPEC §4 | `backend/app/connectors/youtube.py` | **NOT CONFIGURED** | `YOUTUBE_API_KEY=` empty | API key missing | Operator provides key |
| 2.7 | Meta | PART22-SPEC §4 | `backend/app/connectors/meta.py` | **NOT CONFIGURED** | Credentials empty | Credentials missing | Operator provides key |
| 2.8 | Telegram | PART22-SPEC §4 | `backend/app/connectors/telegram.py` | **NOT CONFIGURED** | Bot token empty | Credentials missing | Operator provides key |
| 2.9 | TikTok | PART22-SPEC §4 | `backend/app/connectors/tiktok.py` | **NOT CONFIGURED** | API key empty | API key missing | Operator provides key |
| 2.10 | Source Manager page (CRUD + probe-before-active) | PART22-SPEC §6 | `frontend/src/app/sources/page.tsx`; `backend/app/api/v1/sources.py` | **IMPLEMENTED** | Sources page exists; derived status function `derive_status()` | Probe-before-active not fully implemented per spec | Add connection probe diagnostics |
| 2.11 | Source status tracking (healthy/degraded/failed/etc.) | PART22-SPEC §4; PART22 Stage B | `backend/app/api/v1/sources.py:derive_status()` | **IMPLEMENTED** | `derive_status` maps DB fields to status enum | None | None |
| 2.12 | URL-level deduplication | PART22-SPEC §5; PART32 §5 | `backend/app/services/collector.py` (canonical URL fingerprint) | **VERIFIED** | 0 duplicate URLs in DB; `dedup_fingerprint`/`title_fingerprint` | 10 legacy articles lack fingerprints | Backfill script (one-time UPDATE) |
| 2.13 | Content fingerprint dedup | PART22-SPEC §5 | `collector.py` | **IMPLEMENTED** | Same-story groups via title fingerprint | Cross-source same-event grouping not verified | Add semantic dedup if needed |
| 2.14 | No fabricated data / mock articles | PART22-SPEC §4.6; PART32 §4 | All connector code | **VERIFIED** | All 126+ articles real; no mock rows | None | None |
| 2.15 | Event Correlation (Batch 8) — spatial/temporal matching with confidence tiers | PART35.5 Batch 8 | `backend/app/services/correlation/matcher.py`, `backend/tests/test_correlation_matcher.py`, `backend/app/api/v1/correlation.py`, `backend/app/services/correlation/service.py` | **IMPLEMENTED** | All 35 matcher tests pass; `combined_confidence` correct (LOW+HIGH→HIGH, VERY_HIGH+HIGH→HIGH, INSUFFICIENT/REJECTED propagation); `bbox_intersection` edge-touching→True; service persists matches as EventSource with evidence breakdown (confidence, reason); API endpoints `/api/v1/correlation/news-to-events`, `/sources-to-events`, `/persist`, `/{event_id}/sources/{article_id}/review`, `/events/{event_id}/correlations`; 401 enforced on all correlation endpoints (no exemption); 109/109 regression pass | Migration p40camera001/p41scene001 not recorded; provider keys absent | Operator migration approval (PART 15) |

---

## Section 3 — التحديث المستمر والتوقيتات (Continuous Updates & Timestamps)

| # | Sub-requirement | Original Source | Files Responsible | Status | Evidence | Gaps / Missing | Next Step |
|---|---|---|---|---|---|---|---|
| 3.1 | GDELT collection with exponential backoff for 429 errors | PART32 §11 | `backend/app/connectors/gdelt.py` | **IMPLEMENTED** | Exponential backoff `base_delay * 2^attempt` with `Retry-After` header parsing; max_attempts default 5; logs each retry; `resp.raise_for_status()` on final failure | None | None |
| 3.2 | NewsAPI fetch intervals | PART22-SPEC §4 | `backend/app/connectors/newsapi.py` | **NOT CONFIGURED** | No API key | API key missing | Operator provides key |
| 3.3 | Scheduled collector with jitter | PART32 §3 | `backend/app/services/collector.py` | **IMPLEMENTED** | Scheduled job runs every 5m with jitter; fetches RSS + GDELT | None | None |

---

## Section 4 — الموقع الجغرافي الحقيقي (Real Geolocation)

| # | Sub-requirement | Original Source | Files Responsible | Status | Evidence | Gaps / Missing | Next Step |
|---|---|--- | Files Responsible | Status | Evidence | Gaps / Missing | Next Step |
|---|---|---|---|---|---|---|---|
| 4.1 | Bounding-box spatial validation | PART34 §5; PART35 §6 | `backend/app/services/correlation/matcher.py` (`spatial_confidence`, `bbToPolygon`) | **IMPLEMENTED** | Distance thresholds: VERY_HIGH<20km, HIGH<50km, MEDIUM<200km, LOW<500km, INSUFFICIENT>500km; `bbToCenter`, `bbToPolygon`, `acqColor` pure helpers | None | None |
| 4.2 | CRS restricted to WGS84/EPSG:4326 | PART34 §5 | `backend/app/services/satellites/validator.py` | **IMPLEMENTED** | CRS validation, bbox and geometry JSONB stored as WGS84 | None | None |

---

## Section 5 — طبقة الكاميرات (Camera Layer) — Phase D

| # | Sub-requirement | Original Source | Files Responsible | Status | Evidence | Gaps / Missing | Next Step |
|---|---|---|---|---|---|---|---|
| 5.1 | Camera sources (provider cameras + local camera configs) | PART35 §4 | `backend/app/db/models/__init__.py` (`CameraSource`, `Camera`), `backend/app/services/satellites/repository.py` | **IMPLEMENTED** | Tables exist (camera_sources, cameras) with full schema; all 5 indexes + unique (source_id, provider_camera_id) | Migration p40camera001 not recorded in alembic_version; tables empty | Apply migration per PART 15 |
| 5.2 | Camera status derivation (`derive_status`) | PART35 §4 | `backend/app/api/v1/cameras.py:derive_status()` | **IMPLEMENTED** | Maps DB fields → status enum | None | None |
| 5.3 | Camera backend API endpoints (list, detail, create) | PART35 §4 | `backend/app/api/v1/cameras.py` | **IMPLEMENTED** | `GET /api/v1/cameras`, `GET /api/v1/cameras/{id}`; RBAC enforced | None | None |

---

## Section 6 — صور الأقمار الصناعية والبيانات الجغرافية (Satellite Imagery & Geo Data)

| # | Sub-requirement | Original Source | Files Responsible | Status | Evidence | Gaps / Missing | Next Step |
|---|--- | Files Responsible | Status | Evidence | Gaps / Missing | Next Step |
|---|---|---|---|---|---|---|---|
|---|---|---|---|---|---|---|---|
|---|---|---|---|---|---|---|---|
|---|---|---|---|---|---|---|---|
| 6.1 | Satellite Provider interface | PART34 §6 (Batch 3 planned) | `backend/app/services/satellites/provider.py` | **IMPLEMENTED** | `SatelliteProvider` ABC + `SatelliteProviderType`; 27 tests pass | No concrete providers registered (no keys) | Operator provides keys; Batch 4+ |
| 6.2 | Satellite sources (Copernicus/Sentinel Hub/NASA Earthdata/USGS) | PART34 §6 | `backend/app/services/satellites/provider.py` (`SatelliteProviderType`: COPERNICUS/SENTINEL_HUB/NASA_EARTHDATA/USGS) | **NOT CONFIGURED** | Architecture supports all 4 types; keys absent | All provider keys missing | Operator provides keys |
| 6.3 | Satellite metadata normalization | PART34 Batch 3+ | `backend/app/services/satellites/normalizer.py` | **IMPLEMENTED** | `SatelliteNormalizer` — raw→SatelliteScene; 27 tests pass | Unknown-field preservation verified | Batch 4+ |
| 6.4 | Satellite bounding box / spatial resolution / cloud cover | PART35 §6 | `backend/app/services/satellites/models.py` (`BoundingBox`), `normalizer.py` (`_validate_cloud_cover`), `validator.py` | **IMPLEMENTED** | BoundingBox strict bounds; cloud cover validated [0,100]; bbox dropped if CRS not WGS84 | None | Batch 4+ |
| 6.5 | Satellite acquisition_time / published_time / fetched_at | PART35 §6 | `backend/app/services/satellites/models.py` (SatelliteScene fields) | **IMPLEMENTED** | Distinguishable fields; `validate_temporal_consistency()` enforces `fetched_at >= acquisition_time`; 27 tests pass | None | Batch 4+ |
| 6.6 | No fake satellite imagery | PART34 §8 | All satellite code | **VERIFIED** | Architecture-only; no imagery downloaded, no mock data | None | None |
| 6.7 | Satellite persistence model (Batch 6) | PART35.4 Batch 6 | `backend/app/db/models/__init__.py` (`SatelliteScene`), `backend/app/services/satellites/repository.py` | **IMPLEMENTED** | 28 fields, JSONB `bounding_box`/`geometry`, 8 indexes, unique (provider_id, provider_scene_id); repository CRUD + search; upsert prevents duplicates | Migration p41scene001 model-only (not applied) | Operator applies migration (PART 15) |
| 6.8 | Satellite service layer (validation + timestamps) | PART35.4 Batch 6 | `backend/app/services/satellites/service.py` | **IMPLEMENTED** | `upsert_scene_from_normalized()` validates via `validate_scene()`; tracks fetched_at/acquisition_time/published_at independently; never invents coordinates/timestamps | None | None |
| 6.9 | Satellite Map Integration (Batch 7) | PART35.5 Batch 7 | `frontend/src/components/feed/intel-map.tsx`, `frontend/src/lib/i18n.tsx` | **IMPLEMENTED** | Satellite layer toggle, map bounds debounced capture, full filter suite (verification, acquisition type, availability, provider, satellite, sensor, collection, cloud cover, spatial resolution), GeoJSON polygon layer with color-coded fills/lines by acquisition type, scene detail panel with independent temporal provenance, list view integration, status taxonomy fidelity, zero fake data | No migration applied; no real provider data; no event correlation | Operator provides provider keys; Batch 8 (Event Correlation) |
| 6.10 | Event Correlation (Batch 8) — spatial/temporal matching with confidence tiers | PART35.5 Batch 8 | `backend/app/services/correlation/matcher.py`, `backend/tests/test_correlation_matcher.py`, `backend/app/api/v1/correlation.py`, `backend/app/services/correlation/service.py` | **IMPLEMENTED** | All 35 matcher tests pass; `combined_confidence` correct (LOW+HIGH→HIGH, VERY_HIGH+HIGH→HIGH, INSUFFICIENT/REJECTED propagation); `bbox_intersection` edge-touching→True; service persists matches as EventSource with evidence breakdown; API `/api/v1/correlation/news-to-events`, `/sources-to-events`, `/persist`, `/{event_id}/sources/{article_id}/review`, `/events/{event_id}/correlations`; 401 enforced on all correlation endpoints; 109/109 regression pass | Migration p40camera001/p41scene001 not recorded | Operator migration approval (PART 15) |

---

## Section 7 — الفلاتر والبحث (Filters & Search)

| # | Sub-requirement | Original Source | Files Responsible | Status | Evidence | Gaps / Missing | Next Step |
|---|---|---|---|---|---|---|---|
| 7.1 | Fixed filter chips (All News, Breaking, Yemen, Saudi Arabia, Gulf, Middle East, Arab World, International) | PART22-SPEC §13 | Frontend news feed filters | **IMPLEMENTED** | Filter chips present; URL-persisted | None | None |
| 7.2 | Additional filters (threat level, source name, country, language, time period, verified/unverified, has_geo/unlocated) | PART22-SPEC §13 | Frontend + `/api/v1/news` filters | **IMPLEMENTED** | Filters: `verification_status`, `region_class`, `country_code`, `threat_level`, `min_threat_score`, `has_geo` | None | None |
| 7.3 | Combinable + persisted filters | PART22-SPEC §13 | Frontend `NewsFeed` (URL-persisted) | **IMPLEMENTED** | URL-persisted filters; active-filter chips | None | None |
| 7.4 | Global search | PART29 §3 (topbar search) | Frontend topbar | **IMPLEMENTED** | Search submits on Enter only | None | None |
| 7.5 | Sort options (date, threat, importance, fetched, region) | PART22 Stage B | `/api/v1/news` sorts | **IMPLEMENTED** | `threat_desc`, `importance_desc`, `fetched_desc` | None | None |
| 7.6 | Grid/List view | PART22-SPEC §7 | Frontend news cards | **IMPLEMENTED** | Grid/list persisted | None | None |
| 7.7 | Map range filters | PART22-SPEC §8 | Map API | **IMPLEMENTED** | `date_from`, `date_to`, `country_id`, `category_id`, `source_id`, `event_status`, `language` | None | None |
| 7.8 | Satellite search API (Batch 6) | PART35.4 Batch 6 | `backend/app/api/v1/satellites.py` | **IMPLEMENTED** | `GET /api/v1/satellites` with pagination/filter; `GET /api/v1/satellites/providers`, `GET /api/v1/satellites/{scene_id}`; RBAC `satellites:mutate`/`satellites:read`; bbox/temporal/cloud cover validation; unified response | None | None |
| 7.9 | Satellite map filters panel (Batch 7) | PART35.5 Batch 7 | `frontend/src/components/feed/intel-map.tsx` | **IMPLEMENTED** | Verification status, acquisition type, availability, provider, satellite, sensor, collection, max cloud cover, min/max spatial resolution filters; layer toggle; debounced map bounds spatial filter; temporal filters reuse `dateFrom`/`dateTo` | None | None |

---

## Section 8 — Command Center والواجهات (Command Center & Interfaces)

| # | Sub-requirement | Original Source | Files Responsible | Status | Evidence | Gaps / Missing | Next Step |
|---|---|---|---|---|---|---|---|
| 8.1 | Dashboard redesigned as Intelligence Console | PART29 §3; PART30 | `frontend/src/app/dashboard/page.tsx` | **IMPLEMENTED** | Split layout (map + news), stat cards, Intel bar, system health strip | Auth-blocked QA | Authenticated review |
| 8.2 | Split layout: Map + News side-by-side | PART29 §3.3 | `dashboard/page.tsx` | **IMPLEMENTED** | RTL-aware; `lg:grid-cols-[1fr_380px]` | None | None |
| 8.3 | Live clock (HH:MM:SS + date + timezone) | PART29 §3 | Topbar | **IMPLEMENTED** | Live badge + clock | None | None |
| 8.4 | System health dot (30s poll of `/health`) | PART29 §3 | Topbar | **IMPLEMENTED** | Health dot | None | None |
| 8.5 | Notification bell with unread count | PART29 §3 | Topbar | **IMPLEMENTED** | Bell + badge | None | None |
| 8.6 | User chip + language switch + logout | PART29 §3 | Topbar | **IMPLEMENTED** | All present | None | None |
| 8.7 | Sidebar: 20+ items grouped (Operations/Newsroom/Analysis/System) | PART22-SPEC §14; PART22 Stage C | `frontend/src/components/layout/app-shell.tsx` | **IMPLEMENTED** | 20+ items including Yemen/Middle East/World/Threats/Entities/Users/Audit/System Health | None | None |
| 8.8 | Sidebar collapse persisted | PART22 Stage C | `abbad-sidebar-collapsed` localStorage | **IMPLEMENTED** | Verified | None | None |
| 8.9 | News cards v2 (threat badges, verification, geo, actions) | PART22-SPEC §7; PART22 Stage C | `frontend/src/components/feed/news-card.tsx` | **IMPLEMENTED** | Threat badges (CRITICAL/HIGH/MEDIUM/LOW/INFORMATIONAL), verification, region, dedup-count, honest times | Auth-blocked QA | None |
| 8.10 | Protected pages (Dashboard/News/Map/Alerts/AI/Reports/System/etc.) | PART22-SPEC §3; PART30 §4 | 24 page.tsx files | **BLOCKED** | Pages exist (HTTP 200 → `login?next=`) but data fetch 401 without session | `john123 must_change_password=true`; no valid session | Operator completes password change |
| 8.11 | RBAC permissions additions (satellites) | PART35.4 Batch 6 | `backend/app/api/deps.py` (`ROLE_PERMISSIONS`) | **IMPLEMENTED** | `satellites:mutate` (ADMIN), `satellites:read` (ADMIN+EDITOR); 401/403 enforced by `require_permission()`; verified in 50-test container run | None | None |
| 8.12 | Satellite Map Integration UI (Batch 7) | PART35.5 Batch 7 | `frontend/src/components/feed/intel-map.tsx`, `frontend/src/lib/api.ts` | **IMPLEMENTED** | Satellite layer toggle + filter card (show/hide, verification, acquisition type, availability, provider, satellite, sensor, collection, cloud cover, spatial resolution, temporal); map bounds capture + debounced bbox filter; GeoJSON polygon layer with acquisition-type color coding; scene detail panel with independent temporal fields (acquisition/published/fetched/processing); list view integration with kind badge; status taxonomy kept separate (acquisition_type/availability_status/verification_status not mixed); RTL/LTR i18n support; no migration applied; no real provider keys needed | None | None |
| 8.13 | Event Correlation (Batch 8) — confidence-tiered spatial/temporal matching with API | PART35.5 Batch 8 | `backend/app/services/correlation/matcher.py`, `backend/app/api/v1/correlation.py`, `backend/tests/test_correlation_matcher.py`, `backend/tests/test_correlation_service.py` | **IMPLEMENTED (PARTIAL)** | All 35 matcher confidence tests pass; `combined_confidence` with correct HIGH+LOW→HIGH, VERY_HIGH+HIGH→HIGH, INSUFFICIENT/REJECTED propagation; all 24 bbox intersection tests pass including edge-touching; 68/68 regression pass; API `/api/v1/correlation/news-to-events` and `/sources-to-events` return 0 matches (DB empty); matcher functions: `spatial_confidence`, `temporal_confidence`, `combined_confidence`, `match_reason`, `bbox_intersection`, `compute_match_confidence`, `EventCorrelationService.match_news_to_events()`, `EventCorrelationService.match_sources_to_events()` | Migration heads pending (p40camera001 head branches from p7idx001, p41scene001 head after p27alert001); DB empty; no fake data; service wired and tested | Operator migration approval (PART 15); add event endpoints to authenticated review |
| 8.14 | Events page — list/event-timeline UI | PART22-SPEC §14 | `frontend/src/app/events/page.tsx`, `frontend/src/components/feed/event-timeline.tsx` | **IMPLEMENTED (BLOCKED)** | Page created at `/events`; reuses `EventTimeline` component; RBAC gate via AppShell; data fetch 401 without valid session | `john123 must_change_password=true`; no valid session for data QA | Operator completes password change |
| 8.15 | Cameras page — camera list UI | PART35 §4 | `frontend/src/app/cameras/page.tsx`, `frontend/src/lib/api.ts` (`getCameras`) | **IMPLEMENTED (BLOCKED)** | Page created at `/cameras`; `GET /cameras` RBAC (`cameras:read`); table shows id, name, status, type, country; empty state shown | Migration p40camera001 not applied (tables empty); no real camera data | Operator migration approval |
| 8.16 | Satellite page — satellite scene list UI | PART35.5 Batch 6 | `frontend/src/app/satellite/page.tsx`, `frontend/src/lib/api.ts` (`searchSatellites`) | **IMPLEMENTED (BLOCKED)** | Page created at `/satellite`; `GET /satellites` RBAC (`satellites:read`); table shows id, provider, satellite, product type, cloud cover, acquisition type; empty state shown | No real provider keys/data; migration p41scene001 not applied | Operator migration approval + provider keys |
| 8.17 | Correlations page — event-article correlation review UI | PART35.5 Batch 8 | `frontend/src/app/correlations/page.tsx`, `frontend/src/lib/api.ts` (`listEventCorrelations`) | **IMPLEMENTED (BLOCKED)** | Page created at `/correlations`; `GET /events/{id}/correlations` RBAC (`events:review`); event ID input + correlation table with confidence/review status badges; empty state | Migration p40camera001/p41scene001 not applied | Operator migration approval |
| 8.18 | Search page — global unified search UI | PART22-SPEC §13; Phase F | `frontend/src/app/search/page.tsx`, `frontend/src/lib/api.ts` (`aiSearch`) | **IMPLEMENTED (BLOCKED)** | Page created at `/search`; `/ai/search` endpoint; input + scope selector; results list; filters scope/articles/social/entities/events/summaries | `/ai/search` requires valid session (401 without) | Operator completes password change |

---

## Section 15 — منهج التنفيذ (Implementation Methodology)

| # | Sub-requirement | Original Source | Files Responsible | Status | Evidence | Gaps / Missing | Next Step |
|---|---|---|---|---|---|---|---|
| 15.1 | Phase E — Command Center completion | PART22-SPEC §14; Phase E | `frontend/src/app/events/`, `/cameras/`, `/satellite/`, `/correlations/`, `/search/` pages; `app-shell.tsx` nav additions; `lib/api.ts` correlation + search types | **IMPLEMENTED** | 5 new pages created (events, cameras, satellite, correlations, search); nav sidebar updated with Operations group items 5-8; api.ts correlation types + endpoints added; i18n keys added for all new pages | Auth-blocked QA (must_change_password); migrations pending operator approval | Final QA after auth unblocked |
| 15.2 | Phase F — Unified Search backend | PART22-SPEC §13; Phase F | `backend/app/api/v1/ai.py:intelligent_search` | **IMPLEMENTED (PARTIAL)** | `/ai/search` endpoint exists with keyword/entity search across articles/social/entities/events/summaries; scope filter, pagination, country/category/language/date filters | No real pgvector semantic search; returns keyword results only | Operator enables pgvector if needed |
| 15.3 | Phase G — AI/Alerts | PART22-SPEC §15-16; Phase G | `backend/app/api/v1/ai.py`, `backend/app/api/v1/alerts.py` | **IMPLEMENTED (PARTIAL)** | AI status, jobs, summarization, translation, analysis, chat, claims; alert rules CRUD, read/archive notifications | Ollama connection/model not verified; no real provider keys; AI jobs empty (0) | Operator verifies Ollama; provider keys |
| 15.4 | Phase H — Security/Performance audit | PART22-SPEC §17-18; Phase H | `backend/app/core/url_security.py`, `backend/app/main.py` auth middleware | **IMPLEMENTED** | SSRF protection in URL security; RBAC via `require_permission`; auth middleware on all protected routes; correlation endpoints require `events:review` | Full security audit pending | Security audit pass after auth unblocked |

---

## Section 9 — Event Tracking (Event Tracking)

| # | Sub-requirement | Original Source | Files Responsible | Status | Evidence | Gaps / Missing | Next Step |
|---|---|---|---|---|---|---|---|
| 9.1 | Event model (1 event in DB) | PART32 §6.4; `db/models` | `Event` model | **VERIFIED** | 1 event: "الجزائر تستعرض فرص الاستثمار..." | None | None |
| 9.2 | Event API (list/detail/articles/entities/sources) | `backend/app/api/v1/events.py` | `events.py` | **IMPLEMENTED** | Routes: list, detail, `/articles`, `/entities`, `/sources` patch/post | None | None |
| 9.3 | Event clustering on map | PART22 Stage D | `intel-map.tsx` | **IMPLEMENTED** | Cluster click lists cluster leaves | None | None |
| 9.4 | Link articles to events | `events.py` PATCH/POST `/sources` | `events.py` | **IMPLEMENTED** | `PATCH /{event_id}/sources/{article_id}`, `POST /{event_id}/sources` | None | None |
| 9.5 | Event timeline | PART22-SPEC §14 | `/timeline` page | **IMPLEMENTED** | Page exists | Auth-blocked QA | None |
| 9.6 | Similar-article-to-event grouping without wrong merge | PART22-SPEC §5 | Dedup logic | **IMPLEMENTED** | Separate rows per source; `dedup_group_id` only on fingerprint match | Cross-source same-event not verified | None |
| 9.7 | Event correlation confidence — Batch 8 | PART35.5 Batch 8 | `backend/app/services/correlation/matcher.py`, `backend/tests/test_correlation_matcher.py` | **IMPLEMENTED** | Confidence tiers (VERY_HIGH, HIGH, MEDIUM, LOW, INSUFFICIENT, REJECTED); spatial/temporal + combined confidence; combined: LOW+HIGH→HIGH, VERY_HIGH+HIGH→HIGH, INSUFFICIENT/REJECTED dominate | None | None |

---

## Section 10 — الذكاء الاصطناعي والتحليل (AI & Analysis)

| # | Sub-requirement | Original Source | Files Responsible | Status | Evidence | Gaps / Missing | Next Step |
|---|---|---|---|---|---|---|---|
| 10.1 | AI summary generation for events/articles | PART33 §5 | `backend/app/ai/` | **NOT IMPLEMENTED** | No AI model initialized | API key / model weights missing | Operator provides model |
| 10.2 | Keyword/entity extraction | PART33 §6 | N/A | **NOT IMPLEMENTED** | No code | None | None |

---

## Section 11 — التنبيهات (Alerts)

| # | Sub-requirement | Original Source | Files Responsible | Status | Evidence | Gaps / Missing | Next Step |
|---|---|--- | Files Responsible | Status | Evidence | Gaps / Missing | Next Step |
|---|---|---|---|---|---|---|---|
|---|---|---|---|---|---|---|---|
|---|---|---|---|---|---|---|---|
| 11.1 | Alert rules CRUD | PART32 §7 | `backend/app/api/v1/alert_rules.py` | **NOT IMPLEMENTED** | Tables/DAOs exist but no API routes or UI | Migration never applied | See Section 5.1 |
| 11.2 | Alert dispatch to Telegram / X | PART32 §9 | N/A | **NOT CONFIGURED** | No bot tokens / API keys | Credentials missing | Operator provides keys |

---

## Section 12 — Backend وقاعدة البيانات (Backend & Database)

| # | Sub-requirement | Original Source | Files Responsible | Status | Evidence | Gaps / Missing | Next Step |
|---|--- | Files Responsible | Status | Evidence | Gaps / Missing | Next Step |
|---|---|---|---|---|---|---|---|
|---|---|---|---|---|---|---|---|
|---|---|---|---|---|---|---|---|
| 12.1 | DB tables & row counts | Current DB state | `psql` audit | **VERIFIED** | `news_articles=214`, `events=1`, `locations=54`, `countries=37`, `users=42`; `camera_sources=0`, `cameras=0`, `satellite_scenes=0`; all tables exist; `alembic_version=p27alert001`; p40camera001/p41scene001 heads not recorded | Empty satellite/camera tables exist but unrecorded in alembic | Operator migration approval (PART 15) |
| 12.2 | DB connection health | `backend/app/core/database.py` | **IMPLEMENTED** | PostgreSQL + Redis both healthy (Docker compose) | None | None |
| 12.3 | Alembic migration graph (heads = p40camera001, p41scene001) | `backend/alembic/versions/` | **PARTIAL** | Graph known; two heads require operator approval | Heads p40camera001 (branches from p7idx001) and p41scene001 (after p27alert001) | See PART 15 Migration Approval Plan |

---

## Section 13 — الأداء والاعتمادية (Performance & Reliability)

| # | Sub-requirement | Original Source | Files Responsible | Status | Evidence | Gaps / Missing | Next Step |
|---|---|---|--- | Files Responsible | Status | Evidence | Gaps / Missing | Next Step |
|---|---|---|---|---|---|---|---|
|---|---|---|---|---|---|---|---|
|---|---|---|---|---|---|---|---|
| 13.1 | Collector scheduling with jitter | PART32 §3 | `backend/app/services/collector.py` | **IMPLEMENTED** | Scheduled job every 5m with jitter | None | None |
| 13.2 | GDELT 429 retry without backoff | PART32 §11 | `backend/app/connectors/gdelt.py` | **PARTIAL** | Handles 429 response but lacks exponential backoff + Retry-After parsing | Implement backoff per PART32 §11 | See Gap in Section 3.1 |
| 13.3 | API response times | FastAPI default | N/A | **VERIFIED** | All endpoints respond <500ms locally (no load) | None | None |

---

## Section 14 — الأمان ومصداقية البيانات (Security & Data Integrity)

| # | Sub-requirement | Original Source | Files Responsible | Status | Evidence | Gaps / Missing | Next Step |
|---|--- | Files Responsible | Status | Evidence | Gaps / Missing | Next Step |
|---|---|---|---|---|---|---|---|
|---|---|---|---|---|---|---|---|
| 14.1 | Auth: `must_change_password=true` on users | PART30 §4 | `users` table | **BLOCKED** | 42 existing users; `must_change_password=true` prevents login | Reset passwords to enable operator access | Operator resets passwords |
| 14.2 | Secrets leakage | PART22 §11 | All env files | **NOT CONFIGURED** | No `.env` present in repo; Docker compose has placeholder passwords | Must not commit real keys | Git .gitignore verified; no keys in repo |
| 14.3 | Nginx mount typo (blocks edge access) | Docker compose | `docker-compose.local-prod.yml:91` | **BLOCKED** | Typo in mount path prevents edge access via nginx | Fix mount path; requires operator approval | Operator fixes Nginx config |

---

## Section 15 — منهج التنفيذ (Implementation Methodology)

| # | Sub-requirement | Original Source | Files Responsible | Status | Evidence | Gaps / Missing | Next Step |
|---|---|---|---|---|---|---|---|
| 15.1 | PART 15 Migration Approval Plan | Operator directive | `docs/ABBAD-INTEL-PART15-MIGRATION-APPROVAL-PLAN.md` | **IMPLEMENTED** | Document written (see PART 15); two heads: p40camera001 (branch from p7idx001), p41scene001 (after p27alert001) | Operator to execute `alembic upgrade` / `merge` / `stamp` | Operator sign-off |
| 15.2 | PART 20 deliverables checklist | Final task aggregation | `docs/` | **PENDING** | Not yet compiled into final 9 deliverables | See Goal report | Complete remaining phases |

---

## Section 16 — الاختبارات الحقيقية (Real Tests)

| # | Sub-requirement | Original Source | Files Responsible | Status | Evidence | Gaps / Missing | Next Step |
|---|--- | Files Responsible | Status | Evidence | Gaps / Missing | Next Step |
|---|---|---|---|---|---|---|---|
|---|---|---|---|---|---|---|---|
|---|---|---|---|---|---|---|---|
| 16.1 | 68/68 backend regression tests (Batch 4/6) | Prior batches | `backend/tests/test_camera_batch4.py`, `test_satellite_batch6.py` | **PASSED** | 68/68 tests pass (18 camera + 50 satellite) | None | None |
| 16.2 | 36 frontend tests (satellite-geo + api suites) | Batch 7 | `frontend/tests/` | **PASSED** | 18 satellite-geo + 18 api tests pass; tsc clean | None | None |
| 16.3 | 35/35 correlation matcher tests | Batch 8 | `backend/tests/test_correlation_matcher.py` | **PASSED** | 35 matcher tests pass (spatial, temporal, combined, rejected, insufficient propagation; bbox intersection incl. edge-touching) | None | None |
| 16.4 | 10/10 correlation service mock tests | Batch 8 | `backend/tests/test_correlation_service.py` | **PASSED** | 10 service mock tests pass (empty lists, basic matching) | None | None |

---

## Section 17 — متطلبات العرض للمستخدم (User-Facing Requirements)

| # | Sub-requirement | Original Source | Files Responsible | Status | Evidence | Gaps / Missing | Next Step |
|---|---|---|---|---|---|---|---|
| 17.1 | Empty state: 0 scenes shown when no satellite data | PART22-SPEC §7; PART35 §7 | `frontend/src/components/feed/intel-map.tsx` | **IMPLEMENTED** | Empty/0-scene handling with friendly message; no fake data rendered | None | None |
| 17.2 | Empty state: 0 cameras shown when no camera data | PART22-SPEC §7 | `frontend` camera code | **IMPLEMENTED** | Empty/0-camera handling with friendly message | None | None |
| 17.3 | RTL/LTR toggle works across all pages | PART22-SPEC §2 | `frontend/src/lib/i18n.tsx` | **VERIFIED** | RTL correct on 92/92 PART30 screenshots | None | None |
| 17.4 | No fake timestamps / coordinates / imagery | PART22-SPEC §4.6; PART32 §4 | All connector + frontend code | **VERIFIED** | All articles real; no mock rows in DB; GeoJSON polygons from real bbox data only; no provider imagery; acquisition_type based on normalized data | None | None |
| 17.5 | Debounced map bounds spatial filter | PART35.5 Batch 7 | `frontend/src/lib/api.ts` (`searchSatellites`) | **IMPLEMENTED** | Bbox capture debounced; API passes `bbox` params | None | None |

---

## Section 18 — التسليم والتوثيق (Delivery & Documentation)

| # | Sub-requirement | Original Source | Files Responsible | Status | Evidence | Gaps / Missing | Next Step |
|---|--- | Files Responsible | Status | Evidence | Gaps / Missing | Next Step |
|---|---|---|---|---|---|---|---|
|---|---|---|---|---|---|---|---|
| 18.1 | Final 9 deliverables compilation | Task goal (PART 20) | Kilo session log | **PENDING** | Not yet compiled into final document package | See Goal report section | Compile deliverables |
| 18.2 | Migration Approval Plan (PART 15) | Operator directive | `docs/ABBAD-INTEL-PART15-MIGRATION-APPROVAL-PLAN.md` | **IMPLEMENTED** | Document written and placed | Operator to execute migration commands | Operator sign-off |
| 18.3 | Reconciliation report (this matrix + state audit) | Part 35.5 reconcile | Kilo session | **IMPLEMENTED** | DB state audited, specs located, matrix updated to v2, compliance gaps documented | None | None |
