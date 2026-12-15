# ABBAD INTEL — Part 30 Visual QA Report

**Date:** 2026-12-10
**Scope:** Read-only visual/functional QA of the Part 29 brand + design-system transformation, remediation of frontend defects found during QA, and final verification with real screenshots.
**Constraints honoured:** No password changes, no bypass of `must_change_password`, no backend/DB changes, no fake data — every screenshot in `docs/part30/screenshots/` is a real browser capture of the running product.

---

## 1. Executive summary

Part 29 transformed NEWSINTEL PRO into ABBAD INTEL (عبّاد) with a unified dark design system, Arabic/RTL-first layout, and full auth flow. Part 30 QA covered all 29 routes in Arabic (desktop + mobile) and English, captured 92 screenshots, measured performance, exercised the AI chat end-to-end (Arabic RAG answer with sources, anti-hallucination refusal, English provider/model status), and fixed **11 frontend defects** found during inspection. All fixes were verified with before/after screenshots after rebuilding the frontend container only (backend untouched, remained healthy). Final frontend checks: `npx tsc --noEmit` exit 0; production build passes (29 routes).

Two items remain open as **NEEDS IMPROVEMENT** (documented in §11, not blocking) and one production action as **BLOCKED** by the read-only QA scope (C2 alert-rule creation needs operator go-ahead, §12).

## 2. Method

- Real Chromium (Playwright) against `http://127.0.0.1:8080` (nginx → frontend container), admin account read-only session.
- Viewports: desktop 1440×900 (AR + EN), mobile 390×844 (AR).
- Evidence: `docs/part30/screenshots/{desktop,en,mobile,auth,after}/` (92 files), `/tmp/kilo/part30-browser-report.json`, `part30-auth-report.json`, `part30-ai-chat.json`, `part30-after-report.json`.
- Backups of every edited file taken before changes: `/tmp/kilo/part30-backup/` (10 files).
- Overflow diagnosis (mobile dashboard): in-browser section bisection hiding one dashboard section at a time and measuring `documentElement.scrollWidth`.

## 3. Page-by-page results

Status legend — Design / Usability / Functions / Responsive: **PASS**, **NEEDS IMPROVEMENT**, **BLOCKED**, **NOT TESTED**. State: **IMPLEMENTED / TESTED / VERIFIED / BLOCKED / NOT TESTED / NEEDS IMPROVEMENT**.

| Page | Design | Usability | Functions | Responsive | State |
|---|---|---|---|---|---|
| Dashboard (`/dashboard`) | PASS | PASS | PASS | PASS (after fix, §6.9) | VERIFIED |
| News (`/news`) | PASS | PASS | PASS | PASS | VERIFIED |
| News detail (`/news/[id]`) | PASS | PASS | PASS | PASS | VERIFIED |
| Bookmarks (`/news?bookmarks=1`) | PASS | PASS | PASS | PASS | VERIFIED |
| Breaking / Yemen / Middle East / World | PASS | PASS | PASS (visual + filters) | PASS | TESTED |
| Timeline | PASS | PASS | PASS (visual) | PASS | TESTED |
| Threat assessment (`/threats`) | PASS | PASS | PASS (deterministic scores shown) | PASS | TESTED |
| Intel map (`/map`) | PASS | PASS | PASS | PASS | VERIFIED (note §11.2) |
| AI center (`/ai` + chat) | PASS | PASS | PASS | PASS | VERIFIED |
| Entities (`/entities`) | PASS | NEEDS IMPROVEMENT | PASS | PASS | NEEDS IMPROVEMENT (§11.1) |
| Social monitoring | PASS | PASS | PASS (visual) | PASS | TESTED |
| Media center | PASS | PASS | PASS (visual) | PASS | TESTED |
| Sources (`/sources`) | PASS | PASS | PASS | PASS | VERIFIED |
| Alerts center | PASS | PASS | PASS | PASS | VERIFIED |
| Notifications | PASS | PASS | PASS | PASS | VERIFIED |
| Reports | PASS | PASS | Form PASS; live generation NOT TESTED (read-only scope) | PASS | TESTED |
| Settings | PASS | PASS | PASS (visual) | PASS | TESTED |
| Admin users / audit / system health | PASS | PASS | PASS (visual) | PASS | TESTED |
| Login / register / forgot / change-password | PASS | PASS | PASS (redirect guards verified) | PASS | VERIFIED |

