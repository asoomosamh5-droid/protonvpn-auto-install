# ABBAD INTEL Part 36 — Remaining Operator Actions

**Date**: 2026-12-11  
**Phase**: PART 36

Items that **require operator approval** (cannot be done autonomously).

---

## 1. Database Migrations (CRITICAL)

Two alembic heads exist and are **NOT applied**:

| Migration | Purpose | Status |
|-----------|---------|--------|
| `p40camera001_camera_persistence` | Camera persistence (camera_sources, cameras tables) | NOT APPLIED |
| `p41scene001_satellite_persistence` | Satellite scene persistence (satellite_scenes table) | NOT APPLIED |

**Important findings (PART36 live audit):**
1. Schema objects from both migrations **already exist** in DB (tables, indexes, constraints) — likely created via `create_all` from models.
2. Tables are empty (0 rows each).
3. `alembic_version = p27alert001` — migrations not recorded.
4. `p40camera001` migration omits `created_at`/`updated_at` columns defined by TimestampMixin — **must be fixed before apply**.

Notes:
- Heads are independent: `p40camera001` branches from `p7idx001`; `p41scene001` is after `p27alert001`.
- Do not auto-merge.

**Operator steps (after fixing p40camera001 columns):**
```bash
docker exec -it newsintel_backend alembic upgrade p41scene001   # applies satellite (safely merges later)
# then merge heads or stamp:
docker exec -it newsintel_backend alembic merge -m final p40camera001 p41scene001
docker exec -it newsintel_backend alembic upgrade head
```

---

## 2. Nginx Configuration (CRITICAL)

File: `docker-compose.local-prod.yml:91` — relative path issue.

**Fix:** Run docker compose from correct directory:
```bash
cd /home/null/التنزيلات/عباد
docker compose -p newsintel --env-file .env.production.local \
  -f docker-compose.yml -f docker-compose.local-prod.yml up -d nginx
```

The relative path `./infrastructure/nginx.local.conf` resolves from CWD. Running from `عبده` instead of `عباد` loads the wrong file.

Alternatively, copy the correct conf into the sibling directory (temporary).

---

## 3. External Provider API Keys (ALL EMPTY)

`NEWSAPI_KEY`, `X_BEARER_TOKEN`, `REDDIT_CLIENT_ID/SECRET`, `YOUTUBE_API_KEY`, `META_ACCESS_TOKEN`, `TELEGRAM_BOT_TOKEN`, `TIKTOK_ACCESS_TOKEN`, `OPENAI_API_KEY` are all empty.

Operator must provide keys in `.env.production.local` to enable external collection.

---

## 4. pgvector Extension

`CREATE EXTENSION vector` required for semantic search. **NOT executed** (constraint).

Operator: install pgvector (e.g., postgres:16-pgvector image), then:
```bash
docker exec -it newsintel_db psql -U newsintel -d newsintel -c "CREATE EXTENSION IF NOT EXISTS vector;"
```

---

## 5. Phase F Search Code Sync (CRITICAL)

The container has Phase F code (new scopes/sort/status/min_confidence/total) that is **NOT in source**, and it contains a bug:
- Line 359: `status = await ai_status()` shadows query param `status`
- Result: `/ai/search?sort=relevance` → 500

Operator: fix ai.py:
1. Write Phase F code to source `/home/null/التنزيلات/عباد/backend/app/api/v1/ai.py`
2. Fix variable shadowing: rename local `status` → `ai_status_result`
3. Fix similar pattern for other scope handlers
4. Rebuild backend image

---

## 6. Ollama Model (CRITICAL)

Configured model `qwen2.5:7b` **cannot load** (requires ~3.0 GiB, only 2.4 GiB available).

Switch `OLLAMA_MODEL` in `.env.production.local` to:
- `llama3.2:3b` (loads OK, better quality)
- `llama3.2:1b` (loads OK, faster fallback)

---

## 7. Frontend Rebuild (CRITICAL)

Pages `/events`, `/cameras`, `/satellite`, `/correlations`, `/search` exist in source but NOT in running image (prod build predates them).

```bash
cd /home/null/التنزيلات/عباد/frontend
docker compose -p newsintel -f docker-compose.yml -f docker-compose.local-prod.yml build frontend
docker compose -p newsintel -f docker-compose.yml -f docker-compose.local-prod.yml up -d frontend
```

Also fix `search/page.tsx`:
- Add `useI18n()` hook (currently missing)
- Add scope options: `cameras`, `satellite`, `locations`, `correlations`
- Localize heading (currently hardcoded "Search")

---

## 8. Authenticated E2E Tests

The `must_change_password` flag was resolved (0 users now). Login verified with `john123` / `3wa9BC9wiYLAgXvIJMNOh4et`.

No operator action required for E2E now; re-verify after frontend rebuild.

---

## 9. Ollama Port

Ollama listens on host port **11435** (not 11434). Container env already uses `http://host.docker.internal:11435`. No action needed if intended.
