# PART56 — Integrations Audit

## 1. Database Integrations
- **PostgreSQL**: `/api/v1/health` → 200, `status: ok`; connection pool active; `failed_jobs_24h: 105` in dashboard reflects CollectionJob error tracking, not DB failures.
- **Redis**: `/api/v1/health/ready` → `redis.healthy: true`; PING: PONG; rate limiting and cache operations verified post-PART55.
- **No schema drift** beyond the `event_metadata` field gap in the Event model (maps/events 500 bug).

## 2. External Provider Integrations
| Provider | Status | Required Config | Current | Notes |
|----------|--------|----------------|---------|-------|
| GDELT Project API | PARTIAL | API query/timespan (set in source config) | Source listed; `query: "world"`, `timespan: "1d"`, `maxrecords: 10`; failed_jobs 105 from API rate-limit/auth | Articles not reaching DB via GDELT; config present but API may need org/key |
| NewsAPI.org | PARTIAL | Org/API key (env var `NEWSAPI_KEY` / `REDIS_PASSWORD`-adjacent) | Source listed; no articles returned in audit samples; API inaccessible without key | Key absent from `.env.production.local` |
| X (Twitter) API v2 | NOT CONFIGURED | `X_BEARER_TOKEN` env var | `configured: false`, needs token; methods: `search_recent` | No posts ingested |
| Reddit OAuth2 | NOT CONFIGURED | `REDDIT_CLIENT_ID`, `REDDIT_CLIENT_SECRET` | `configured: false` | No posts ingested |
| YouTube Data API v3 | NOT CONFIGURED | `YOUTUBE_API_KEY` | `configured: false` | No posts ingested |
| Telegram Bot API | NOT CONFIGURED | `TELEGRAM_BOT_TOKEN` | `configured: false` | No posts ingested |
| Meta (Facebook/Instagram) | NOT CONFIGURED | `META_ACCESS_TOKEN`, app review | `configured: false`, requires business verification | No posts ingested |
| TikTok API | NOT CONFIGURED | `TIKTOK_ACCESS_TOKEN` | `configured: false` | No posts ingested |
| RSS/JSON connectors | PASS | Config in source rows | Al Jazeera RSS fully operational; JSON universal connector functional | Real articles flow via RSS |

## 2. API & Web Integration
- **Rewrite proxy**: `GET /api/v1/*` via `http://localhost:3000/api/v1/...` → backend:8000 (FIX A verified; no `localhost:8000` leakage).
- **CORS**: Backend `BACKEND_CORS_ORIGINS` includes `http://127.0.0.1:8080`, `http://localhost:8080`, `http://127.0.0.1:3000`, `http://localhost:3000`; rewrite path same-origin, CORS not primary path.
- **OpenAPI/Swagger**: `/docs`, `/redoc`, `/openapi.json` endpoints 200 (internal dev only; not prod-facing per architecture).
- **Auth flow**: Stateless JWT; `/auth/login` → token; middleware intercepts `/api/v1/*`; protected endpoints 401 without token.

## 3. Social Media Platform Integration
- All 6 platforms (x, reddit, youtube, telegram, meta, tiktok) have integration code (`connectors/*.py`) but zero configured.
- Connector registry lists 12 types: gdelt, newsapi, rss, reddit, telegram, tiktok, x, twitter, youtube, meta, facebook, json.
- `soc_notConfigured` banner displayed on `/social` page.
- No private content scraped; API integration points exist and are ready for env injection.

## 4. Map/Geolocation Integration
- **Verified coordinates**: 267/436 articles with city-level `(lat, lon)` from builtin-gazetteer-v1:city-centre; Arabic place names displayed (e.g., `'city': 'واشنطن'` = Washington).
- **Approximate country centroids**: 37 countries with centroid markers labelled `approx: False`, precision `HIGH`.
- **Unlocated articles**: 169/436 without verified coords; listed separately on `/map/unlocated`.
- **Map events**: 500 bug (`event_metadata` AttributeError) — separate from geolocation data quality.
- **No live satellite/camera feeds** — both are placeholder categories (0 providers, 1 test camera metadata_only).

## 5. AI / Semantic Integration
- **Ollama**: qwen2.5:7b configured and active; AI status 200 with auth.
- **OpenAI**: configured:false; requires OPENAI_API_KEY.
- **Semantic search**: unavailable; reason `"pgvector extension is not installed in this PostgreSQL database"`; mode falls back to `keyword-entity`.
- **AI Jobs**: process_pending_ai_jobs runs in scheduler; articles/claims/summaries extraction.

## 6. Alerting & Notification Integration
- **Alert rules**: `/alerts/rules` endpoint; 0 rules currently configured.
- **Alert triggering**: depends on correlation events; no events currently trigger alerts (1 total event exists).
- **Notifications**: in-app only (`/notifications/unread-count` → 0); email not configured (SMTP absent).
- **Redis rate limiting**: functional (429 after 10 req/min); no auth errors.

## 6. Verdict
- Core integrations (PostgreSQL, Redis, RSS) operational.
- External API integrations (GDELT, NewsAPI, social platforms) require environment credentials — not configured by default.
- Map geolocation functional with verified city coordinates.
- AI LLM functional (ollama); semantic search blocked by missing pgvector.
- No destructive external actions during audit.

## 7. Recommended Actions
1. Set NewsAPI/GDELT keys if full source diversity needed.
2. Install pgvector in PostgreSQL if semantic AI search required.
3. Configure X/Twitter/Reddit/YT/Telegram/Meta/TikTok tokens if platform monitoring desired.
4. Fix Event model `event_metadata` (separate PART56 FAIL).