# ABBAD INTEL — Full Transformation Baseline Audit

## Project Root
`/home/null/التنزيلات/عباد/`

## Runtime Services Status

| Service | Status | Details |
|---|---|---|
| Backend (FastAPI) | ✅ Healthy | Running on port 8000, `/api/v1/health` returns OK |
| Frontend (Next.js) | ✅ Healthy | Running on port 3000, serves authenticated users |
| PostgreSQL | ✅ Healthy | 586 news_articles, 1 events, 54 locations, 157 with geolocation |
| Redis | ✅ Healthy | PONG, rate limiting active |
| Al Jazeera RSS | ✅ Operational | Collecting successfully, articles with geolocation |
| GDELT | ⚠ Rate-limited | DB-level `collect_interval_seconds=900` (15 min) overrides global `COLLECT_INTERVAL_SECONDS=1800` |
| NewsAPI | ❌ Blocked | `NEWSAPI_KEY` not configured — 79 recent job failures |
| OpenAI | ❌ Missing | `OPENAI_API_KEY` not configured |
| Ollama | ✅ Working | `qwen2.5:7b` model configured, chat endpoint functional |
| X/Twitter/Reddit/Telegram/Meta/TikTok | ❌ Incomplete credentials | No API keys configured |

## Database Overview

| Table | Row Count | Notes |
|---|---|---|
| news_articles | 586 | Arabic + English mix, 157 with location_id |
| locations | 54 | Verified city coordinates via builtin-gazetteer-v1, precision=city |
| events | 1 | Single event: "algeria investment opportunities" (confidence=0.4, unverified) |
| article_summaries | 1 | Single summary record |
| entities | 4 | Minimal entity tracking |
| users | 141+ | Including admin john123 |

## Key API Endpoints (Verified Working)

| Endpoint | Status | Notes |
|---|---|---|
| `/api/v1/health` | ✅ | Returns status ok |
| `/api/v1/map/overview` | ✅ | Geolocated/unlocated counts, filter facets |
| `/api/v1/map/news` | ✅ | Returns map points with precision/confidence provenance |
| `/api/v1/map/events` | ✅ | Single geolocated event point |
| `/api/v1/map/unlocated` | ✅ | Records without reliable coordinates |
| `/api/v1/news` | ✅ | RSS feed with Arabic/English articles, geolocation |
| `/api/v1/meta` | ✅ | Countries, categories, languages, sources |
| `/api/v1/ai/status` | ✅ | Ollama configured, semantic search unavailable (no pgvector) |
| `/api/v1/ai/chat` | ✅ | Returns responses from qwen2.5:7b, currently "insufficient_information" for grounded queries |
| `/api/v1/ai/search` | ✅ | Keyword-entity search, returns article matches |
| `/api/v1/stats/dashboard` | ✅ | Full dashboard statistics |

## Geolocation Pipeline

- **Verified city coordinates**: 157 articles have location_id with builtin-gazetteer-v1:city-centre precision
- **Country centroids**: Used as approximate fallback
- **Unlocated**: Articles without reliable geography appear in `/map/unlocated`, NOT as map markers
- **Confidence classification**: VERIFIED / HIGH / MEDIUM / LOW / UNLOCATED based on precision and verification_status

## Auth

- Admin login: `john123` / password from `.env.production.local`
- User roles: VIEWER, OPERATOR, ADMIN
- RBAC enforced via AuthGateMiddleware on all `/api/v1/*` except health + auth entry points

## News Collection Pipeline

- **Al Jazeera RSS**: Operational, collecting articles with Arabic content
- **GDELT**: DB-level override at 900s, global env at 1800s (doesn't affect GDELT)
- **NewsAPI**: Disabled — missing credentials
- Collection scheduler: Enabled, interval from `COLLECT_INTERVAL_SECONDS` env var (currently 1800s)

## AI Assistant

- Provider: Ollama (`qwen2.5:7b` at `host.docker.internal:11435`)
- Capability: Chat responses, article summarization, entity extraction
- Blockers: Semantic search unavailable (pgvector not installed); chat currently returns "insufficient_information" when querying about platform data because retrieval layer doesn't ground in actual articles/events

## Known Issues (from previous parts)

- D-7: GDELT DB-level `collect_interval_seconds=900` override means env change 300→1800 doesn't change GDELT frequency
- D-8: Config change affects ALL sources without per-source DB overrides
- NewsAPI key required for full provider coverage
- OpenAI key required for OpenAI provider fallback
- pgvector extension not installed → semantic search unavailable