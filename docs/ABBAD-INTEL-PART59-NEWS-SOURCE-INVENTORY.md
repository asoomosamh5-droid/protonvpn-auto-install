# ABBAD-INTEL PART59 — News Source Inventory

## 1. Executive Summary
Read-only investigation of all registered news sources. 4 sources inspected via database queries, connector code inspection, and public feed fetches. Source statuses are based on operational runtime data: article counts, sync status, error counts, and connector behavior. No configuration changes, secret exposure, or container restarts were performed.

## 2. News Source Inventory

| # | Source Name | Type | Enabled | Config (jsonb) | Last Sync | Sync Status | Error Count | Consecutive Failures | Current Status |
|---|-------------|------|---------|----------------|-----------|-------------|-------------|----------------------|----------------|
| 1 | Al Jazeera RSS | rss | ✅ yes | `{"url": "https://www.aljazeera.net/aljazeerarss/.../2b9818b5-1cf9-4a51-88e5-3f6d462aa5a6.xml", "limit": 5, "language": "ar"}` | 2026-12-13 09:45:46 | `ok` | 0 | 0 | **VERIFIED WORKING** |
| 2 | GDELT World News | gdelt | ✅ yes | `{"query": "world", "timespan": "1d", "maxrecords": 10}` | 2026-12-13 09:45:45 | `ok` | 0 | 0 | **DEGRADED** (rate limited) |
| 3 | NewsAPI Top | newsapi | ✅ yes | `{"country": "us"}` | 2026-12-13 09:40:07 | `error` | 221 | 221 | **BROKEN** (missing credentials) |
| 4 | search-test-cam | json | ✅ yes | `{"method": "GET", "enabled": true, "headers": {}, "category": "cameras", "endpoint": "https://example.test/feed", ...}` | 2026-12-13 09:45:46 | `error` | 97 | 97 | **BROKEN** (unresolvable host) |

## 3. Source-Specific Findings

### 3.1 Al Jazeera RSS (rss)
- **Feed URL:** `https://www.aljazeera.net/aljazeerarss/2b9818b5-1cf9-4a51-88e5-3f6d462aa5a6/2b9818b5-1cf9-4a51-88e5-3f6d462aa5a6.xml`
- **HTTP status:** `200 OK` (redirect via `-L` handled; internal fetch uses `fetch_bytes_safely` with httpx which follows redirects)
- **Parsing:** `feedparser` successfully parses channel and entries
- **Article ingestion:** 394 articles in `news_articles` attributed to this source (published range: 2026-12-08 to 2026-12-13)
- **Job behavior:** Scheduled jobs (`interval=300s`) complete successfully (`status=completed`) with `items_collected=0` — deduplication prevents re-ingestion of existing articles
- **Credentials required:** None (pure RSS/Atom feed, no API key)
- **User-visible impact:** Frontend `/map` and `/news` pages render Al Jazeera articles correctly
- **Root cause of PART56 105 failures:** This source had 0 failures in the current window (confirmed operational)

### 3.2 GDELT World News (gdelt)
- **API endpoint:** `https://api.gdeltproject.org/api/v2/doc/doc` (free, no key required)
- **Connector:** `GDELTConnector` — implements its own retry logic (5 attempts, exponential backoff) on HTTP 429
- **HTTP status:** Returns `429 Too Many Requests` when rate limit exceeded; request body explains: `"Please limit requests to one every 5 seconds or contact kalev.leetaru5@gmail.com for larger queries"`
- **Rate limit behavior:** GDELT enforces ~1 request per 5 seconds; the connector retries 5 times with `base_delay_seconds=2.0`, doubling each attempt
- **Article ingestion:** 60 articles in `news_articles` (published dates: 2026-12-09, fetched on 2026-12-13)
- **Job failures in last 24h:** 1 failed job — `HTTPStatusError: 429 Too Many Requests`
- **Credentials required:** None (public API)
- **User-visible impact:** Occasional missing fetches; 60 historical articles preserved
- **Classification:** **DEGRADED** — connector runs and completes, but rate limiting causes periodic failures. One failure in the last 24h observed. Not all scheduled fetches succeed.

