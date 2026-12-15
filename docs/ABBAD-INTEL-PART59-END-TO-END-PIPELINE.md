# ABBAD-INTEL PART59 — End-to-End Pipeline Trace

## 1. Executive Summary
Read-only trace of the complete news ingestion flow: **Source → Fetcher → Scheduler/Worker → Parser → Normalizer → Deduplication → Database → API → Frontend**. The flow is verified functional for Al Jazeera RSS and GDELT (with rate-limit caveats). NewsAPI is blocked at the Fetcher stage due to missing credentials. search-test-cam fails at the Fetcher stage due to unresolvable hostname. No source code, configuration, database, or runtime changes made.

## 2. Architecture Overview

```
┌─────────────────────────────────────────────────────────────────────┐
│                        INGESTION FLOW                               │
├─────────────────────────────────────────────────────────────────────┤
│                                                                     │
│  ┌──────────┐    ┌──────────┐    ┌──────────────┐    ┌──────────┐  │
│  │  Source  │───▶│ Fetcher  │───▶│  Scheduler/  │───▶│  Parser  │  │
│  │ (RSS/    │    │(Connector│    │   Worker     │    │(feedparser│  │
│  │  API)    │    │ collect) │    │ (collector.py)│    │ / JSON)   │  │
│  └──────────┘    └──────────┘    └──────────────┘    └──────────┘  │
│                                                              │      │
│  ┌──────────┐    ┌──────────┐    ┌──────────────┐            │      │
│  │  Frontend│◀───│   API    │◀───│   Database   │◀───────────┘      │
│  │ (Next.js)│    │(FastAPI) │    │(PostgreSQL)  │                   │
│  └──────────┘    └──────────┘    └──────────────┘                   │
│        ▲              ▲                     ▲                       │
│        │              │                     │                       │
│   ┌────┴───┐    ┌─────┴───┐         ┌───────┴────┐                 │
│   │Rewrite │    │ Geocode │         │ Normalizer │                 │
│   │ /api/v1│    │ / geo   │         │ (normalize)│                 │
│   └────────┘    └─────────┘         └────────────┘                 │
│                                                                     │
│  ┌──────────────────────────────────────────────────────────────┐   │
│  │                    Deduplication                              │   │
│  │  URL fingerprint → title fingerprint → group merging         │   │
│  │  (collector.py _persist_article + normalize.py fingerprints) │   │
│  └──────────────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────────────┘
```

## 3. Stage-by-Stage Trace

### Stage 1: Source Configuration (`news_sources` table)
- **Records:** 4 sources registered
- **Al Jazeera RSS:** type=`rss`, config with feed URL, limit=5, language=ar — ✅
- **GDELT World News:** type=`gdelt`, config with query/timespan/maxrecords — ✅
- **NewsAPI Top:** type=`newsapi`, config with `{"country": "us"}` — ✅ (DB config present; credential missing)
- **search-test-cam:** type=`json`, config with endpoint `https://example.test/feed` — ❌ (unresolvable)
- **Status update path:** Every collection cycle updates `news_sources.sync_status`, `error_count`, `consecutive_failures`, `last_sync_at`, `last_error`, `last_success_at`, `last_checked_at` via `collector.py` success/failure handlers

### Stage 2: Fetcher (Connector `fetch()` + `collect()` retry wrapper)
| Connector | File | Fetch Implementation | Retry in `BaseConnector.collect()` | Retries HTTP status errors? |
|-----------|------|---------------------|-----------------------------------|----------------------------|
| RSS | `rss.py:18-71` | `fetch_bytes_safely()` → `feedparser.parse()` | 3 attempts on HTTPStatusError (429/500/502/503/504) | ✅ |
| NewsAPI | `newsapi.py:19-45` | `_key()` check → httpx GET | `ConnectorNotConfiguredError` raised **before** fetch → no retry | ❌ (correct) |
| GDELT | `gdelt.py:16-54` | httpx GET with own 5-attempt retry loop | Own retry logic; `raise_for_status()` after exhaustion | ✅ (within fetch) |

