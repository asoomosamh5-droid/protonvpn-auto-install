# ABBAD INTEL — PART38: Operator Actions Required

## Project: `/home/null/التنزيلات/عباد/`

## ⚠️ IMPORTANT — READ FIRST

This document lists **only actions that require production/operator intervention**. These are the actions that cannot be completed from source-side development and require your (or a DBA's) involvement.

---

## 1. Docker Compose: Run from Correct Directory

**Problem observed** (PART37, PART38): `docker-compose.local-prod.yml:91` mounts `./infrastructure/nginx.local.conf` which resolves relative to the current working directory, NOT the compose file location.

**Action**:
```bash
# From project root (correct CWD):
cd /home/null/التنزيلات/عباد
docker compose -f docker-compose.local-prod.yml up -d
```

**Alternative fixes** (require approval before changing):
1. Add `-f` flag paths relative to project root.
2. Change mount to absolute path (not recommended for deployment portability).

---

## 2. Rebuild Docker Images from Updated Source

The running containers still use the OLD image (before PART37/PART38 source fixes). Source code is ahead of the deployed image.

**Action**:
```bash
cd /home/null/التنزيلات/عباد
docker compose -f docker-compose.local-prod.yml build backend frontend
docker compose -f docker-compose.local-prod.yml up -d backend frontend
docker compose -f docker-compose.local-prod.yml ps
```

**Expected effect**:
- Backend: `/search` scope fix live (status shadowing, cameras/satellite scopes), `/json-sources` API live.
- Frontend: search scopes (cameras/satellite/locations/correlations) live, i18n complete.

---

## 3. Switch Ollama Model (Memory-Limited Machine)

**Issue**: `OLLAMA_MODEL=qwen2.5:7b` requires ~3+ GiB; machine has ~2.3 GiB available. Loadable: `llama3.2:1b`, `llama3.2:3b`.

**Action options**:
| Option | Memory | Quality | Notes |
|--------|--------|---------|-------|
| `llama3.2:3b` (2.0 GB) | Fits | Good (multilingual) | Recommended |
| `llama3.2:1b` (1.3 GB) | Fits comfortably | Basic | Low-memory alternative |
| `qwen2.5:7b` (4.7 GB) | Does NOT fit | Best | Keep current if more RAM |

**To change**:
```bash
# In .env.production.local:
OLLAMA_MODEL=llama3.2:3b

# Then recreate backend:
docker compose -f docker-compose.local-prod.yml up -d backend
```

**Before changing**: pull the model: `ollama pull llama3.2:3b` (or ensure model exists).

---

## 4. Fix & Apply `p40camera001` Migration (Camera Timestamps)

**Issue**: `p40camera001_camera_persistence.py` creates `cameras` table WITHOUT `created_at` / `updated_at` columns required by `TimestampMixin` (`Camera` model). If applied as-is, ORM inserts would fail.

**Options** (both require operator/DBA review):
- **Option A (recommended)**: Edit the migration to add:
  ```sql
  created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW()
  ```
  to the `cameras` CREATE TABLE statement.
- **Option B**: Leave migration as-is, create a new corrective migration after applying.

**Then**:
```bash
cd /home/null/التنزيلات/عباد/backend
alembic upgrade p40camera001  # or: alembic upgrade head (after merge decision)
```

---

## 5. Resolve Alembic Split Heads (Merge Decision)

**State** (read-only, confirmed PART38):
```
$ alembic heads
p40camera001 (head)
p41scene001 (head)
$ alembic current
p27alert001
```

Two independent heads exist:
- `p40camera001` ← `p7idx001`
- `p41scene001` ← `p27alert001`

**Action required**: Choose and approve one:
- Create a merge migration (`alembic merge p40camera001 p41scene001`) — then `alembic upgrade head`.
- Or apply each line separately.

⚠️ **Never** edit `alembic_version` directly or run raw DDL. All steps must be approved.

---

## 6. Populate External API Keys in `.env.production.local`

All external service API keys are currently empty. Live provider ingestion is BLOCKED until keys are provisioned.

Keys to populate (from existing `.env.production.local` template structure):
- NewsAPI (API key)
- Reddit (client credentials)
- Telegram (bot token / session)
- TikTok, X (Twitter), YouTube, Meta (Facebook/Instagram)
- Optional: additional JSON sources for the new Universal JSON connector

**To enable JSON sources**:
1. Populate credentials where needed.
2. Use admin API: `POST /json-sources` (requires `json-sources:mutate` permission).
3. Test connectivity: `POST /json-sources/{id}/test`.

**Secret handling rule**: never share API keys or tokens in chat/tickets/logs. Rotate if leaked.

---

## 7. pgvector Election (Semantic Search — Optional)

- pgvector extension NOT installed (PostgreSQL 16.16).
- Semantic search will be unavailable; keyword-entity search is the fallback.
- **Optional action** (requires DB approval): install `pgvector` extension, add `vector` columns/migrations. This part requires a dedicated plan.

---

## 8. Set Source/Status Health on JSON Sources

After populating JSON sources:
```bash
# Health check each source:
curl -X POST http://localhost:8000/api/v1/json-sources/{id}/test \
  -H "Authorization: Bearer YOUR_ADMIN_TOKEN"
```

Monitor:
- SSRF validation must pass (no private IPs unless `ALLOW_PRIVATE_FEED_URLS=true`).
- Field mappings must resolve; preview via `POST /json-sources/{id}/preview` first.

---

## 9. Order of Operations (Suggested)

| Step | Action | Risk |
|------|--------|------|
| 1 | Fix `p40camera001` migration file (timestamps) | Low — source edit |
| 2 | Merge Alembic heads + approve upgrade | Medium — DB |
| 3 | Rebuild backend + frontend images | Low |
| 4 | Run compose from correct CWD | Low |
| 5 | Pull `llama3.2:3b` and switch `OLLAMA_MODEL` | Low |
| 6 | Populate external API keys | Medium — credentials |
| 7 | Configure JSON sources via admin API | Low |
| 8 | Install pgvector (optional, separate plan) | Medium — DB extension |

---

## 10. Verification After Operator Actions

```bash
# Health
curl http://localhost:8000/health

# Cameras API (empty until migration applied + JSON sources configured)
curl "http://localhost:8000/api/v1/cameras?limit=5"

# Search (all scopes should respond without 500)
curl "http://localhost:8000/api/v1/ai/search?q=test&scope=articles"
curl "http://localhost:8000/api/v1/ai/search?q=test&scope=cameras"
curl "http://localhost:8000/api/v1/ai/search?q=test&scope=satellite"

# JSON sources (requires admin token)
curl http://localhost:8000/api/v1/json-sources -H "Authorization: Bearer TOKEN"
```

---

*No operator actions were performed by the PART38 agent. All listed items require production access and explicit approval.*