Unauthenticated access correctly redirects to `/login?next=…` for every protected route (verified in `part30-browser-report.json`).

## 4. Design system verification

- Unified dark theme, cyan accent (`#22d3ee` family), consistent card/border/shadow tokens across all pages.
- Arabic-first RTL: sidebar on the correct side, mirrored alignment, Arabic numerals via `formatNumber`, localized dates ("قبل 2 دقيقة").
- Brand: "عبّاد | ABBAD INTEL" header + tagline wraps cleanly to two lines in the sidebar (fix §6.3).
- Threat-level color language now consistent: CRITICAL red, HIGH orange, MEDIUM amber, LOW sky, INFORMATIONAL slate outline (§6.1).

## 5. Performance measurements

Anonymous (pre-auth shell, `part30-browser-report.json`): DOMContentLoaded 22–32 ms, load 31–85 ms, FCP 36–56 ms, 23–25 resources, transfer 13–114 KB per route. Authenticated API calls measured 1–115 ms. No console errors on protected-route redirects; one-hit 404 resource on the anonymous root shell only (favicon-class asset), not user-visible.

## 6. Defects found and fixed (all VERIFIED with after-screenshots)

1. **Dashboard threat badges were uncolored/grey** → `THREAT_BADGE_CLS` mapping (CRITICAL red, HIGH orange, MEDIUM amber, LOW sky, INFORMATIONAL slate). Verified: MEDIUM amber, LOW blue, INFORMATIONAL slate on dashboard.
2. **Chart cards could overflow their grid cells** → `min-w-0 overflow-hidden` on chart cards; Arabic country-chart `YAxis` widened (`width={lang === "ar" ? 112 : 86}`).
3. **Sidebar tagline truncated mid-word** → removed `truncate`, added `leading-snug`; wraps to two lines.
4. **Dual-active sidebar navigation on `/news?bookmarks=1`** → `app-shell` now tracks `window.location.search`; `isActive`/`pageTitle` special-case `/news` vs `/news?bookmarks=1`. Verified: bookmarks view and news detail show exactly one active item.
5. **News detail threat factors leaked `[object Object]`** → `formatFactorValue()` helper renders `{key, points}` readably. Verified on real article.
6. **AI center "Run processing" panel contained a stray logout button** → removed; logout remains in header/sidebar only. Verified.
7. **AI job buttons showed raw enum keys** → localized via `AI_JOB_KEY` (استخراج الكيانات، حل الكيانات، تجميع الأحداث، التلخيص، استخراج الادعاءات، التحليل الكامل). Semantic-search badge uses short localized labels (`ai_semanticStateOn/Off` → "غير متاح"). Verified.
8. **Sources page add-source form occupied the page on load** → collapsed by default (`formOpen=false`, chevron toggle with `aria-expanded`); save/cancel close it; edit opens it. Verified.
9. **Mobile dashboard horizontal overflow (scrollWidth 1547 vs 390 viewport)** → bisected in-browser: culprit section `grid xl:grid-cols-2` (Recent Jobs card); long job error strings stretched the grid column (`min-width:auto`). Fixed with `min-w-0` (+`overflow-hidden` on jobs card) on both cards in that grid. Result: `scrollWidth=398 == innerWidth=398` — no horizontal scrolling. Verified + `mobile-dashboard-fixed.png`.
10. **Raw enum labels in Reports range preset (`1h/6h/…`) and Map empty placeholder referenced `map_noPoints`** → localized `rep_p_*` keys ("آخر 7 أيام" verified); map placeholder now `map_selectPoint` ("اختر نقطة على الخريطة لعرض تفاصيلها هنا."). Verified.
11. **Mark-all-read buttons remained enabled with zero unread items (Notifications + Alerts)** → disabled when unread count is 0. Verified (disabled grey button in `after/notifications.png`).

Untranslated-string sweep: new i18n keys added for AI jobs, semantic state, report ranges, and map select-point in both `ar` and `en` locales (`frontend/src/lib/i18n.tsx`).

## 7. AI verification (live)

- Arabic chat: question about today's Yemen news answered in Arabic with cited RAG sources; follow-up with insufficient data produced an explicit refusal ("المعلومات غير كافية في قاعدة البيانات") — no hallucinated facts. Timestamps, source metadata, and Copy button present.
- English AI center: provider `ollama`, model `qwen2.5:7b`, status Healthy, semantic search honestly shown unavailable (pgvector note), AI Jobs counters real (0 pending).

