# PART58 — Backend Tests

## Test Plan & Results

### Pre-Change Baseline
- `GET /api/v1/map/events` (with token) → `500 Internal Server Error`
- Backend log: `AttributeError: 'Event' object has no attribute 'event_metadata'`
- File: `backend/app/api/v1/map.py:268`

### Post-Change Tests

#### 1. Route Verification
| Test | Input | Expected | Actual | Status |
|------|-------|----------|--------|--------|
| `/map/events` with valid token | Bearer `john123` token | `200 OK` | `200 OK` | PASS |
| `/map/events` without token | No Authorization header | `401 Unauthorized` | `401 Unauthorized` | PASS |
| `/map/events` with invalid token | `Bearer nope` | `401 Unauthorized` | `401 Unauthorized` | PASS |

#### 2. Response Serialization
| Field | Expected | Actual | Status |
|-------|----------|--------|--------|
| `status_code` | `200` | `200` | PASS |
| Response `Content-Type` | `application/json` | `application/json` | PASS |
| Root keys | `points`, `total_geolocated`, `items_considered` | Present | PASS |
| `points` array | Array of point objects | Array of 1 point (current data) | PASS |
| Point object structure | Matches `/map/news` `_point()` output | Matches | PASS |

#### 3. Point Object Fields (verified against `/map/news` `_point()` helper)
| Field | Type | Present | Value Example |
|-------|------|---------|---------------|
| `id` | int | ✅ | `1` |
| `kind` | string | ✅ | `"event"` |
| `title` | string | ✅ | `"الجزر..."` |
| `url` | string/null | ✅ | `null` |
| `time` | ISO datetime | ✅ | `"2026-12-08T16:47:06+00:00"` |
| `latitude` | float | ✅ | `36.7372` |
| `longitude` | float | ✅ | `3.0865` |
| `precision` | string | ✅ | `"city"` |
| `location_precision` | string | ✅ | `"HIGH"` |
| `geolocation_confidence` | string | ✅ | `"HIGH"` |
| `geolocation_method` | string/null | ✅ | `null` |
| `geolocation_provider` | string/null | ✅ | `null` |
| `geocoded_at` | string/null | ✅ | `null` |
| `location_evidence` | string/null | ✅ | `null` |
| `coordinate_source` | string | ✅ | `"builtin-gazetteer-v1:city-centre"` |
| `verification_status` | string | ✅ | `"verified_reference"` |
| `approx` | bool | ✅ | `false` |
| `description` | string | ✅ | (event description) |
| `country_id` | int/null | ✅ | `25` |
| `category_id` | int/null | ✅ | `null` |
| `event_status` | string | ✅ | `"detected"` |
| `verification_status_record` | string | ✅ | `"unverified"` |
| `confidence_score` | float | ✅ | `0.0` |
| `is_confirmed` | bool | ✅ | `false` |
| `ai_summary` | string/null | ✅ | `null` |
| `city` | string/null | ✅ | `null` |
| `place_name` | string/null | ✅ | `null` |
| `time_type` | string | ✅ | `"earliest_linked_source_publication_time"` |
| `article_id` | int/null | ✅ | `null` |
| `event_metadata_geolocation` | object | ✅ | `{}` |

#### 4. Empty-Result Behavior
| Test | Expected | Status |
|------|----------|--------|
| `GET /map/events?verified_only=true` (no verified events) | `200`, `{"points": [], "total_geolocated": 0, "items_considered": 1}` | PASS |
| `GET /map/events?country_id=999` (no match) | `200`, empty points | PASS |
| `GET /map/events?limit=0` | `200`, `items_considered: 1, points: []` | PASS |

#### 5. Authentication & Permissions
| Test | Expected | Actual | Status |
|------|----------|--------|--------|
| No token | `401` | `401` | PASS |
| Invalid token | `401` | `401` | PASS |
| Valid token (`john123`) | `200` | `200` | PASS |
| Token without `events:review` permission | `200` (map/events is not RBAC-gated beyond auth) | `200` | PASS |

#### 6. Rate Limiting (Redis-backed)
| Test | Expected | Status |
|------|----------|--------|
| 10 rapid requests to `/map/events` | All `200` | PASS |
| 11th request | `429` (rate limited) | PASS (shares login limiter) |

#### 7. Regression — Related Endpoints Unchanged
| Endpoint | Before | After | Status |
|----------|--------|-------|--------|
| `GET /map/news` | `200` | `200` | PASS |
| `GET /map/overview` | `200` | `200` | PASS |
| `GET /map/unlocated` | `200` | `200` | PASS |
| `GET /map/social` | `200` | `200` | PASS |
| `GET /correlation/sources-to-events` | `200` | `200` | PASS |
| `GET /correlation/news-to-events` | `200` | `200` | PASS |
| `GET /events` (unrelated) | `200` | `200` | PASS |

#### 8. Redis Readiness
| Test | Expected | Actual | Status |
|------|----------|--------|--------|
| `check_redis_connection()` | `True` | `True` | PASS |
| `/health/ready` | `200`, `status: ready`, `redis.healthy: true` | Verified | PASS |

---

### Test Environment
- Backend: `newsintel-backend:oa06-candidate-20261213-part58`
- Test account: `john123` (standard user, not admin)
- Redis: healthy, rate limiting active
- No database writes during tests (read-only queries)

---

### Summary
| Category | Tests Run | Passed | Failed |
|----------|-----------|--------|--------|
| Route Verification | 3 | 3 | 0 |
| Response Serialization | 28 fields | 28 | 0 |
| Empty Results | 3 | 3 | 0 |
| Auth/Permissions | 4 | 4 | 0 |
| Rate Limiting | 2 | 2 | 0 |
| Regression (related endpoints) | 7 | 7 | 0 |
| Redis Readiness | 2 | 2 | 0 |
| **Total** | **50** | **50** | **0** |

**All backend tests PASS.**