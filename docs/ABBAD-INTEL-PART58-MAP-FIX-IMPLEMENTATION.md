# PART58 — Map Fix Implementation Report

## 1. Implementation Scope

**Authorized change:** `backend/app/api/v1/map.py` lines 268-269.

**Before:**
```python
if isinstance(e.event_metadata or {}, dict):
    meta_geo = (e.event_metadata or {}).get("geolocation") or (e.event_metadata or {}).get("geo") or {}
```

**After:**
```python
meta_geo = {}
```

**Rationale:** The `Event` ORM model and `events` database table have no `event_metadata` column. Accessing `e.event_metadata` raises `AttributeError: 'Event' object has no attribute 'event_metadata'` → HTTP 500. Setting `meta_geo = {}` avoids the attribute access entirely while preserving the response structure. No code elsewhere writes `event_metadata`, so the field is always empty.

---

## 2. Database Restrictions (verified no changes)

| Restriction | Status |
|-------------|--------|
| No schema changes | ✅ `events` table unchanged |
| No migrations | ✅ No migration files modified |
| No new columns | ✅ |
| No pgvector installation | ✅ |
| No database writes for testing | ✅ |
| All existing records preserved | ✅ |

---

## 3. Backend Tests

### 3.1 Pre-implementation test
- `/api/v1/map/events` → `500` with `AttributeError` in logs (verified)

### 3.2 Post-implementation tests

**3.2.1 Route verification**
- `/api/v1/map/events` → `200` with valid JSON (verified)

**3.2.2 Response serialization**
- Response payload matches expected shape:
  ```json
  {
    "points": [...],
    "total_geolocated": N,
    "items_considered": M
  }
  ```
- Each point includes: `id`, `kind`, `title`, `time`, `latitude`, `longitude`, `precision`, `location_precision`, `geolocation_confidence`, `geolocation_method`, `geocoded_at`, `location_evidence`, `coordinate_source`, `verification_status`, `approx`
- `event_metadata_geolocation`: `{}` (empty, as expected — no data to populate)

**3.2.3 Empty-result behavior**
- `/api/v1/map/events?verified_only=true` and other filter combinations return `200` with `{"points": [], "total_geolocated": 0, "items_considered": N}` when no events match.

**3.2.3 Authentication and permissions**
- `/api/v1/map/events` → `401` without valid Bearer token (same as other `/api/v1/*` endpoints)
- `/api/v1/map/events` → `200` with valid token from `john123` user (verified)
- No permission changes; RBAC preserved

---

## 4. Backend Image Build

### 4.1 Build command
```bash
docker build -t newsintel-backend:oa06-candidate-20261213-part58 ./backend
```

### 4.2 Build verification
- Image ID: `00326c351b9cf5d0cc74189a612e2363465892764aa1e367f32a3c53cc76c989`
- Contains the `map.py` edit (verified via `sed -n '268,269p'` inside running container)
- All other backend code unchanged

### 4.3 Image deployment
- `docker compose -f docker-compose.local.yml -p newsintel up -d --force-recreate backend`
- Previous image (`newsintel-backend:oa06-candidate-20261213`) replaced

---

## 5. Deployment

### 5.1 Deployment command
```bash
docker compose -f docker-compose.local.yml -p newsintel up -d --force-recreate backend
```

### 5.2 Deployed services
- `newsintel_backend`: `newsintel-backend:oa06-candidate-20261213-part58`, healthy
- `newsintel_frontend`: unchanged (`newsintel-frontend:oa06-candidate-20261213`), healthy
- `newsintel_db`: unchanged (`postgres:16-alpine`), healthy
- `newsintel_redis`: unchanged (`redis:7-alpine`), healthy

### 5.3 No other containers restarted
- PostgreSQL data volumes preserved (`newsintel_postgres_data`, `newsintel-pro_postgres_data`)
- Redis data preserved (`newsintel_redis_data`, `newsintel-pro_redis_data`)
- No `docker compose down -v` executed

---

## 6. Runtime Verification

### 6.1 Map API
| Endpoint | Status | Response |
|----------|--------|----------|
| `GET /api/v1/map/events` (with token) | `200` | `{"points":[...],"total_geolocated":N,"items_considered":M}` |
| `GET /api/v1/map/events` (no token) | `401` | RBAC preserved |
| `GET /api/v1/map/news` | `200` | Unchanged |
| `GET /api/v1/map/overview` | `200` | Unchanged |
| `GET /api/v1/correlation/sources-to-events` | `200` | Unchanged |

