# PART56 — Prioritized Repair Plan

## Immediate (PART57 — Targeted Fix)
1. **Fix `/api/v1/map/events` 500** (`AttributeError: 'Event' object has no attribute 'event_metadata'`)
   - File: `backend/app/db/models/__init__.py` — `class Event` missing `event_metadata` column
   - Fix options: (a) Add `event_metadata` JSONB column with migration; (b) update `backend/app/api/v1/map.py` lines 268-279 to use `location` relationship / `nullable` metadata fields instead
   - Also fixes `/api/v1/correlation/sources-to-events` (same bug)
   - Impact: Map events layer, source-to-event correlation, event markers restored

## Short-Term (PART58+ — Configuration & External Integrations)
2. **Install pgvector** in PostgreSQL → enable semantic search (keyword-entity fallback currently)
   - Operator: run `CREATE EXTENSION IF NOT EXISTS vector;` + schema migration
   - Impact: AI search depth, entity/event similarity boosting

3. **Configure GDELT/NewsAPI credentials** (environment variables)
   - GDELT: verify query config (`query: "world"`, `timespan: "1d"`, `maxrecords: 10`) — API returning errors (105 failed jobs/24h)
   - NewsAPI: set NEWSAPI_KEY in `.env.production.local`
   - Impact: Secondary ingestion diversity (currently Al Jazeera RSS only productive)

4. **Configure social platforms** (if platform monitoring desired)
   - Env vars: X_BEARER_TOKEN, REDDIT_CLIENT_ID/SECRET, YOUTUBE_API_KEY, TELEGRAM_BOT_TOKEN, META_ACCESS_TOKEN, TIKTOK_ACCESS_TOKEN
   - No code changes required; connectors exist

## Medium-Term (Future)
5. **AI OpenAI provider** — set OPENAI_API_KEY (ollama qwen2.5:7b already functional as primary)
6. **Satellite & Camera integration** — connect real providers/cameras (currently placeholder/test data only)
7. **Alert rules + notification channels** — create first rule; SMTP config if email delivery needed
8. **Refresh token flow e2e test** — exercise `/auth/refresh` with test account (PART56 excluded due to risk)
9. **AI chat e2e** — ollama inference slow; requires model warmup/time budgeting
10. **Logout JWT revocation** (optional hardening) — current behavior is stateless JWT discard; server-side revocation would add complexity

## Priority Order Rationale
- **P0 (Event model fix)**: User-visible 500 errors on 2 endpoints; blocks map events and correlation features. Single schema/code fix.
- **P1 (pgvector)**: Unlocks semantic search quality; isolated extension install, no code changes.
- **P1 (GDELT/NewsAPI keys)**: Restores secondary ingestion; environment-only fix.
- **P2 (Social platforms)**: Feature-gated by env config; no code needed.
- **P3 (Sat/Cam, OpenAI, alert rules)**: Nice-to-have; core platform functional without them.