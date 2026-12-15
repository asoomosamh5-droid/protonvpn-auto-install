# ABBAD-INTEL PART60 — Regression Tests

## 1. Test Scope

Regression checks after disabling the `search-test-cam` source (id 59). No code changes, no container restarts. All tests run read-only (HTTP GET requests with auth token) plus database read-only queries.

## 2. Test Results

| # | Test | Expected | Result | Classification |
|---|------|----------|--------|----------------|
| 1 | `GET /api/v1/health` | 200 | PASS | ✅ |
| 2 | `GET /api/v1/health/ready` | 200 | PASS | ✅ |
| 3 | `GET /api/v1/map/events` (with token) | 200 | PASS | ✅ |
| 4 | `GET /api/v1/map/events` (no token) | 401 | PASS | ✅ |
| 5 | `GET /api/v1/map/news` (with token) | 200 | PASS | ✅ |
| 6 | `GET /api/v1/map/overview` (with token) | 200 | PASS | ✅ |
| 7 | `GET http://localhost:3000/map` | 200 | PASS | ✅ |
| 8 | `GET http://localhost:3000/news` | 200 | PASS | ✅ |
| 9 | OA-01 `GET /api/v1/json-sources` (no token) | 401 | PASS | ✅ |
| 10 | OA-01 `GET /api/v1/json-sources` (with token) | 200 | PASS | ✅ |
| 11 | OA-02 `POST /api/v1/json-sources` (with token) | 403 | PASS | ✅ |
| 12 | Database: source 59 `is_active` | false | PASS | ✅ |
| 13 | Database: other 3 sources `is_active` | true | PASS | ✅ |
| 14 | Database: no new jobs for source 59 since disable | 0 | PASS | ✅ |
| 15 | Database: total articles (554) | 554 | PASS | ✅ |
| 16 | Database: search-test-cam jobs preserved (196) | 196 | PASS | ✅ |
| 17 | Backend container image unchanged | `newsintel-backend:oa06-candidate-20261213-part58` | PASS | ✅ |

## 3. Detailed Checks

### 3.1 Map API (PART58 fix still active)
- `/api/v1/map/events` with token: HTTP 200, valid points with coordinates.
- `/api/v1/map/events` without token: HTTP 401 (RBAC intact).
- `/map/news`, `/map/overview`: HTTP 200.

### 3.2 Frontend integration
- `/map` page: HTTP 200.
- `/news` page: HTTP 200.

### 3.3 OA-01/OA-02 gates
- Protected read without token: 401.
- Protected read with token: 200.
- Protected mutate with token: 403.

### 3.4 Database integrity
- Total articles: 554 (unchanged from PART59 measurement of 554).
- search-test-cam jobs: 196 (unchanged).
- Other sources: active.

## 4. Summary

| Category | Count | Result |
|----------|-------|--------|
| PASS | 17 | 17/17 |
| FAIL | 0 | 0/0 |
| PARTIAL | 0 | 0/0 |
| NOT TESTED | 0 | 0/0 |

All regression tests PASS.
