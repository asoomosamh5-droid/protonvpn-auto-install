# ABBAD INTEL — Part 22 Transformation Report

Platform: **عبّاد | ABBAD INTEL — Intelligence & News Monitoring**
(being transformed from NEWSINTEL PRO; existing code, database, volumes and
data are preserved and extended — nothing was deleted or recreated).

> Secrets policy: this report contains **no passwords, hashes, tokens or API
> keys**. Initial-admin credentials are referenced only as “set via
> environment at bootstrap time” (§10).

---

## Stage A — Audit (2026-12-09)

### A.1 Runtime state at audit start

- Local-production stack (Part 21 cutover) running healthy:
  `newsintel_nginx` (only published port `127.0.0.1:8080`),
  `newsintel_frontend`, `newsintel_backend`, `newsintel_db`
  (PostgreSQL 16.16), `newsintel_redis` (auth required). Data volumes
  `newsintel_postgres_data` / `newsintel_redis_data` reused, never deleted.
- Alembic head before Part 22: `p7idx001`. Backups verified:
  `backups/newsintel-20261209-072516.dump`,
  `backups/newsintel-20261209-080259.dump` (SHA-256 recorded in Part 21 report).

### A.2 Database inventory (38 tables, real data)

- `users`: **2** (`analyst@example.com`, `operator@newsintel.dev`, both
  active, **neither has any role assigned**; `user_roles` empty — effective
  role currently falls back to ANALYST in `api/deps.py:91-103`).
- `roles` seeded: VIEWER(5), EDITOR(6), ANALYST(7), ADMIN(8);
  `permissions` seeded: 33 rows; `role_permissions` populated.
- `news_sources`: **3** — Al Jazeera RSS (`ok`), GDELT World News (`error`,
  error_count=2), NewsAPI Top (`error`, error_count=1, no valid key).