**`BaseConnector.collect()` (base.py:48-79):**
- Iterates `MAX_FETCH_ATTEMPTS = 3`
- `ConnectorNotConfiguredError` → immediate re-raise (no retry) — **correct behavior**
- `httpx.HTTPStatusError` with status in `{429, 500, 502, 503, 504}` → exponential backoff retry
- `httpx.TransportError` → retry with backoff
- Sets `self.last_sync = datetime.now(timezone.utc)` on success

### Stage 3: Scheduler / Worker
| Component | Location | Behavior |
|-----------|----------|----------|
| Scheduler loop | `app/services/scheduler.py:_loop()` | Infinite loop: collect → monitoring → AI jobs → geo → alerts → reports → sleep(interval) |
| Startup | `app/main.py:lifespan()` | `start_scheduler()` creates `_loop` task on app startup |
| Global interval | `settings.collect_interval_seconds = 300` | 5 minutes; `max(..., 30)` floor |
| Per-source interval | `news_sources.collect_interval_seconds` | Al Jazeera 300s, GDELT 900s, NewsAPI 900s, search-test-cam NULL (every cycle) |
| Collection trigger | `collect_all_active()` (`collector.py:541-558`) | Queries active sources, filters by per-source interval, calls `collect_source()` sequentially |
| Job record | `collect_with_connector()` (`collector.py:370-515`) | Creates `CollectionJob` row at start (`status=running`), updates to `completed`/`failed` at end |

**Worker status:** ✅ Scheduler task is running inside the backend container (logs show continuous "scheduled collection" entries every 5 minutes). No separate worker container — collection runs in-process via asyncio.

### Stage 4: Parser
| Source Type | Parser | Input | Output |
|-------------|--------|-------|--------|
| RSS | `feedparser` (rss.py:29) | Raw bytes from `fetch_bytes_safely` | `parsed.entries` (entry dicts) |
| GDELT | `resp.json()` (gdelt.py:54) | JSON response | `articles` array |
| NewsAPI | `resp.json()` (newsapi.py:45) | JSON response | `articles` array |

### Stage 5: Normalizer (`app/services/normalize.py`)
- **`normalize_article()`** (lines 170-211) — unified schema:
  ```json
  {
    "kind": "article",
    "title", "summary", "content", "url", "language", "author",
    "published_at", "published_at_source", "source_updated_at",
    "country_code", "category_slug", "is_breaking",
    "media", "raw"
  }
  ```
- **Timestamp honesty:** `parse_datetime()` returns `None` for missing/unparseable (never `now()`). Provenance: `feed_published` vs `feed_updated`.
- **URL canonicalization:** strips tracking params (UTM, fbclid, etc.), lowercases host
- **Title fingerprint:** `sha256(normalized_title_key)` — Arabic-aware (harakat stripped, punctuation removed)

### Stage 6: Deduplication (`collector.py:_persist_article`, lines 79-172)
| Check | Method | Action on Match |
|-------|--------|-----------------|
| URL match | `NewsArticle.url == item["url"]` | Update `last_checked_at`, `source_updated_at`; skip insert |
| Dedup fingerprint | `dedup_fingerprint(url, title)` SHA-256 | Group into existing `dedup_group_id`; corroboration++ |
| Title fingerprint | `title_fingerprint(title)` SHA-256 | Group into existing group |
| New article | No match | Insert with `dedup_group_id = article.id` |

**Verified working:** Al Jazeera scheduled jobs complete with `items_collected=0` — all fetched items recognized as duplicates, no duplicate articles created.

### Stage 7: Database (`news_articles` table)
| Metric | Value |
|--------|-------|
| Total articles | 454 |
| Al Jazeera RSS | 394 |
| GDELT | 60 |
| NewsAPI Top | 0 |
| search-test-cam | 0 |
| `published_at_source` | `feed_published`: 444, `legacy_import`: 10 |
| Earliest Al Jazeera pub | 2026-12-08 16:07:17+00 |
| Latest Al Jazeera fetch | 2026-12-13 10:06:11+00 |

