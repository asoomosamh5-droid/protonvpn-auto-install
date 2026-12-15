# ABBAD INTEL Part 36 — Ollama & AI Live Integration Report

**Version:** 1.0  
**Date:** 2026-12-11  
**Phase:** PART 36 — Production Readiness  
**Scope:** Ollama connectivity from backend container, model availability, AI endpoint testing

---

## 1. Backend Environment (verified in container)

| Variable | Value |
|----------|-------|
| `OLLAMA_ENABLED` | `true` |
| `OLLAMA_BASE_URL` | `http://host.docker.internal:11435` |
| `OLLAMA_MODEL` | `qwen2.5:7b` |
| `AI_PROVIDER` | `auto` |

## 2. Ollama Connectivity

Reachable from backend container at `host.docker.internal:11435`:

```bash
docker exec newsintel_backend python3 -c "import urllib.request, json; print(json.load(urllib.request.urlopen('http://host.docker.internal:11435/api/tags', timeout=10)))"
```

Models available on host Ollama:
- `qwen2.5:7b` (configured)
- `llama3:latest`
- `llama3.2:1b`
- `llama3.2:3b`

## 3. Model Load Test (actual generation via `/api/chat`)

| Model | Load Test | Memory Required | Available | Result |
|-------|-----------|-----------------|-----------|--------|
| `qwen2.5:7b` | FAIL | 2.3 GiB | 2.3 GiB | **Cannot load** |
| `llama3:latest` | FAIL | 2.5 GiB | 2.3 GiB | **Cannot load** |
| `llama3.2:1b` | **OK** | < 1.5 GiB | 2.3 GiB | Loads successfully |
| `llama3.2:3b` | **OK** | < 2.3 GiB | 2.3 GiB | Loads successfully |

**Critical finding:** Configured model `qwen2.5:7b` cannot load (insufficient host memory). Only `llama3.2:1b` and `llama3.2:3b` are usable.

## 4. AI Endpoint Testing (with admin auth `john123`)

| Endpoint | Status | Notes |
|----------|--------|-------|
| `GET /api/v1/ai/status` | **OK** | Shows active_provider: ollama, active_model: qwen2.5:7b (but cannot load) |
| `GET /api/v1/ai/stats` | **OK** | Returns stats (entities_total=4, events=1, articles=352) |
| `GET /api/v1/ai/search?q=test&scope=articles` | **OK** | Returns keyword results (no pgvector) |
| `GET /api/v1/ai/search?scope=cameras` | **OK** | Returns empty (no handler branch) |
| `GET /api/v1/ai/search?sort=relevance` | **500** | Phase F params declared but handler broken |
| `POST /api/v1/ai/chat` | **OK** | Returns "insufficient_information" (no DB matches) |
| `POST /api/v1/ai/process` (entity_extraction) | **500** | Internal server error |

## 5. Container Code Bug (Phase F Search)

Running container's `/app/app/api/v1/ai.py` has Phase F extensions (scope `cameras|satellite|locations|correlations`, `sort`, `status`, `min_confidence`, `total` pagination) **BUT** has a bug at line 359:

```python
status = await ai_status()  # shadows query param `status`
```

Then `status` (a dict) is used in SQL where clause: `NewsArticle.verification_status == status` → 500.

Source file on disk (`/home/null/التنزيلات/عباد/backend/app/api/v1/ai.py`) does NOT have Phase F code — it's the old version. Phase F was edited in container only, not synced to source.

## 6. Gaps / Next Steps

| Gap | Severity | Next Step |
|-----|----------|-----------|
| Configured model `qwen2.5:7b` cannot load | Critical | Switch `OLLAMA_MODEL` to `llama3.2:3b` or `llama3.2:1b` in `.env.production.local` |
| Phase F search code only in container, not source | High | Write Phase F code to source ai.py; fix `status` shadowing bug |
| `/ai/search` sort/status/min_confidence 500 | High | Fix handler after syncing source |
| `/ai/process` 500 | Medium | Investigate job processing logic |
| Source/backend version drift | High | Ensure container built from source after fix |

## 7. Constraints Honored

- No migrations applied
- No `CREATE EXTENSION vector`
- No auth bypass
- No user/password changes
- No service restarts (tests via exec)