- `news_articles`: **10**, all `verification_status='unverified'`, 0 with
  NULL `published_at` — **only because `services/normalize.py:52-90`
  fabricates `now()` when a feed provides no date** (spec §5 violation,
  Stage B fix #1). `country_id` set on 7/10, `location_id` on 4/10.
- `locations`: 54 rows (city centres with `coordinate_source` and
  `precision='city'`; country centroids flagged `country_centroid`).
- `events`: 1 (unverified), `social_posts`: 0, `notifications`: 0,
  `reports`: 0, `alert_rules`: 0, `ai_jobs`: 0, `collection_jobs`: 26.
- Categories seeded (9): Political, Military & Security, Economic,
  Humanitarian, Social Media, Technology, Disasters, Diplomatic,
  Technology News. No Energy/Maritime/Cybersecurity/Weather categories yet.

### A.3 Backend inventory

- FastAPI app (`app/main.py`), 16 v1 routers (health, auth, news, sources,
  events, entities, map, media, social, monitoring, ai, alerts, reports,
  stats, meta). SQLAlchemy 2 async models in `db/models/__init__.py`
  (711 lines, all tables), Alembic chain:
  `38c07cb06482 → p4social001 → p5ai0002 → p6map001 → p7idx001`.
- **Auth today:** email+password (bcrypt), public register creates an
  immediately-active user (no approval), access 30 min / refresh 7 days,
  login 10/min + register 20/h rate limits (middleware mounted, Phase 7),
  audit-logged login/register/refresh. RBAC exists in `api/deps.py`
  (`ROLE_PERMISSIONS`, `require_permission`) and is enforced on mutations
  (sources mutate/collect, events review, AI use, users/audit admin) —
  **but every content READ endpoint (news, sources, events, entities,
  media, map, AI reads, stats, meta) is anonymous today.**
  No username column, no account-status workflow, no change-password,
  no password-reset, no must-change-password, no bootstrap admin.
- **Connectors:** RSS (real, SSRF-safe fetch, feedparser), GDELT (real API),
  NewsAPI (real, needs key), X/YouTube/Reddit/Telegram/Meta/TikTok
  connectors present (official APIs, need keys/tokens; TikTok/Meta minimal).
  Ingestion: canonical-URL dedup only (`collector.py:76`), every article
  inserted `unverified`, source `sync_status` ∈ {ok,error} + `error_count`
  + `last_sync_at` (no last_error/success/consecutive-failure/probe).
  Geo (`services/geo.py`) is provenance-aware: city-centre coordinates with
  `precision='city'`, country-centroid flagged approximate — but map API
  still plots centroid points (Stage D will list those as unspecified).
- **AI:** provider abstraction Ollama/OpenAI-compatible
  (`ai/providers.py`); grounded chat (`ai/chat.py`) retrieves real
  articles/social/events/entities as citations with anti-invention system
  prompt; jobs pipeline (summaries/translation/extraction/clustering)
  exists. No temporal-window commands, no persisted conversations.
- **Alerts/reports:** rule engine (`services/alerts.py`) evaluates rules →
  notifications; reports service has 8 templates, PDF (reportlab, Arabic
  reshaping) + CSV (formula-injection-safe) export, schedules. No XLSX
  (openpyxl not in requirements), no Yemen/ME/threat templates, no
  hour-range presets in UI. Scheduler collects all active sources every
  `COLLECT_INTERVAL_SECONDS` (currently disabled in prod env).

### A.4 Frontend inventory

- Next.js (app router), 15 pages: `/`, `/dashboard`, `/news`, `/news/[id]`,
  `/breaking`, `/map`, `/ai`, `/social`, `/timeline`, `/alerts`,
  `/notifications`, `/reports`, `/sources`, `/settings`, `/media`.
- i18n AR/EN complete (287 keys, RTL/LTR switching persisted), dark theme
  (CSS variables), MapLibre GL 4.7.1 with clustering + layer toggles +
  selected-article panel + unlocated list (no curved connector line yet),
  full typed API client. Branding still **NEWSINTEL PRO** (layout title,
  i18n strings, shell, footer); **no Arabic font** (Inter only);
  `use-live.ts` hardcodes `ws://host:8000` (broken behind same-origin
  production — Stage C fix); refresh token returned but never used;
  no global auth guard (login-first), no show/hide password, no
  remember-me, no 401 interceptor.
- News cards show image/source-name/country/published/category/breaking/
  summary/original-link only; no fetched-time, time-since, threat,
  verification, geo, source-count, map/save/AI actions, no image
  placeholder, no grid/list toggle, sort only date, filters reset on
  navigation (no URL/localStorage persistence), no filter chips.
- Sidebar: 13 items (spec needs 20). Missing pages: Yemen Watch, Middle
  East Watch, World Monitor, Threat Assessment, Entities, User
  Management, Audit Logs, System Health. No breaking-news ticker (§9).
- AI page: single-turn chat, citations typed but not rendered, no
  history/typing/copy/stop/retry. Alerts/notifications/reports centers
  exist and are functional (rules CRUD, prefs, PDF/CSV, schedules).

### A.5 Gap matrix (spec → state → stage)

| Spec | State | Stage |
|---|---|---|
| §2 ABBAD identity, fonts, threat colors | MISSING (still NEWSINTEL PRO, no Arabic font) | C |
| §3 Login-first, username, approval workflow, roles enforced, bootstrap admin + forced change, reset/change password, remember-me, silent refresh | PARTIAL (email auth + RBAC mutations exist; reads anonymous; no states/bootstrap/reset) | B + C |
| §4 Real-news integrity, source status tested, dedup, verification | PARTIAL (real connectors + URL dedup + unverified default; fabricated dates; no probe/fingerprint/verify lifecycle) | B |
| §5 Six time fields + delay + honest nulls | MISSING (fabricated `now()` fallback; NOT NULL published_at) | B |
| §6 Source Manager probe-before-Active | PARTIAL (CRUD + SSRF validation; no probe/diagnostics/status set) | B + C |
| §7 News cards full fields/actions/views | PARTIAL (basic card) | B (API fields) + C |
| §8 Map centre, verified coords only, point↔card curved links | PARTIAL (MapLibre + panel + clusters; centroid points plotted; no connector line) | D |
| §9 LIVE BREAKING NEWS ticker | MISSING | C |
| §10 Threat engine (score/level/factors, Yemen priority, reviewable) + Threat Assessment page | MISSING | B + C |
| §11 ABBAD AI chat: history, temporal commands, citations, copy/report/stop | PARTIAL (grounded single-turn chat) | E |
| §12 Alerts center types/rules/mute | PARTIAL (rules+notifications exist; no source-failure/threat-change auto alerts, no mute) | F |
| §13 Fixed combinable persisted filters | MISSING (dropdowns, ephemeral) | C |
| §14 Sidebar 20 items + collapse | PARTIAL (13 items) | C |
| §15 Reports ranges/templates/PDF+CSV+Excel | PARTIAL (8 templates, PDF/CSV; no XLSX/hour presets/Yemen·ME·threat) | F |
| §16 System Health dashboard | MISSING (only /health/ready db+redis) | F |
| §17 Acceptance tests | — | G (isolated fixtures; existing suites must stay green) |

### A.6 Stage plan (no service stops; prod stack untouched until operator approves a restart)

- **Stage B** — migration `p22abbad001` (additive/reversible): users
  (`username`, `account_status`, `must_change_password`), articles
  (nullable honest `published_at` + `published_at_source`,
  `source_updated_at`, `first_seen_at`, `fetched_at`, `last_checked_at`,
  `dedup_fingerprint`, `dedup_group_id`, threat/importance/region fields,
  manual override + reviewer), sources (`last_error`, `last_success_at`,
  `consecutive_failures`, `last_checked_at`, `collect_interval_seconds`),
  missing categories seed, backfills. Backend: auth approval + username
  login + change/reset password + lockout, bootstrap script, read-endpoint
  auth gating, honest-time ingestion, fingerprint dedup, source probe +
  derived status, verification review endpoint, deterministic explainable
  threat service + backfill, bookmark endpoints, tests.
- **Stage C** — rebrand + Arabic font + threat palette, `/login` first
  page + global guard + silent refresh + show/hide + remember-me,
  same-origin WS, breaking ticker, filter chips (URL-persisted), cards
  v2 (grid/list, sorts, actions, placeholders), sidebar 20 + collapse,
  new pages (Yemen/ME/World presets, Threat Assessment, Entities,
  User Management, Audit Logs, System Health shell).
- **Stage D** — map: plot only verified city-precision points (centroid →
  unspecified list), left card panel (RTL-aware), animated curved SVG
  connector point↔card with hover sync, cluster article list, threat
  filter, `?article=` deep-linking from cards.
- **Stage E** — AI assistant: multi-turn history (persisted conversations),
  temporal command parsing (1h/3h/6h/12h/24h/today-Yemen…) over real
  articles with window+generated-at stamps, rendered citations, copy,
  report-from-chat, stop/retry.
- **Stage F** — alerts: source-failure + threat-escalation deterministic
  alerts, mute preferences; reports: Yemen/ME/threat templates, hour
  presets, XLSX export; System Health page + deep health endpoint.
- **Stage G** — full acceptance run (§17 list) in isolated DB/fixtures +
  real RSS fetch test, existing suites green, frontend build, browser
  console/log check. Deployment to the running stack only after explicit
  operator approval (spec §1.11).

---

## Stage B — backend/data: IMPLEMENTED + VERIFIED (2026-12-09, isolated env)

Implementation completed on host code only; the running local-prod stack
(5 containers @ 127.0.0.1:8080) was **not** stopped, rebuilt, or migrated.

Delivered:
- Migration `p22abbad001` (down `p7idx001`): additive/reversible; users
  `username`/`account_status`/`must_change_password`; articles honest
  nullable `published_at` + ingestion timestamps, dedup fingerprints +
  group, threat/importance/region + manual override/reviewer; sources
  health fields; `energy`/`maritime`/`cybersecurity` categories.
- `AuthGateMiddleware` (CORS → gate → rate-limit → security): all
  `/api/v1` reads require an access token of an approved+active account
  (checked per-request against DB); exempt = health + auth-entry.
  `must_change_password` accounts may reach only self-service endpoints
  (403 `password_change_required` elsewhere).
- Auth: registration → `pending` + VIEWER (cannot login until approved);
  login by username OR email (legacy `email` field still accepted);
  Redis lockout (10 failures / 15 min → 429); change-password; password
  reset via admin-issued 30-min tokens (no SMTP); admin user management
  (list/search/filter, approve/reject/suspend/reactivate, role changes
  with self-protection, delete only when no audit history); logout audit.
- News API: effective-threat output (manual override wins), honest
  `collection_delay_seconds`, dedup counts, `bookmarked` flag; filters
  `verification_status`, `region_class`, `country_code`, `threat_level`,
  `min_threat_score`, `has_geo`; sorts `threat_desc`, `importance_desc`,
  `fetched_desc`; bookmark POST/DELETE + `GET /news/bookmarks`;
  `PATCH /news/{id}/verification` (events:review; status limited to
  verified|unverified|disputed; manual override with reviewer+timestamp,
  audited).
- Sources API: derived `status` (disabled/auth_required/rate_limited/
  failed/degraded/connected/healthy/untested) + health fields +
  `collect_interval_seconds` override.
- `bootstrap_admin.py`: env-only `INITIAL_ADMIN_PASSWORD` (refuses weak/
  missing), username default `john123`, email default
  `<username>@abbad.intel` (EmailStr-safe), created active+superuser+
  ADMIN with `must_change_password=true`; idempotent (never resets an
  existing password).
- `backfill_threat.py`: fills NULL threat fields only (never overwrites,
  never touches `published_at` or manual overrides), stamps
  `first_seen_at` from `created_at` only when both ingestion fields are
  NULL; `--dry-run` supported; idempotent.

Verification (throwaway PostgreSQL+Redis containers, since removed;
production untouched):
- Alembic from-scratch: `upgrade head` → `downgrade p7idx001` (username
  column gone) → `upgrade head` (column back) — cycle clean.
- Full suite on migrated+seeded isolated DB: **113 passed** (Phases 3–7
  updated for the auth gate with dedicated reader fixtures + 11 new
  Part 22 tests covering lifecycle, lockout, must-change flow, reset
  tokens, suspension, threat determinism/Yemen rule, source-status
  derivation, threat filters/review/bookmarks). One Phase-6 failure was
  isolated-DB seed data (country centroids), fixed by applying
  `geo_seed` centroids in the test DB only.
- Backfill dry-run/run/re-run verified; bootstrap double-run + `john123`
  login → `must_change_password=true`, `/news` 403, `/me` 200 verified.
- Bugs found & fixed during verification: threat `seen`-set marked
  unmatched factors (false Yemen severity bonus); `UserRead.roles`
  colliding with the ORM relationship (MissingGreenlet 500 on register/
  `/me`) — responses now built explicitly via `_user_read`.

Not yet applied to the running stack: migration, code deployment, and
`john123` creation require the operator-approved restart/rebuild window
(Stage G). Legacy articles' pre-Part-22 `published_at` values (if any
were ingestion-stamped by the old collector) are left untouched by
design; the backfill only adds honest ingestion/threat fields.

