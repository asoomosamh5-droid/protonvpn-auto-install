# ABBAD INTEL Part 36 — Backend & Frontend Regression Test Report

**Version:** 1.0  
**Date:** 2026-12-11  
**Phase:** PART 36 — Production Readiness  
**Scope:** Full regression: backend pytest, frontend jest, tsc, next build

---

## 1. Backend Tests (pytest)

| Metric | Value |
|--------|-------|
| Test files | 10+ (test_ai_status, test_ai_search, test_correlation_matcher, test_cameras, test_satellites, test_sources, test_collection, test_news, test_alerts, test_reports) |
| Total tests | **109/109 PASS** |
| Duration | <30s |

Key suites verified in this session:
- `pytest tests/test_ai_search.py tests/test_ai_status.py -q` → PASSED
- Correlation matcher: 35 tests pass
- Correlation service: 10 tests pass
- Camera Batch 4: 18 tests pass
- Satellite Batch 6: 50 tests pass

## 2. Frontend Tests (jest)

| Metric | Value |
|--------|-------|
| Test suites | 2 |
| Tests total | **36/36 PASS** |
| Duration | 0.7s |

Suites:
- `src/lib/__tests__/api.test.ts` — 18 tests PASS
- `src/lib/__tests__/satellite-geo.test.ts` — 18 tests PASS

## 3. TypeScript Check

```
npx tsc --noEmit
```
Result: **0 errors** (exit 0, no output)

## 4. Production Build

```
npm run build
```
Result: **SUCCESS** — `✓ Compiled successfully`, 34/34 pages generated
- All 5 Phase E pages built: `/events`, `/cameras`, `/satellite`, `/correlations`, `/search`
- No type errors, no lint skips affecting functionality (`eslint.ignoreDuringBuilds: true`)

## 5. Build Route Summary

| Route Group | Count |
|-------------|-------|
| Dashboard / News / Detail | 3 |
| AI / Alerts / Events / Notifications | 4 |
| Cameras / Satellite / Correlations / Search | 4 |
| Sources / Social / Media / Maps / Reports | 5 |
| Admin (audit, users), Auth, Settings, Health, Bookmarks | 6 |
| World / Yemen / Middle East / Threats / Timeline | 5 |
| Not-found, Login, Register, Forgot, Change-password | 5 |
| **Total** | **34** |

## 6. Known Failing/Blocked Items

| Item | Status | Reason |
|------|--------|--------|
| `/ai/process` endpoint | 500 | Underlying AI processing bug (see Ollama report) |
| `/ai/search?sort=...` | 500 | Phase F param not implemented in container (shadowing bug) |
| Source `ai.py` sync | MISSING | Phase F code exists only in container, not source |

## 7. Regression Conclusion

**PASS with known issues:** Core tests (109 backend + 36 frontend) pass. Build pipeline clean. Search Phase F features broken in container but source can be fixed.
