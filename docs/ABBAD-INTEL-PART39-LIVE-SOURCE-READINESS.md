# ABBAD INTEL — PART39: Live Source Readiness

## Project: `/home/null/التنزيلات/ebugAd/`

## Objective
Assess readiness to run live JSON source ingestion against external providers, and document what remains blocked pending operator action / external credentials.

---

## 1. External provider status

| Provider | API keys configured | Live test possible | Notes |
|----------|-------------------|-------------------|-------|
| GDELT | ❌ Empty | ❌ Blocked | External call requires key; live verification blocked |
| NewsAPI | ❌ Empty | ❌ Blocked | |
| RSS | ✅ No key needed | ⚠️ Untested | No live RSS source configured |
| Reddit | ❌ Empty | ❌ Blocked | |
| Telegram | ❌ Empty | ❌ Blocked | |
| TikTok/X/YouTube | ❌ Empty | ❌ Blocked | |
| JSON (Universal Connector) | N/A | ❌ No URL configured | No JSON provider endpoint registered |

All `EXTERNAL_API_KEY*` / provider-key env vars empty per `.env.production.local` (no secrets printed/checked). **Live provider verification is BLOCKED** — requires operator to populate keys and URLs.

---

## 2. What works offline (validated by PART39 E2E)

- `_FakePage` synthetic feeds for news/camera/satellite/geolocation — full fetch → normalize → persist path verified against live container DB.
- SSRF guards effective against localhost/private/link-local/cloud-metadata targets.
- `collect_all_active` honors per-source `collect_interval_seconds`; `type="json"` sources auto-included (they are `NewsSource` rows).
- Search scopes `cameras`/`satellite`/`locations`/`correlations` wired into `intelligent_search` pattern (`ai.py:346`).

---

## 3. Constraints blocking live readiness

| Blocker | Detail |
|---------|--------|
| No API keys/URLs | `.env.production.local` provider keys all empty; printing/setting them prohibited |
| Nginx CWD mount | `docker-compose.local-prod.yml:91` resolves `./infrastructure/nginx.local.conf` relative to CWD; must run compose from `/home/null/التنزيلات/عباد/` |
| Container image drift | Built image (PART37) lacks `json.py`/PART38 additions; source shadowed via `PYTHONPATH` for tests; production path requires image rebuild (operator action, blocked PART38) |
| pgvector not installed | Semantic search unavailable — keyword/entity fallback only |
| Ollama model | Prod `qwen2.5:7b` doesn't fit RAM (~2.3 GiB available vs ~3+ GiB required); switch to `llama3.2:3b` blocked without approval |

---

## 4. Verdict

**Live source readiness: ⚪ NOT_IMPLEMENTED** (awaits operator credentials/URLs and image rebuild) — offline E2E path fully validated; no external provider can be tested without keys.