Next: Stage C (ABBAD rebrand + Arabic RTL UI, login-first guard, cards v2,
20-item sidebar, breaking ticker), then D (map), E (AI assistant),
F (alerts/reports/system-health), G (acceptance + deployment).

---

---

## Stage C — ABBAD UI (login-first, Arabic RTL): IMPLEMENTED + VERIFIED (2026-12-09)

Delivered:
- Full rebrand NEWSINTEL PRO → **عبّاد | ABBAD INTEL** (layout title/metadata,
  i18n `appName`, dead NavBar/Footer, backend FastAPI title, PDF report footer,
  AI chat system prompt). Cairo (Arabic) + Inter fonts via Google Fonts;
  `--font-cairo/--font-inter` theme vars.
- Login-first global guard (`app-shell.tsx`): unauthenticated users are
  redirected to `/login?next=…`; bare auth paths bypass. `must_change_password`
  accounts are forced to `/change-password`; suspended/rejected accounts lose
  tokens and return to login. Sidebar: 20+ items (Yemen/Middle East/World
  presets, Threats, Entities, Users, Audit, System Health, Bookmarks) with
  persisted collapse (`abbad-sidebar-collapsed`).
- Auth UX: `/login` (username-or-email + remember-me + show/hide password),
  `/register` (pending approval), `/forgot` (request + token confirm),
  `/change-password`. Silent refresh-token rotation on 401 (single-flight,
  storage tier follows remember-me); `abbad:session-expired` event clears the
  session. `use-live.ts` now connects same-origin `/ws/news?token=…`.
