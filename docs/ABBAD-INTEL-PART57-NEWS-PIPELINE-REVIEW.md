# PART57 — News Pipeline Review

## 1. Configured Sources (from `GET /api/v1/sources`, token-verified)
| Source | Type | URL | Language | Status |
|--------|------|-----|----------|--------|
| Al Jazeera RSS | rss | `https://www.aljazeera.net/aljazeerarss/...` | ar | active; sync_status ok; last_sync recent |
| GDELT World News | gdelt | `https://api.gdeltproject.org/api/v2/doc/doc` | en | active; sync_status ok; **105 failed jobs/24h** (GDELT API errors) |
| NewsAPI Top | newsapi | `https://newsapi.org/v2/top-headlines` | null | active; **no articles observed** (API key missing) |
| search-test-cam | json | `https://example.test/feed` | null | test fixture; 1 camera source (metadata_only, unverified) |

## 2. Connector Implementations (from `backend/app/connectors/`)
- **rss.py**: Fully operational — Al Jazeera RSS produces real articles (Arabic, today's dates).
- **gdelt.py**: Partially configured — source listed with `query: "world"`, `timespan: "1d"`, `maxrecords: 10`; collector errors (105/24h) from GDELT API rate-limit/auth; no articles ingested via GDELT.
- **newsapi.py**: Partially configured — source listed but no API key; no articles ingested.
- **json.py**: Universal connector — functional; `search-test-cam` source uses it with `record_path: "$"` and `field_mappings: []`.
- **Other connectors** (reddit, telegram, tiktok, x, youtube, meta, facebook): registered in `ConnectorRegistry` but **`configured: false`** — require env vars (not set).

## 3. Ingestion Behavior (from `collector.py:_persist_article`)
- **Dedup**: First by canonical URL; then by title fingerprint. Existing records get `last_checked_at` refreshed; `source_updated_at` updated if newer source date.
- **Timestamps**: `published_at` from source (e.g., 2026-12-13T04:50:05Z); `fetched_at` at ingestion time (2026-12-13T07:57:43Z); `collection_delay_seconds` computed metric.
- **Attribution**: `source.name`, `source.url` stored per article; real (Al Jazeera RSS URLs).
- **Deduplication effectiveness**: No duplicate accumulation observed (436 unique articles despite repeated collector runs).
- **Failed jobs**: `failed_jobs_24h: 105` in dashboard — collector retry logs; non-blocking; each failed attempt writes a `CollectionJob` row.

## 4. Pipeline Automation
- **Scheduler**: `services/scheduler.py` — runs every `collect_interval_seconds` (default 300 / 5 min).
- **`collect_all_active()`**: iterates all active NewsSources, calls `build_connector(source)`, runs `collector.collect()`.
- **Due rules**: `run_due_rules()` — processes monitoring rules; currently 0 rules.
- **AI jobs**: `process_pending_ai_jobs()` — currently 0 pending.
- **Geo normalization**: `normalize_unlocated_articles()` — runs in scheduler loop; no observed side effects.

## 5. Observed Data (from `GET /api/v1/news`)
- Total: 436 articles
- All real (Arabic Al Jazeera articles with today's dates 2026-12-13)
- No demo/fixture/fabricated records
- Sample article: title Arabic, URL aljazeera.net, `published_at: 2026-12-13T04:50:05Z`, `fetched_at: 2026-12-13T07:57:43Z`
- Source attribution: `source.name = Al Jazeera RSS`, source URL points to aljazeera.net

## 6. Issues
- `failed_jobs_24h: 105` — GDELT/NewsAPI collection failures; expected under missing API keys.
- `/map/events` 500 — separate Event model bug (PART57 blocker #1).
- No unauthenticated source creation (OA-02 enforced).

## 7. Verdict
**PARTIAL** — core ingestion pipeline works (Al Jazeera RSS); secondary connectors (GDELT, NewsAPI) degraded due to missing credentials; collection job volume high from GDELT/NewsAPI errors but non-blocking.

## 8. Recommended Actions (non-authorized)
- Configure GDELT/NewsAPI API keys in `.env.production.local` (no code change).
- Investigate individual GDELT failures via CollectionJob error logs.
- Fix Event model `event_metadata` bug separately (see PART57 blocker #1).