# ABBAD INTEL Part 37 — Remaining Operator Actions

**Version:** 1.0  
**Date:** 2026-12-11  
**Phase:** PART37  

Items below require **operator approval** before execution.

---

## 1. Database Migrations (DO NOT APPLY AUTONOMOUSLY)

### p40camera001 (Camera persistence)

**Drift found:** The DB tables `camera_sources` and `cameras` already exist (created by model `create_all`, which includes `created_at`/`updated_at` from `TimestampMixin`), but the migration file `p40camera001_camera_persistence.py` does **not** create `created_at`/`updated_at` columns for either table.

| Table | In migration | In DB | In models (TimestampMixin) |
|-------|-------------|-------|---------------------------|
| camera_sources.created_at | missing | present | present |
| camera_sources.updated_at | missing | present | present |
| cameras.created_at | missing | present | present |
| cameras.updated_at | missing | present | present |

**Patch required** (before apply): add `created_at`/`updated_at` columns with `NOW()` default + `NOT NULL` to both `CREATE TABLE` statements, matching `TimestampMixin`.

### p41scene001 (Satellite scene persistence)

Migration includes `created_at`/`updated_at` (lines 70-71). Matches DB schema. No code patch needed before apply.

### alembic_version = p27alert001; heads: p40camera001, p41scene001

Two independent heads. **Do not auto-merge.** Operator must:
1. Patch `p40camera001` to add `created_at`/`updated_at`.
2. Apply migrations manually via `alembic upgrade p40camera001 p41scene001` (or merge heads then upgrade).
3. Never stamp without applying.

---

## 2. Nginx Compose CWD (mount path)

File: `docker-compose.local-prod.yml:91`. The mount `./infrastructure/nginx.local.conf` resolves relative to **CWD**, not compose dir.

**Operator action:** run compose from correct directory:
```bash
cd /home/null/التنزيلات/عباد
docker compose -p newsintel --env-file .env.production.local \
  -f docker-compose.yml -f docker-compose.local-prod.yml up -d nginx
```

---

## 3. Ollama Model

Current: `OLLAMA_MODEL=qwen2.5:7b` — **cannot load** on host memory (2.3 GiB available, model needs 2.3–3.0 GiB).

**Recommended operator action:** switch `OLLAMA_MODEL` to `llama3.2:3b` in `.env.production.local` (verified loadable; produces English/Arabic output).

---

## 4. External API Keys

All empty: `NEWSAPI_KEY`, `X_BEARER_TOKEN`, `REDDIT_CLIENT_ID/SECRET`, `YOUTUBE_API_KEY`, `META_ACCESS_TOKEN`, `TELEGRAM_BOT_TOKEN`, `TIKTOK_ACCESS_TOKEN`, `OPENAI_API_KEY`.

Operator must populate `.env.production.local` to enable live collection.

---

## 5. pgvector Extension

`CREATE EXTENSION vector` not executed (constraint in PART36/37). Semantic search remains keyword-entity mode.

---

## 6. Frontend Rebuild

All 5 Phase E pages exist in source but not in running image.

**Operator actions:**
1. Rebuild frontend image from source (see IMAGE BUILD report).
2. Fix `search/page.tsx` i18n/scopes — already applied in source (Task 2).

---

## 7. Backend Search Phase F

**Applied in source:** `backend/app/api/v1/ai.py` rewritten with Phase F code + status shadowing fix. Container must be rebuilt from source for runtime fix.

---

## Constraints Honored

- No migrations applied by agent
- No `CREATE EXTENSION vector`
- No `.env` changes
- No service restarts