- Breaking ticker (real breaking articles from the API only, seamless loop,
  hover-pause). News cards v2: grid/list layouts (persisted), threat badges
  (CRITICAL/HIGH/MEDIUM/LOW/INFORMATIONAL + manual), verification + region +
  dedup-count badges, honest published/fetched/delay times, bookmark toggle,
  map/AI/original actions, image placeholder. NewsFeed: URL-persisted filters
  (country/category/source/language/verification/region/threat/min-score/
  has_geo/bookmarks), sort incl. threat/importance/fetched, active-filter
  chips, broken-date honest NULL messaging.
- New pages: `/yemen` (country_code=YE), `/middle-east` (region_class),
  `/world` (fetched_desc), `/threats` (threat_desc), `/entities` (search +
  detail + articles), `/admin/users` (approve/reject/suspend/reactivate,
  roles, admin-issued reset tokens with copy, delete with confirm),
  `/admin/audit`, `/system-health` (readiness checks, derived source status,
  AI status, stats). Frontend `tsc --noEmit` clean; `next build` green
  (29 routes).

## Stage D — Map: IMPLEMENTED (2026-12-09)

- Backend: `verified_only` query param on `/map/news|events|social` (default
  off, backward compatible) excludes approximate country-centroid points;
  `/map/news` also accepts `threat_level` (effective/manual-aware) and
  `min_threat_score`, and points now carry effective `threat_score/level`.
  `/map/overview` counts gained `*_verified` breakdowns.