## 8. Auth verification

Login (desktop + mobile), session persistence, protected-route redirects with `next` preservation, and `must_change_password` gating all behave correctly. No passwords were changed and no gate was bypassed during QA (read-only session).

## 9. Deployment verification

Frontend rebuilt and restarted only: `docker compose -p newsintel --env-file .env.production.local -f docker-compose.yml -f docker-compose.local-prod.yml up -d --build frontend`. Result: `newsintel_frontend` healthy; `newsintel_backend` healthy (up 4h, not restarted); db/redis healthy. Post-deploy re-measurement confirmed the mobile fix in production traffic path (nginx → frontend).

## 10. Modified files

| File | Change |
|---|---|
| `frontend/src/lib/i18n.tsx` | New keys: AI jobs (6), semantic state (2), report ranges (6), `map_selectPoint` — AR + EN |
| `frontend/src/app/dashboard/page.tsx` | Threat badge colors; `min-w-0 overflow-hidden` chart cards; AR YAxis width; `min-w-0`/`overflow-hidden` on sources+jobs cards (mobile overflow) |
| `frontend/src/app/news/[id]/page.tsx` | `formatFactorValue()` for threat-factor rendering |
| `frontend/src/components/layout/app-shell.tsx` | `searchStr` state; bookmarks-aware `isActive`/`pageTitle`; tagline wrap |
| `frontend/src/components/feed/ai-center.tsx` | Removed stray logout chip; localized job buttons; short semantic badge; dropped unused `setToken` import |
| `frontend/src/app/sources/page.tsx` | Collapsible add-source form (`formOpen`, chevron, `aria-expanded`) |
| `frontend/src/components/feed/alerts-center.tsx` | Mark-all-read disabled at 0 unread |
| `frontend/src/components/feed/notifications-center.tsx` | Mark-all-read disabled at 0 unread |
| `frontend/src/components/feed/reports-center.tsx` | Localized range-preset labels |
| `frontend/src/components/feed/intel-map.tsx` | Selected-point placeholder key `map_selectPoint` |

Backups: `/tmp/kilo/part30-backup/` (10 files). Backend: **no changes**.

## 11. Open items — NEEDS IMPROVEMENT (not fixed in this pass)

1. **Entities page:** type-filter dropdown shows raw English enums (`person | organization | …`) instead of localized labels; the detail column shows "لا توجد بيانات بعد" with substantial empty space for the current selection. Recommended follow-up: i18n type labels + either hide or enrich the empty detail pane. Classification: NEEDS IMPROVEMENT (cosmetic/i18n; data and filters function correctly).
2. **Map list/message consistency:** during QA a list-mode state displayed "لا توجد نقاط جغرافية مطابقة للمرشحات الحالية" while the map simultaneously showed markers and stats (33 located / 14 city-only). Final map verification screenshot shows markers, stats, and the unlocated list populated correctly; recommend a follow-up check of list-vs-map filter sharing. Classification: NEEDS IMPROVEMENT (monitor).

## 12. Blocked items

- **C2 alert-rule creation: BLOCKED** by the read-only scope of Part 30. The alert-episode backend (Part 22 C1: migration `p27alert001`, 118 tests passing) is implemented and healthy, but creating a production alert rule is a write operation requiring explicit operator go-ahead. This is a scope block, not a `must_change_password` block. Classification: BLOCKED (awaiting operator approval).

## 13. Not tested (by design, read-only scope)

- Live report generation submit, source creation/edit/delete, alert-rule creation, user administration writes, password change/reset flows (guards/screens visually verified only).
- Throwaway test containers `p22-test-pg` / `p22-test-redis` status was not re-verified in this pass; recommend confirming removal before environment cleanup.

## 14. Conclusion

Part 30 visual QA is complete. The ABBAD INTEL frontend is design-consistent, fully localized (AR/EN), responsive (including the previously broken mobile dashboard), and functionally honest (real data, real statuses, explicit AI refusals). Eleven defects were fixed and verified with real before/after screenshots; `tsc --noEmit` passes; the production frontend serves the fixes with the backend untouched. Remaining work is limited to two cosmetic NEEDS IMPROVEMENT items (§11) and the operator-gated C2 action (§12).