### 3.3 NewsAPI Top (newsapi)
- **API endpoint:** `https://newsapi.org/v2/top-headlines`
- **Connector:** `NewsAPIConnector` — validates key via `_key()`, raises `ConnectorNotConfiguredError` if missing
- **Key source:** `settings.newsapi_key` loaded from `env_file: .env.production.local`
- **Current config:** `.env.production.local` contains `NEWSAPI_KEY=` **empty**
- **Connector code path:** `_key()` checks `creds.get("api_key") or settings.newsapi_key`; `source_integrations.credentials` table is **empty**, and `settings.newsapi_key` evaluates to `""`
- **Failure mode:** `ConnectorNotConfiguredError: NEWSAPI_KEY is not configured` — raised every scheduled collection cycle
- **Article ingestion:** 0 articles in `news_articles` attributed to this source
- **Job failures in last 24h:** 33 failed jobs — all `ConnectorNotConfiguredError: NEWSAPI_KEY is not configured`
- **User-visible impact:** No NewsAPI-sourced articles accessible via API; frontend map has no NewsAPI articles
- **Classification:** **BROKEN** — missing `NEWSAPI_KEY` in production env configuration. No articles from this source will ever be fetched until the key is provided. Requires operator approval to add a valid API key to `.env.production.local`.

### 3.4 search-test-cam (json)
- **Endpoint:** `https://example.test/feed` (RFC 6761 unresolvable test hostname)
- **Connector:** `RSSConnector` — attempts `fetch_bytes_safely(url)` which raises `ValueError` on DNS resolution failure
- **Failure mode:** `ValueError: feed URL host could not be resolved` — raised every scheduled collection cycle
- **Article ingestion:** 0 articles in `news_articles`
- **Job failures in last 24h:** 101 failed jobs — all `ValueError: feed URL host could not be resolved`
- **Credentials required:** None (config has `auth_config: {}`, `auth_type: null`)
- **User-visible impact:** Part of the platform appears configured but silently fails every cycle; contributes heavily to the failed-job count
- **Classification:** **BROKEN** — source enabled but its endpoint URL (`example.test`) cannot be resolved. A test/fixture source that should either be disabled or pointed at a valid feed. Disabling it eliminates 101 failures/24h.

## 4. Source Statistics (Last 24 Hours)
| Metric | Al Jazeera RSS | GDELT World News | NewsAPI Top | search-test-cam |
|--------|----------------|------------------|-------------|-----------------|
| Failed jobs | 0 | 1 | 33 | 101 |
| Completed jobs | 3+ | 2+ | 0 | 0 |
| Articles in DB | 394 | 60 | 0 | 0 |
| Items collected (last cycle) | 0 (dup) | 0 (dup) | N/A (pre-cred) | N/A (pre-resolv) |

## 5. Infrastructure Verification
- **Backend container:** `newsintel_backend:oa06-candidate-20261213-part58`, healthy, scheduler running (`_loop` task active)
- **PostgreSQL:** Reachable via `127.0.0.1:5433`, `newsintel` user, 454 articles across 4 sources
- **Redis:** Healthy (PART58 verified: `check_redis_connection()` → True, `/health/ready` → `status: ready`, `redis.healthy: true`)
- **Frontend:** `newsintel-frontend:oa06-candidate-20261213`, `/map` and `/news` pages return `200`
- **No containers restarted, no images rebuilt, no .env/secret changes** during this investigation

## 6. Summary Table
| Source | Classification | Root Cause | Fix Required | Operator Approval |
|--------|---------------|------------|--------------|-------------------|
| Al Jazeera RSS | ✅ VERIFIED WORKING | None (operational) | None | No |
| GDELT World News | ⚠️ DEGRADED | HTTP 429 rate limiting from GDELT API | Optional: increase collector interval or add backoff tuning | Optional |
| NewsAPI Top | ❌ BROKEN | `NEWSAPI_KEY` empty in `.env.production.local` | Add valid `NEWSAPI_KEY` to `.env.production.local` | **Yes** |
| search-test-cam | ❌ BROKEN | Host `example.test` cannot resolve | Disable source or replace with valid feed URL | **Yes** (or source removal) |
