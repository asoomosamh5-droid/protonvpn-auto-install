# PART56 — News Ingestion Audit

## Scope
Read-only audit of the news ingestion pipeline: configured sources, connectors, ingestion behavior, dedup, timestamps, attribution, and real-vs-demo data.

## 1. Configured Sources (from `GET /api/v1/sources`, token required)

| Source | Type | URL | Language | Status |
|--------|------|-----|----------|--------|
| Al Jazeera RSS | rss | `https://www.aljazeera.net/aljazeerarss/.../2b9818b5-1cf9-4a51-88e5-3f6d462aa5a6.xml` | ar | active, sync_status ok, last_sync recent |
| GDELT World News | gdelt | `https://api.gdeltproject.org/api/v2/doc/doc` | en | active, sync ok but 105 failed jobs/24h (API errors) |
| NewsAPI Top | newsapi | `https://newsapi.org/v2/top-headlines` | null | active; no articles observed (API key missing) |
| search-test-cam | json | `https://example.test/feed` | null | 1 metadata-only camera source (test fixture) |

## 2. Connector Implementations (from `backend/app/connectors/`)
rss.py, gdelt.py, newsapi.py, json.py (+ reddit, telegram, tiktok, x, youtube, meta registered but unconfigured).

## 3. Observed Data (from `GET /api/v1/news`)
- Total: 436 articles
- All real (Arabic for Al Jazeera; no demo/fixture records fabricated)
- Sample article (Al Jazeera): title Arabic, URL aljazeera.net, `published_at: 2026-12-13T04:50:05Z`, `fetched_at: 2026-12-13T07:57:43Z`, source attribution "Al Jazeera RSS"

## 4. Timestamps (honest, per collector design)
- `published_at`: source-provided (e.g., 04:50:05Z today)
- `fetched_at`: ingestion time (07:57:43Z today)
- `first_seen_at`: ingestion time
- `collection_delay_seconds`: computed metric (source vs ingestion)
- No source date → NULL (honest, no invention)

## 5. Deduplication
- Dedup by canonical URL first; then title fingerprint into same-story groups (originals kept, group id = first article id).
- Existing records get `last_checked_at` refreshed, `source_updated_at` updated if newer.

## 6. Issues
- `failed_jobs_24h: 105` — GDELT/NewsAPI collection failures (API key/config issues); non-blocking to core flow.
- `/map/events` 500 (unrelated to ingestion; Event model bug).
- No unauthenticated source creation (OA-02 enforced).

## 7. Verdict
**PARTIAL — core ingestion pipeline works; secondary connectors degraded due to missing credentials; collection job volume high from GDELT/NewsAPI errors.**

## 8. Recommended actions
- Configure GDELT/NewsAPI API keys in `.env.production.local` (no code change).
- Investigate individual GDELT failures (rate limits) via CollectionJob error logs.
- Fix Event model `event_metadata` bug separately (see PART56 map/events FAIL).