# PART53 — Final Report: FIX A + FIX B Implementation Complete

## Overview

PART53 implemented two approved runtime fixes (FIX A and FIX B) from PART52 into the OA-07 unified Docker Compose topology. Both fixes applied, containers redeployed with new images, all 11 mandatory regression tests pass, and all existing data volumes preserved.

## FIX A — Next.js SSR/ISR API Routing (Resolved)

### Problem
Build-time `ARG NEXT_PUBLIC_API_URL=http://localhost:8000` was inlined into Next.js rewrite manifest and browser bundles at image-build time. Inside the frontend container, `localhost:8000` resolves to the container itself → `ECONNREFUSED` on SSR/ISR rewrite proxy calls to `http://localhost:3000/api/v1/...`.

### Solution
Decoupled browser-facing URL from server-side rewrite destination:

| Setting | Build-time value | Role |
|---------|-----------------|------|
| `NEXT_PUBLIC_API_URL` | empty | Browser `API_BASE` → relative `/api/v1` (same-origin) |
| `NEXT_PUBLIC_API_URL_INTERNAL` | `http://backend:8000` | Server-side rewrite destination via Docker DNS |

### Files Changed
- `frontend/Dockerfile`: removed `localhost:8000` default; added `NEXT_PUBLIC_API_URL_INTERNAL` ARG
- `frontend/next.config.js`: split `apiBase` / `apiInternalUrl`; rewrite uses `apiInternalUrl`
- `docker-compose.local.yml`: removed runtime `NEXT_PUBLIC_API_URL`; image tag `oa06-candidate-20261213`
- `.env`: `NEXT_PUBLIC_API_URL=` (empty)

### New Image
`newsintel-frontend:oa06-candidate-20261213` (sha256:7795fd48c76441119f7469f2fc75b4e2305761421bd0e6f4669c0fcecc644c3f)

## FIX B — /api/v1/health/ready Authentication Exemption (Resolved)

### Problem
`/api/v1/health/ready` was not in `AuthGateMiddleware._EXEMPT_EXACT`, returning `401` without auth — defeating its purpose as an unauthenticated readiness probe.

### Solution
Added `"/api/v1/health/ready"` to `_EXEMPT_EXACT`.

### File Changed
- `backend/app/main.py` line 95: `_EXEMPT_EXACT = {"/api/v1/health", "/api/v1/health/ready", "/health"}`

### New Image
`newsintel-backend:oa06-candidate-20261213` (sha256:f0a45c05e64a8b94994b8d6b8715a8d4442bd51afb74058c6ce5631cd76d7133)

## PART53 Deliverables Created (6 documents)

| # | Document | Purpose |
|---|----------|---------|
| 1 | `ABBAD-INTEL-PART53-FIX-A-IMPLEMENTATION.md` | FIX A implementation details |
| 2 | `ABBAD-INTEL-PART53-FIX-B-IMPLEMENTATION.md` | FIX B implementation details |
| 3 | `ABBAD-INTEL-PART53-OA07-TOPOLOGY-VERIFICATION.md` | Unified topology architecture + verification |
| 4 | `ABBAD-INTEL-PART53-REGRESSION-TEST-RESULTS.md` | All 11 mandatory + additional test results |
| 5 | `ABBAD-INTEL-PART53-DEPLOYMENT-REPORT.md` | Deploy procedure, runtime state, rollback |
| 6 | `ABBAD-INTEL-PART53-FINAL-REPORT.md` | This summary |

## Verification Results

**Mandatory regression tests (1-11):** All 11 PASS

| # | Test | Result |
|---|------|--------|
| 1 | Frontend homepage `/` | 200 |
| 2 | Frontend `/login` | 200 |
| 3 | Rewrite `/api/v1/meta` (with token) via port 3000 | 200 |
| 4 | Rewrite `/api/v1/news` (with token) via port 3000 | 200 |
| 5 | `/api/v1/health/ready` (no auth) | 200 |
| 6 | Readiness payload sanitized | No secrets exposed |
| 7 | `/api/v1/meta` (no auth) | 401 |
| 8 | OA-01 read (no auth) | 401 |
| 9 | OA-02 mutate (with token) | 403 |
| 10 | Login works | Token returned |
| 11 | Backend `/api/v1/health` | 200, `status: ok` |

**Additional checks:** OA-01 read with token → 200; OA-02 mutate with token → 403; no `localhost:8000` in frontend HTML/JS; volumes preserved; backend health `ok`.

**Pre-existing note:** Redis readiness detail reports `"Failed to connect"` due to a pre-existing AUTH mismatch (Redis has no `requirepass` configured; backend sends `REDIS_PASSWORD`). Predates PART53; HTTP 200 readiness contract holds. Remediation is a tracked follow-up.

## Runtime State (Post-Deploy)

| Container | Image | Status |
|-----------|-------|--------|
| newsintel_backend | newsintel-backend:oa06-candidate-20261213 | Up, healthy, port 8000 |
| newsintel_frontend | newsintel-frontend:oa06-candidate-20261213 | Up, healthy, port 3000 |
| newsintel_db | postgres:16-alpine | Up, healthy |
| newsintel_redis | redis:7-alpine | Up, healthy |

Volumes `newsintel_postgres_data` and `newsintel_redis_data` preserved; no credential changes.

## Rollback

- Frontend: revert FIX A edits + redeploy `newsintel-frontend:oa06-candidate-20261212`
- Backend: revert `main.py` line 95 + redeploy `newsintel-backend:oa06-candidate-20261212`
- Previous image tags retained for rollback

## Conclusion

PART53 complete. FIX A resolves Next.js SSR/ISR backend URL routing (browser same-origin `/api/v1` → rewrite → `backend:8000` internal DNS). FIX B exposes `/api/v1/health/ready` unauthenticated for readiness probes while preserving auth gating on all other endpoints. OA-07 unified topology operational with updated images. All regression tests pass.