**Verified: articles genuinely reach the database.** Published timestamps are distinct from fetch timestamps (e.g., GDELT: published 2026-12-09 15:15:00, fetched 2026-12-09 22:47:10).

### Stage 8: API
- FastAPI serves articles via `/api/v1/news`, `/api/v1/map/events`, `/api/v1/map/news`, `/api/v1/map/overview`
- PART58 verified `/api/v1/map/events` → HTTP 200 with valid coordinates
- Auth: Bearer token required for protected endpoints; OA-01/OA-02 gates verified in PART58

### Stage 9: Frontend
- Next.js frontend consumes API via rewrite proxy (`/api/v1/...` → `backend:8000`)
- `/map` page: `GET http://localhost:3000/map` → `200`
- `/news` page: `GET http://localhost:3000/news` → `200`
- No `localhost:8000` leakage in HTML/JS bundles (verified PART58)

## 4. Broken Links & Silent Failures

| Link | Status | Evidence |
|------|--------|----------|
| Source → Fetcher (Al Jazeera) | ✅ Working | Feed accessible, fetched every 5 min |
| Source → Fetcher (GDELT) | ⚠️ Degraded | 1 failure/24h (429 rate limit); otherwise fetching |
| Source → Fetcher (NewsAPI) | ❌ Broken | `NEWSAPI_KEY` empty; 0 articles ever; fetch never attempted |
| Source → Fetcher (search-test-cam) | ❌ Broken | `example.test` unresolvable; 0 articles; fails every cycle |
| Fetcher → Parser | ✅ Working | RSS: feedparser; GDELT/NewsAPI: JSON extraction |
| Parser → Normalizer | ✅ Working | `normalize_article` produces unified schema |
| Normalizer → Dedup | ✅ Working | URL + fingerprint matching; Al Jazeera dedup verified |
| Dedup → Database | ✅ Working | 454 articles persisted; timestamps honest |
| Database → API | ✅ Working | `/map/events` 200 (PART58); `/news` accessible |
| API → Frontend | ✅ Working | `/map` page 200; rewrite proxy verified |

## 5. Silent Failure Analysis
**No silent failures detected.** Every failure path:
1. Raises an exception
2. Is caught in `collect_with_connector()` except block (`collector.py:484-514`)
3. Writes `status='failed'` + `error_message` to `collection_jobs`
4. Updates `news_sources.sync_status='error'`, `error_count++`, `consecutive_failures++`, `last_error`
5. Broadcasts `collection_failed` via WebSocket hub
6. Logs `logger.warning("collect failed platform=%s: %s", ...)`

Successful cycles update `sync_status='ok'`, reset `error_count=0`, `consecutive_failures=0`, clear `last_error`, set `last_success_at`.

## 6. End-to-End Verification Summary

| Flow Segment | Al Jazeera RSS | GDELT | NewsAPI | search-test-cam |
|--------------|----------------|-------|---------|-----------------|
| Source config | ✅ | ✅ | ✅ (no key) | ❌ (bad URL) |
| Fetcher | ✅ | ⚠️ (429) | ❌ (no key) | ❌ (DNS) |
| Parser | ✅ | ✅ | N/A | N/A |
| Normalizer | ✅ | ✅ | N/A | N/A |
| Dedup | ✅ | ✅ | N/A | N/A |
| Database | ✅ (394 arts) | ✅ (60 arts) | ❌ (0 arts) | ❌ (0 arts) |
| API | ✅ | ✅ | N/A | N/A |
| Frontend | ✅ | ✅ | N/A | N/A |

**Conclusion:** The pipeline architecture is sound. Al Jazeera flow is verified end-to-end. GDELT flows with rate-limit caveats. NewsAPI and search-test-cam fail at Stage 2 (Fetcher) for configuration reasons, not code reasons.