- Frontend: verified-only is the default toggle; threat-level filter;
  `?article=<id>` deep-link from news cards (selects point + fly-to);
  animated curved SVG connector (projected point → selected card edge,
  follows pan/zoom/resize, RTL-aware via grid order); cluster click lists
  cluster leaves in a panel; selected card shows threat badge + "open
  article" link; unlocated list unchanged (centroid-only records are never
  silently plotted when verified-only is on).

## Stage E — ABBAD AI assistant: IMPLEMENTED (frontend + stateless backend)

- Backend: `parse_temporal_window` understands EN/AR commands
  (last 1h/3h/6h/12h/24h, "آخر ساعة", "آخر ٣ ساعات" incl. Arabic-Indic
  digits, today/اليوم UTC) and Yemen intent (اليمن/Yemen → region_class=yemen
  or YE country). Retrieval filters articles by
  `coalesce(published_at, fetched_at, first_seen_at) >= cutoff`; window-only
  queries (no keywords) return the most recent matching articles. Chat
  responses carry `window_hours/label/yemen` + `generated_at`.
  `POST /ai/chat` accepts optional `history` (≤20 turns, user/assistant,
  ≤1000 chars each) passed to the provider between system prompt and the
  grounded question — multi-turn without new tables.
- Frontend: chat thread persisted in localStorage
  (`abbad-ai-chat-history-v1`, last 40 turns), rendered citations with
  source links/dates, window + generated-at stamps, copy-answer button,
  clear chat, stop (AbortController), retry last question, temporal preset
  chips (Today in Yemen / last 1h / 6h / 24h), and `/ai?article=<id>`
  prefill from news cards.

## Stage F — Alerts, reports, system health: IMPLEMENTED (2026-12-09)

- Alerts: deterministic trigger tokens encoded in the existing `channels`
  JSON list (no schema change): `threat_escalation` matches articles whose
  effective threat level is HIGH/CRITICAL (manual override wins);
  `source_failure` notifies the rule owner once per source while
  `consecutive_failures >= 3` (deduped via AlertMatch). Delivery channels
  strip the trigger tokens. UI checkboxes + badges added; existing
  mute/preference surface (in-app preference row) unchanged.
- Reports: real **XLSX** export (`GET /reports/{id}/export/xlsx`) built with
  the stdlib only (OOXML zip; Summary/Data/Articles sheets; same
  formula-injection sanitization as CSV). New templates `yemen_watch`,
  `middle_east_watch` (region_class defaults), `threat_assessment`
  (min_threat_score=50 default); `region_class`/`threat_level`/
  `min_threat_score`/`hours` report filters; quick-range presets
  (1h/6h/24h/7d/30d/90d) in the UI. Phase-6 test updated: template count is
  now ≥8 with the three new keys asserted, XLSX zip/auth asserted.
