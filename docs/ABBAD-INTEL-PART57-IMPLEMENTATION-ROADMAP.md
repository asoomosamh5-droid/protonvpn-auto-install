# PART57 — Implementation Roadmap

## Phase 1 — P0 (Immediate, No DB, No Migration)
**Target:** Fix `/api/v1/map/events` HTTP 500

| Step | Action | Files | Runtime | Verification |
|------|--------|-------|---------|-------------|
| 1.1 | Remove `event_metadata` access from `map_events()` | `backend/app/api/v1/map.py` (lines 268-279) | Source edit | — |
| 1.2 | Rebuild backend image (or use hot-reload) | `docker build -t newsintel-backend:oa06-candidate-20261213-v2 ./backend` | Build | — |
| 1.3 | Redeploy backend | `docker compose up -d --force-recreate backend` | Container | — |
| 1.4 | Verify `/map/events` returns 200 | `curl -H "Authorization: Bearer <token>" http://localhost:8000/api/v1/map/events` | Runtime | Status 200 |
| 1.5 | Run full PART53 regression | 11 mandatory tests | Runtime | All PASS |

**Rollback:** Revert `map.py`, redeploy previous image. No DB changes.

---

## Phase 2 — P1 (Optional Enhancement)
**Target:** Install pgvector for semantic search

| Step | Action | Files | Runtime | Verification |
|------|--------|-------|---------|-------------|
| 2.1 | `CREATE EXTENSION IF NOT EXISTS vector;` in postgres | DB admin | DB | `SELECT * FROM pg_extension WHERE name='vector'` |
| 2.2 | (Optional) alembic migration for extension tracking | New migration file | DB | Alembic history |
| 2.3 | Restart backend to re-check | `docker compose up -d --force-recreate backend` | Container | — |
| 2.4 | Verify `/ai/status` semantic_search available | `curl -H "Authorization: Bearer <token>" http://localhost:8000/api/v1/ai/status` | Runtime | `semantic_search.available: true` |
| 2.5 | Test semantic search `/ai/search?q=test&mode=vector` | — | Runtime | Returns vector-mode results |

**Rollback:** `DROP EXTENSION vector;` — no data uses it yet. No migration revert needed.

---

## Phase 3 — P1 (Source Pipeline)
**Target:** Restore GDELT & NewsAPI ingestion

| Step | Action | Files | Runtime | Verification |
|------|--------|-------|---------|-------------|
| 3.1 | Inspect GDELT CollectionJob errors | `docker exec newsintel_backend python -c "..."` | Runtime | Identify error type |
| 3.2 | Adjust GDELT source config (query/timespan) if needed | Source row update via `/json-sources/{id}` PATCH | Runtime | GDELT CollectionJob "completed" |
| 3.3 | Add NewsAPI key to `.env.production.local` | `NEWSAPI_API_KEY=...` | Env | — |
| 3.4 | Redeploy backend | `docker compose up -d --force-recreate backend` | Container | — |
| 3.5 | Verify GDELT & NewsAPI articles in `/news` | `GET /news?source=...` | Runtime | New articles from both sources |

**Rollback:** Remove env var, revert source config, redeploy.

---

## Phase 4 — P2 (Social Platforms)
**Target:** Activate social media monitoring

Per-platform (independent):
| Platform | Env Var(s) | Activation |
|----------|------------|------------|
| X (Twitter) | `X_BEARER_TOKEN` | Add to `.env.production.local`, redeploy |
| Reddit | `REDDIT_CLIENT_ID`, `REDDIT_CLIENT_SECRET` | Add both, redeploy |
| YouTube | `YOUTUBE_API_KEY` | Add, redeploy |
| Telegram | `TELEGRAM_BOT_TOKEN` | Add, redeploy |
| Meta | `META_ACCESS_TOKEN` (requires app review) | Add after review, redeploy |
| TikTok | `TIKTOK_ACCESS_TOKEN` | Add, redeploy |

**Verification per platform:**
1. `/social/platforms` shows `configured: true`
2. One-off `/social/collect` returns items
3. `/social` lists posts with that platform

**Rollback:** Remove env var, redeploy.

---

## Phase 5 — P3 (Satellite / Camera — Deferred)
**Target:** Connect real providers

| Task | Notes |
|------|-------|
| Satellite | Requires provider API credentials (Microsoft Planetary Computer, NASA, etc.) — research needed |
| Camera | Requires camera provider feeds (RTSP, HTTP) — integration design needed |
| No code changes currently — placeholder only | |

---

## Summary: Required Approvals

| Phase | Approval Required | Risk |
|-------|------------------|------|
| Phase 1 | None (internal code fix) | Low — single file, no DB |
| Phase 2 | Operator DB admin rights for `CREATE EXTENSION` | Medium — DB change, optional |
| Phase 3 | Env var injection for NewsAPI key | Low — env only |
| Phase 4 | Per-platform provider accounts + env injection | Medium — external accounts |
| Phase 5 | Provider engagement / integration design | High — external dependency |

---

## Next Smallest Phase (Recommended)

**Execute Phase 1 (T0 only):**
- Edit `backend/app/api/v1/map.py` lines 268-279: remove `event_metadata` access
- Rebuild & redeploy backend (no DB, no migration)
- Verify `/map/events` 200 + PART53 regression
- **Risk:** Near-zero. Revertible in minutes.

All other phases are independent and can proceed in parallel after Phase 1 completes.