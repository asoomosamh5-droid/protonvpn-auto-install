# ABBAD INTEL — Remaining Operator Actions

**Date:** 2026-12-11  
**Prepared for:** Operator

This document lists all items that MUST be completed by the operator before full live verification can pass.

---

## 1. Apply Pending Migrations

Two Alembic heads exist and are NOT applied. They require explicit operator approval (do not auto-merge or stamp).

**Commands (to run manually):**

```bash
# Inspect heads
docker exec newsintel_backend alembic heads

# Apply camera migration (head: p40camera001)
docker exec newsintel_backend alembic upgrade head -- -x 2>/dev/null || docker exec newsintel_backend alembic upgrade p40camera001

# Apply satellite migration (head: p41scene001)
docker exec newsintel_backend alembic upgrade p41scene001
```

**Files:**
- `backend/alembic/versions/p40camera001_camera_persistence.py` (cameras)
- `backend/alembic/versions/p41scene001_satellite_persistence.py` (satellite scenes)

**Note:** heads branch from different parents (p40 from p7idx001, p41 after p27alert001). They do NOT merge automatically.

**After applying:**
- `camera_sources` and `cameras` tables will get rows (currently 0)
- `satellite_scenes` will get rows (currently 0)
- Frontend cameras/satellite pages will show real data

---

## 2. Complete Bootstrap Admin Password Change

User `john123` (bootstrap admin) has `must_change_password=true`. The AppShell redirects to `/change-password` when this is true.

**Action:** Log in with the current (unknown to us) password, or reset via API, to set a new password. Then normal login works.

**Alternative:** Use existing admin credentials from operator records.

---

## 3. Fix Nginx Mount Typo

File: `docker-compose.local-prod.yml` line 91

**Issue:** volume mount path typo (likely a missing slash or wrong path). Inspect:

```bash
sed -n '85,95p' docker-compose.local-prod.yml
```

**Fix:** Correct the volume source path to match actual host directory.

---

## 4. Provide External Provider API Keys

Required env vars (see `backend/.env` template):

| Provider | Env Var | Status |
|----------|---------|--------|
| NewsAPI | `NEWSAPI_KEY` | Missing |
| X | `X_BEARER_TOKEN` | Missing |
| Reddit | `REDDIT_CLIENT_ID`, `REDDIT_CLIENT_SECRET` | Missing |
| YouTube | `YOUTUBE_API_KEY` | Missing |
| Meta | `META_ACCESS_TOKEN` (or similar) | Missing |
| Telegram | `TELEGRAM_BOT_TOKEN` | Missing |
| TikTok | `TIKTOK_API_KEY` | Missing |

**Action:** Provide values or confirm which are intentionally disabled.

---

## 5. Verify Ollama (for Phase G AI)

- Install/point Ollama at the container (or external host)
- Set env var (e.g., `OLLAMA_BASE_URL` / `OLLAMA_MODEL`)
- Verify model responds: `curl http://localhost:11434/api/tags`

**Without this:** AI features (summarization, translation, entity extraction, chat, semantic search) cannot run live. Backend code is complete; live verification blocked.

---

## 6. Enable pgvector (for semantic search)

For `/ai/search` semantic mode and embeddings-based entity resolution:

```sql
-- in DB container
docker exec newsintel_db psql -U newsintel -c "CREATE EXTENSION IF NOT EXISTS vector;"
```

Or via Alembic migration if available. Without this, search stays keyword mode.

---

## 7. Re-run Full QA After Unblocking

Once all above are done:

```bash
# Backend
docker exec -w /app newsintel_backend bash -c "PYTHONPATH=/app python -m pytest /app/tests/ -q"

# Frontend
cd frontend
npx tsc --noEmit
npm test
npm run build

# Authenticated API verification (with valid token)
# - Login
# - curl correlation endpoints with Bearer token
# - Verify /cameras and /satellites show real data
# - Verify /events/{id} detail with related records
# - Verify /correlation/events/{id}/correlations returns persisted links
# - Verify alert rules list (should be empty unless created with authorization)
```

---

## Summary of Operator-Gated Items

| # | Item | Blocks | 
|---|------|--------|
| 1 | Migrations p40camera001, p41scene001 | Camera/Satellite live data, camera/satellite tests, UI data |
| 2 | Admin password change | All authenticated QA (login, API with session) |
| 3 | Nginx fix | Edge deployment access |
| 4 | Provider keys | Live external news collection (X, Reddit, YouTube, Meta, Telegram, TikTok, NewsAPI) |
| 5 | Ollama | Phase G AI features (summarization, translation, chat, semantic search) |
| 6 | pgvector | Semantic search in Phase F |

**Items NOT requiring operator:** All code implementation, tests, frontend build, compliance matrix updates (done).

---

## What Is Already Complete (No Operator Action Needed)

- Event Correlation (Batch 8): matcher, service, API, auth, review endpoints — all implemented and tested (109/109 backend tests pass)
- GDELT 429 backoff: implemented
- Phase E pages: events, cameras, satellite, correlations, search — created and built (34 routes)
- Phase F search endpoint: implemented (keyword mode)
- Phase G AI service layer: implemented (endpoints/jobs); live run blocked by Ollama
- Phase G alerts: implemented (rules CRUD, evaluation, notifications, audit); advanced features not implemented
- Phase H security hardening: implemented (SSRF, SQLi prevention, XSS protection, auth/RBAC audit, correlation auth exemption removed)
- Compliance matrix updated to v2.2
- Final deliverables written:
  - `docs/ABBAD-INTEL-CONTINUATION-EXECUTION-REPORT.md`
  - `docs/ABBAD-INTEL-PHASE-E-COMPLETION-REPORT.md`
  - `docs/ABBAD-INTEL-PHASE-F-COMPLETION-REPORT.md`
  - `docs/ABBAD-INTEL-PHASE-G-COMPLETION-REPORT.md`
  - `docs/ABBAD-INTEL-PHASE-H-COMPLETION-REPORT.md`
  - `docs/ABBAD-INTEL-FINAL-END-TO-END-TEST-REPORT.md`
