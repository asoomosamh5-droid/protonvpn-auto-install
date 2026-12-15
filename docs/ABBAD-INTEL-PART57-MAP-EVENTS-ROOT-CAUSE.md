# PART57 — Map Events HTTP 500: Root Cause Investigation

## Executive Summary

**Root cause:** The `AuthGateMiddleware`-gated GET `/api/v1/map/events` endpoint in `backend/app/api/v1/map.py` (lines 268-269) accesses `e.event_metadata` on an `Event` ORM instance, but the `Event` model does not define an `event_metadata` column, and the `events` database table does not contain one either. Accessing `e.event_metadata` raises `AttributeError: 'Event' object has no attribute 'event_metadata'` for every row, propagating to an HTTP 500 Internal Server Error.

**Evidence:** Verified live — `/api/v1/map/events` returns `500 {"detail":"Internal server error"}`. Backend logs show repeated `AttributeError` tracebacks on every `/map/events` call. `/map/news` works correctly (uses `article_metadata` → `metadata` column which exists).

---

## 1. Affected Components

| Component | File | Lines | Issue |
|-----------|------|-------|-------|
| Map events endpoint | `backend/app/api/v1/map.py` | 268-279 | Accesses `e.event_metadata` which does not exist on `Event` |
| Event ORM model | `backend/app/db/models/__init__.py` | 338-365 | `class Event` — no `event_metadata` column defined |
| events table schema | database `events` table | — | Columns: id, title, description, country_id, location_id, category_id, start_at, end_at, is_confirmed, confidence_score, created_at, updated_at, verification_status, event_status, ai_summary, ai_model, summary_generated_at |
| DB column check | — | — | `event_metadata` NOT present |

## 2. Root Cause Details

**Code path:**
```python
@router.get("/events")
async def map_events(...):
    events = (...).scalars().all()
    for e in events:
        ...
        meta_geo = {}
        if isinstance(e.event_metadata or {}, dict):   # <-- AttributeError here
            meta_geo = (e.event_metadata or {}).get("geolocation") or (e.event_metadata or {}).get("geo") or {}
```

The expression `e.event_metadata or {}` first **evaluates `e.event_metadata`**. Since the `Event` model defines no such attribute, SQLAlchemy raises `AttributeError` before any truthiness check. This occurs once per event row → every `/map/events` call → HTTP 500.

**Comparison with working `/map/news` endpoint:** The news path uses `a.article_metadata or {}`, where `NewsArticle.article_metadata` IS defined at model.py line 228:
```python
article_metadata: Mapped[Optional[dict]] = mapped_column("metadata", JSONB, nullable=True)
```
And `news_articles` table has `metadata` column. This confirms the `map_events` code intended to use `event_metadata` mirroring `article_metadata`, but the `Event` model was never updated with that column (migration gap).

## 3. Correlation Endpoint Status

`/api/v1/correlation/sources-to-events` → **200 OK** (`{"matches":[]}`). It uses `EventCorrelationService`, **not** `event_metadata`. It is unaffected by this bug.

## 4. Problem Classification

| Hypothesis | Verdict | Evidence |
|------------|---------|----------|
| Missing ORM field | ✅ Confirmed | `Event` class has no `event_metadata` attribute |
| Missing database column | ✅ Confirmed | `events` table lacks `event_metadata` column |
| Incorrect relationships | ❌ No | `country`, `location`, `category`, `sources` relationships exist and work |
| Invalid serialization | ❌ No | Serialization `_point()` is fine; failure is at attribute access |
| Query errors | ❌ No | `select(Event)` query executes fine; failure is post-query attribute access |
| Missing migrations | ✅ Confirmed | No migration adds `event_metadata` to `events` table |
| Another cause | ❌ No | Root cause isolated |

## 5. Smallest Safe Correction Proposal

**Do NOT add a new column / migration** — `event_metadata` is only read (never written) in `map.py` and its intended contents are unknown; adding an empty JSONB column would have no semantic value.

**Preferred fix:** Remove the `event_metadata` access from `map.py:268-269`, defaulting `meta_geo = {}`. This matches the fact that no code writes `event_metadata`, so it would always be empty.

Change lines 268-269 in `backend/app/api/v1/map.py`:
```python
# BEFORE
meta_geo = {}
if isinstance(e.event_metadata or {}, dict):
    meta_geo = (e.event_metadata or {}).get("geolocation") or (e.event_metadata or {}).get("geo") or {}

# AFTER
meta_geo = {}
```

No DB migration, no model change, no risk of data loss. The `event_metadata_geolocation` field in the response payload will always be `{}`.

## 6. Affected Files / Tables

| File | Change |
|------|--------|
| `backend/app/api/v1/map.py` | Lines 268-279: remove `event_metadata` access; set `meta_geo = {}` |

| Table | Change |
|-------|--------|
| `events` | **No change** |

## 7. Tests Needed
- `/api/v1/map/events` returns 200 (token required), payload matches `/map/news` shape minus `event_metadata_geolocation` content
- `/map/news` still returns 200 (no regression)
- `/map/overview` still returns 200
- Full PART53 regression suite passes (11 mandatory)

## 8. Rollback Strategy
Revert `map.py` to current state → endpoint returns 500 again as before; no DB state affected; zero data loss risk.

## 9. Runtime Impact
- Endpoint `/map/events` goes from 500 → 200
- `event_metadata_geolocation` field always empty (`{}`) — acceptable since no code writes `event_metadata`
- All other functionality unchanged

## 10. Uncertainty
None — root cause definitively isolated to `map.py` accessing undefined `Event.event_metadata`.