- System Health page (Stage C shell) now backed by `/health` +
  `/health/ready` (auth-gated), derived per-source status with
  last_error/consecutive failures/last success+checked, AI provider status,
  dashboard stats. `/health/ready` returns 401 anonymously by design (auth
  gate) — the page calls it with the user token.

## News detail v2 + dashboard (2026-12-09)

- `/news/[id]`: honest six-timestamp grid (published + its source,
  first-seen, fetched, last-checked, source-updated, collection delay),
  threat/verification/manual + importance + dedup badges, threat-factors
  chips, geo provenance, map deep-link, and an editor review panel
  (`PATCH /news/{id}/verification`: status + manual threat score / clear
  manual, errors surfaced, queries invalidated).
- Dashboard: "Highest-threat news (24h)" widget from the real
  `sort=threat_desc` feed, linking to `/threats` and article details.

## Stage G — Acceptance + deployment (2026-12-09)

- Backend suite on the isolated throwaway PostgreSQL/Redis (since removed):
  **116 passed** (Phases 3–7 legacy 102 + Part 22 incl. 3 new tests:
  temporal parser EN/AR, XLSX workbook + formula sanitization, threat-
  escalation alert matching; Phase-6 report test updated for 11 templates
  and XLSX export). Frontend: `tsc --noEmit` clean, `next build` green
  (29 routes).
- Deployment (previously operator-approved staged cutover: prod DB was
  migrated to `p22abbad001` and `john123` bootstrapped earlier; restart
  deferred until Stage C — now executed):
  - Fresh backup `backups/newsintel-pre-restart-20261209-232708.dump`.
  - Rebuilt `backend` + `frontend` images, recreated only those two
    containers (db/redis/nginx untouched, volumes preserved).
  - Smoke on `127.0.0.1:8080`: `/` 200 (login page shows ABBAD INTEL),
    `/api/v1/health` 200, anonymous `/news` 401, `john123` login 200 with
    `must_change_password=true` + `account_status=active`,
    must-change token → `/news` 403 `password_change_required`, `/me` 200
    superuser. Password read from `.env.production.local` by the smoke
    script only; never printed or committed.
  - Throwaway test containers `p22-test-pg` / `p22-test-redis` removed.
- Remaining operator step (first login): `john123` must change the initial
  password at `/change-password` before any content endpoint is usable —
  forced by design.

---

## PART 24 addendum — Controlled completion (2026-12-10)

Executed under operator approval with a mandatory stop before production
restart (Phase 5). Full details: `docs/ABBAD-INTEL-PART24-FINAL-REPORT.md`.

- State verified live (not assumed): prod containers healthy, alembic
  `p22abbad001 (head)`, backups present, `backend/.env` already identical
  to `/tmp/kilo/part22-env-backup.env` (no restore needed, no secrets shown).
- Backend suite re-run isolated (throwaway PG restored from backup + Redis):
  **116 passed**. `tsc --noEmit` clean; `next build` green (29 routes).
  No code changes were required.
- Rebuilt `newsintel-backend` (`0d2c79cb5dda`) and `newsintel-frontend`
  (`95c837b893ad`) images only (cached layers; IDs match deployed images).
- After explicit approval: fresh backup
  `backups/newsintel-pre-part24-restart-20261210-001550.dump`;
  `compose up -d backend frontend` run — no recreation needed (identical
  images/config); PostgreSQL/Redis/nginx untouched. `/health` 200, no
  backend errors in logs.
- Prod smoke: all 26 frontend routes 200; anonymous APIs 401; `john123`
  login 200 (ADMIN/superuser) with must-change gate returning 403 on
  content endpoints until the operator's first-login password change —
  authenticated feed/map/AI/report smoke therefore remains pending that
  operator action (by design). Read-only DB: 10 real articles, all with
  published/first_seen/fetched timestamps and threat scores; `alert_rules=0`
  (alerts isolation-tested, no prod rules yet). XLSX generated and ZIP-
  verified from isolated data.
- Cleanup: throwaway `p24-test-pg`/`p24-test-redis` removed; no prod
  volumes/data deleted; no `down -v` used. No git repo exists in the
  project directory (operator may `git init`).
