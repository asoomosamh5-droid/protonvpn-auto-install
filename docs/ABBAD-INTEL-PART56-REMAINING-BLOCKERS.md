# PART56 — Remaining Blockers

| # | Blocker | Feature | Severity | Evidence | Required Action | Dependency |
|---|---------|---------|----------|----------|-----------------|------------|
| 1 | `/api/v1/map/events` returns 500 (`AttributeError: 'Event' object has no attribute 'event_metadata'`) | F (Maps), H (Correlation sources-to-events also 500) | High | Backend logs show traceback; endpoint returns `{"detail": "Internal server error"}` | Fix Event model: add `event_metadata` column (schema migration) OR update `backend/app/api/v1/map.py:268-279` to use existing Event fields | Requires schema change (out of audit scope) |
| 2 | Social media platforms all NOT CONFIGURED | E (Social) | Medium | `/social/platforms`: x, reddit, youtube, telegram, meta, tiktok all `configured: false` | Set env vars: X_BEARER_TOKEN, REDDIT_CLIENT_ID/SECRET, YOUTUBE_API_KEY, TELEGRAM_BOT_TOKEN, META_ACCESS_TOKEN | Env config change, no code |
| 3 | Semantic search unavailable (pgvector not installed in PostgreSQL) | H (Search) | Medium | `/ai/status`: `semantic_search: available: false, reason: "pgvector extension is not installed in this PostgreSQL database"`; mode keyword-entity | Install pgvector extension in PostgreSQL | Schema extension |
| 4 | AI OpenAI provider disabled | H (AI) | Low | `/ai/status`: openai `configured: false` | Set OPENAI_API_KEY | Env |
| 5 | GDELT/NewsAPI sources listed but no articles ingested | B (News) | Medium | `failed_jobs_24h: 105`; GDELT API query/timespan present but no successful articles; NewsAPI no key | Configure GDELT/NewsAPI credentials | Env/config |
| 6 | Cameras and Satellites are placeholders only | G (Sat/Cam) | Very Low | 1 test camera (search-test-cam, metadata_only, example.test feed); 0 satellite providers, overall_status unhealthy | Future provider integration | Integration work |
| 7 | `/correlation/sources-to-events` also 500 (same event_metadata bug) | H (Correlation) | High | Same AttributeError as map/events | Fix same as blocker 1 | Schema change |
| 8 | logout does not invalidate existing JWT (client-side discard) | A (Auth) | Low | `auth/logout` returns `{"ok": true}`; token still valid until TTL expiry | Change logout to reject token (revocation list) — design change | Architecture |
| 9 | Rate limit test left counters (expected behavior) | I (Redis) | Info | Login rate limit 429 after 10 req/min | None | None (normal) |
| 10 | Refresh token flow not exercised | A (Auth) | Low | PART56 excluded destructive auth tests | Exercise in isolated env | Test account |

## Notes
- No data loss, no destructive ops performed.
- No secrets exposed in reports.