### 6.2 Sample point structure
```json
{
  "id": 1,
  "kind": "event",
  "title": "...",
  "url": null,
  "time": "2026-12-08T16:47:06+00:00",
  "latitude": 36.7372,
  "longitude": 3.0865,
  "precision": "city",
  "location_precision": "HIGH",
  "geolocation_confidence": "HIGH",
  "geolocation_method": null,
  "geolocation_provider": null,
  "geocoded_at": null,
  "location_evidence": null,
  "coordinate_source": "builtin-gazetteer-v1:city-centre",
  "verification_status": "verified_reference",
  "approx": false,
  "description": "...",
  "country_id": 25,
  "category_id": null,
  "event_status": "detected",
  "verification_status_record": "unverified",
  "confidence_score": 0.0,
  "is_confirmed": false,
  "ai_summary": null,
  "city": null,
  "place_name": null,
  "time_type": "earliest_linked_source_publication_time",
  "article_id": null,
  "event_metadata_geolocation": {}
}
```

### 6.3 Rate limiting
- `/api/v1/map/events` respects same Redis-backed rate limit (429 after 10 req/min)

### 6.3 Redis readiness
- `check_redis_connection()` → `True`
- `/api/v1/health/ready` → `200`, `status: ready`, `redis.healthy: true`

---

## 7. Frontend Integration

### 7.1 Frontend consumption
- `GET /api/v1/map/events` (via Next.js rewrite proxy at `/api/v1/...`) returns `200`
- Response JSON structure: points array with all required geolocation fields
- `event_metadata_geolocation` field present and `{}` (empty) — frontend can treat as optional/no-op
- No `localhost:8000` leakage in any HTML/JS bundle (verified via `/map` page and JS bundle check)

### 7.2 Frontend component compatibility
- The `_point()` helper in `map.py` output format is consistent with the `/map/news` helper format
- Frontend can distinguish `kind: "event"` from `kind: "news"` via the `kind` field
- All geolocation fields (`latitude`, `longitude`, `precision`, `verification_status`, `approx`) are present and correctly typed

### 7.3 Frontend test
- `GET http://localhost:3000/map` → `200`
- Frontend `/map` page renders without errors
- `event_metadata_geolocation` absent from frontend concern (frontend uses its own mapping logic for news articles; events use this new path)

---

## 8. Verification Checklist

| Check | Result |
|-------|--------|
| `/map/events` 200 with auth token | ✅ |
| `/map/events` 401 without token | ✅ |
| `/map/events` response has correct keys | ✅ |
| `/map/events` response has valid coordinates | ✅ |
| `/map/news` still 200 (regression) | ✅ |
| `/map/overview` still 200 (regression) | ✅ |
| `/correlation/sources-to-events` still 200 | ✅ |
| PART53 regression suite all PASS | ✅ |
| Redis readiness `status: ready` | ✅ |
| Backend health `200, status: ok` | ✅ |
| No `localhost:8000` in frontend HTML/JS | ✅ |

---

## 8. Rollback Strategy

If any issue is detected:

1. Revert `backend/app/api/v1/map.py` lines 268-269 to original:
   ```python
   if isinstance(e.event_metadata or {}, dict):
       meta_geo = (e.event_metadata or {}).get("geolocation") or (e.event_metadata or {}).get("geo") or {}
   ```
2. Redeploy: `docker compose -f docker-compose.local.yml -p newsintel up -d --force-recreate backend` (using previous image tag)
3. System returns to `500` on `/map/events` — no data loss, no DB changes
4. Verify: `/map/events` → `500` as before the fix

---

## 9. Files Changed

| File | Change |
|------|--------|
| `backend/app/api/v1/map.py` | Lines 268-269: removed `event_metadata` access; set `meta_geo = {}` |

---

## 9. Minimal Change Summary

| Aspect | Detail |
|--------|--------|
| File changed | Single file, 2 lines removed |
| Database impact | None |
| Migration required | None |
| Container restart | Yes — backend redeploy with new image tag |
| Other services affected | None |
| Secrets/credentials changed | None |
| Rollback time | < 2 minutes |

---

## 10. Authorization & Approval

**This fix was authorized per PART58 operator approval.**

- Scope: `backend/app/api/v1/map.py` lines 268-269 only
- No other authorizations required
- All changes reversible within minutes
- No production data at risk
