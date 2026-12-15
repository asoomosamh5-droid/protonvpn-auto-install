# ABBAD-INTEL PART62 — Activation Sequence

## 1. Overview

**Read-only preparation document.** Specifies exact implementation sequences for activating providers identified in PART61 P0. All sequences are described; none are executed. Each sequence specifies: file, variable, intended change, operator-provided input, affected container, restart/recreation requirement, verification test, rollback procedure, and expected user-visible result.

**Precedence:** Sequences are designed one at a time, in dependency order. Later sequences reference earlier ones where they build. P0-8 (ENABLE_NOMINATIM) is **blocked** pending code change (see Discrepancy D-3 in P0 Validation deliverable) and is not included.

---

## 2. Activation Sequences (Per Provider, One at a Time)

### Sequence A — NewsAPI

| Step | Detail |
|---|---|
| **1. Obtain credential** | Operator registers at https://newsapi.org/register → receives `NEWSAPI_KEY`. |
| **2. Set environment** | Add `NEWSAPI_KEY=<key>` to `.env.production.local` (on deployment host). |
| **3. Verify** | `grep -E "^NEWSAPI_KEY=" /home/null/التنزيلات/عباد/.env.production.local` → non-empty. |
| **4. Recreate container** | `docker compose -f docker-compose.local.yml up -d --force-recreate backend` |
| **5. Activation verification** | - `docker exec newsintel_backend python3 -c "from app.core.config import settings; print('configured:', bool(settings.newsapi_key))"` → `True`<br>- `curl http://localhost:8000/api/v1/sources` (or health endpoint) → newsapi source listed and `configured=true`<br>- New articles appear in `news_articles` with source `newsapi` after scheduler cycle (~15 min if `collect_interval_seconds=900` or configured interval). |
| **Rollback** | Remove `NEWSAPI_KEY=` line from `.env.production.local` → `docker compose up -d --force-recreate backend` → scheduler resumes with key absent (jobs fail with `ConnectorNotConfiguredError`, preserving status quo). |
| **Expected result** | NewsAPI source becomes active; articles from selected country/category/language appear in `news_articles`; previously broken jobs succeed; `33 failed jobs/24h` from NewsAPI source → 0 after first successful cycle. |

---

### Sequence B — X (Twitter)

| Step | Detail |
|---|---|
| **1. Obtain credential** | Operator creates X Developer account/Project → App (Basic tier) → generates `bearer_token`. **Operator must confirm current X API v2 tier includes `GET /2/tweets/search/recent` read access.** |
| **2. Set environment** | Add `X_BEARER_TOKEN=<token>` to `.env.production.local`. |
| **3. Verify** | `grep -E "^X_BEARER_TOKEN=" /home/null/التنزيلات/عباد/.env.production.local` → non-empty. |
| **4. Set source config** | Ensure `news_sources` DB row for `x` has config `{"query": "..."}` (e.g., `{"query": "news"}`) — connector requires it (line 24-26 of `x.py`). If missing, first collection will raise `ValueError`. |
| **5. Recreate container** | `docker compose -f docker-compose.local.yml up -d --force-recreate backend` |
| **6. Activation verification** | - `health_check()` → `GET /2/tweets/search/recent?query=news&max_results=10` → HTTP 200 (if on tier that allows reads).<br>- Logs free of `X_BEARER_TOKEN is not configured`.<br>- Social posts with `platform=x` appear in DB after scheduler cycle. |
| **Rollback** | Remove `X_BEARER_TOKEN=` from `.env.production.local` → recreate → scheduler jobs fail with `ConnectorNotConfiguredError`; any `x` source posts remain in DB as historical (not deleted). |
| **Expected result** | X source becomes active; recent tweets matching query ingested into `news_articles`; operator confirms data quality vs. platform's read-access limits. |

---

### Sequence C — YouTube

| Step | Detail |
|---|---|
| **1. Obtain credential** | Operator creates Google Cloud project → enables **YouTube Data API v3** → creates API key (`YOUTUBE_API_KEY`). **Verify quota:** default 10,000 units/day; `search.list` = 100 units per call. With scheduler at 900s (15 min) and `maxResults=25` → 96 calls/day × 100 = 9,600 units ≈ quota. **Consider tuning `COLLECT_INTERVAL_SECONDS` or `maxResults`.** |
| **2. Set environment** | Add `YOUTUBE_API_KEY=<key>` to `.env.production.local`. |
| **3. Verify** | `grep -E "^YOUTUBE_API_KEY=" /home/null/التنزيلات/عباد/.env.production.local` → non-empty. |
| **3. Set source config** | Ensure `news_sources` row for `youtube` has `{"query": "..."}` or `{"channel_id": "..."}` (connector requires at least one). |
| **4. Recreate container** | `docker compose -f docker-compose.local.yml up -d --force-recreate backend` |
| **5. Activation verification** | - `health_check()` → `GET /youtube/v3/search?part=snippet&q=news&maxResults=1` → 200.<br>- Logs free of `YOUTUBE_API_KEY is not configured`.<br>- New videos with `platform=youtube` appear in `news_articles` after scheduler cycle. |
| **Rollback** | Remove `YOUTUBE_API_KEY=` from `.env.production.local` → recreate → scheduler jobs fail; `youtube` source posts remain as historical. |
| **Expected result** | YouTube source becomes active; videos matching query ingested; operator monitors quota usage in GCP console. |

---

### Sequence D — Reddit

| Step | Detail |
|---|---|
| **1. Obtain credentials** | Operator creates Reddit app: https://www.reddit.com/prefs/apps → "script" type → records `client_id` and `client_secret`. **Operator must check whether app requires Responsible Builder Policy approval** (new apps may; existing apps may be grandfathered). |
| **2. Set environment** | Add `REDDIT_CLIENT_ID=<id>` and `REDDIT_CLIENT_SECRET=<secret>` to `.env.production.local`. Also verify `reddit_user_agent` in `config.py:50` is acceptable (default `newsintel-pro/0.1.0` fine). |
| **3. Verify** | Both vars present non-empty via `grep`. |
| **3. Set source config** | Ensure `news_sources` row for `reddit` has `{"subreddit": "..."}` OR `{"query": "..."}` (at least one). Default source may need addition. |
| **4. Recreate container** | `docker compose -f docker-compose.local.yml up -d --force-recreate backend` |
| **5. Activation verification** | - `health_check()` → token exchange 200 + `GET /r/news/new?limit=1` → 200.<br>- Logs free of `REDDIT_CLIENT_ID/SECRET not configured`.<br>- Posts from selected subreddit/ query appear in `news_articles` with `platform=reddit`. |
| **Rollback** | Remove both vars from `.env.production.local` → recreate → scheduler fails with credential error; posts remain as historical. |
| **Expected result** | Reddit source becomes active; new posts ingested; operator monitors for rate-limit (60 req/min) and app approval status. |

---

### Sequence E — Telegram

| Step | Detail |
|---|---|
| **1. Obtain credential** | Operator starts Telegram → messages @BotFather → `/newbot` → receives `token` (`TELEGRAM_BOT_TOKEN`). **Add bot as admin to each target public channel.** |
| **2. Set environment** | Add `TELEGRAM_BOT_TOKEN=<token>` to `.env.production.local`. |
| **3. Verify** | `grep -E "^TELEGRAM_BOT_TOKEN=" /home/null/التنزيلات/عباد/.env.production.local` → non-empty. |
| **3. Recreate container** | `docker compose -f docker-compose.local.yml up -d --force-recreate backend` |
| **4. Activation verification** | - `health_check()` → `GET /bot{token}/getMe` → 200 + `ok=true`.<br>- `getUpdates` returns results if bot is in any chat; check that target channel posts appear.<br>- Logs free of `TELEGRAM_BOT_TOKEN is not configured`. |
| **Rollback** | Remove token → recreate → scheduler fails; channel posts remain as historical. |
| **Expected result** | Channel posts (metadata only, no media download) stored in `news_articles` with `platform=telegram`; operator confirms channel membership and `getUpdates` results. |

---

### Sequence F — OpenAI

| Step | Detail |
|---|---|
| **1. Obtain credential** | Operator registers at https://platform.openai.com → adds billing method → creates API key (`OPENAI_API_KEY`). **Set hard spend limit in dashboard** to avoid unexpected charges. |
| **2. Set environment** | Add `OPENAI_API_KEY=<key>` to `.env.production.local`. |
| **3. Decide AI provider** | Two options: <br>**(a)** `OPENAI_API_KEY` only → in `config.py`, `AI_PROVIDER=openai` (recommended to avoid Ollama timeout tax). <br>**(b)** Keep `AI_PROVIDER=auto` → auto will timeout on Ollama (unreachable) then try OpenAI. |
| **4. Set supporting vars (optional)** | `OPENAI_MODEL` (default `gpt-4o-mini`), `OPENAI_BASE_URL` (default `https://api.openai.com/v1`), `AI_MAX_TOKENS=2000`, `AI_TIMEOUT_SECONDS=60`, `AI_JOB_BATCH_SIZE=5`, `AI_WORKER_CONCURRENCY=1`, `AI_MAX_ATTEMPTS=3`. |
| **5. Verify** | `grep -E "^OPENAI_API_KEY=" /home/null/التنزيلات/عباد/.env.production.local` → non-empty. |
| **6. Recreate container** | `docker compose -f docker-compose.local.yml up -d --force-recreate backend` |
| **7. Activation verification** | - `python3 -c "from app.core.config import settings; print('OPENAI_KEY:', bool(settings.openai_api_key)); print('AI_PROVIDER:', settings.ai_provider); print('OLLAMA_ENABLED:', settings.ollama_enabled)"` → shows key truthiness.<br>- `health_check()` → `GET /v1/models` → 200.<br>- One manual AI summary job completes; output visible in `/api/v1/ai/*` endpoints.<br>- OpenAI dashboard shows 1 usage record matching expectations. |
| **Rollback** | Remove `OPENAI_API_KEY=` → `AI_PROVIDER=auto` → recreate → ProviderNotConfiguredError on all AI jobs; job failures logged. |
| **Expected result** | AI jobs produce summarized output via OpenAI; `AI_PROVIDER=openai` ensures no Ollama timeout overhead; operator can track spend in dashboard. |

---

### Sequence G — GDELT interval tuning

| Step | Detail |
|---|---|
| **1. Set interval** | Add `COLLECT_INTERVAL_SECONDS=1800` to `.env.production.local` (30 min). Can set higher (e.g., `3600` for 1 hour). |
| **2. Verify** | `grep -E "^COLLECT_INTERVAL_SECONDS=" /home/null/التنزيلات/عباد/.env.production.local` → `COLLECT_INTERVAL_SECONDS=1800`. |
| **3. Recreate container** | `docker compose -f docker-compose.local.yml up -d --force-recreate backend` |
| **4. Activation verification** | - After first scheduler cycle with 1800s interval: GDELT 429 retries disappear from logs (`logger.warning "GDELT 429..."` no longer appears).<br>- `failed jobs / 24h` count for GDELT source → 0.<br>- GDELT articles remain in DB from previous cycles (historical preserved). |
| **Rollback** | Remove or change `COLLECT_INTERVAL_SECONDS` → recreate → 429 errors may return (interval too short). |
| **Expected result** | GDELT collection runs without 429 rate-limit failures; scheduler trades 15-min for 30-min freshness; operator can further increase interval if stability > freshness. |

---

## 3. Sequence Order & Dependencies

| Priority | Sequence | Dependent On | Blocks / Is Blocked By |
|---|---|---|---|
| 1 | **GDELT interval (G)** | None | All others benefit from stable scheduler cadence |
| 2 | **NewsAPI (A)** | G (scheduler same interval applies; but NewsAPI independent) | None |
| 3 | **X (B)** | None | None |
| 4 | **YouTube (C)** | None | None |
| 5 | **Reddit (D)** | None | None |
| 6 | **Telegram (E)** | None | None |
| 7 | **OpenAI (F)** | None (but see Ollama interaction) | Do not activate until D-1 Ollama network fix (Sequence H) if using auto |

**Optimal order:** G → A → B → C → D → E → F (respects cost/approval order: free first, then paid).

---

## 4. Blocked / Requires Further Action Sequences

### Sequence H — Ollama Network Fix + Activation
| Step | Detail |
|---|---|
| **1. Fix Compose** | Edit `docker-compose.local.yml` → add to `backend:` service: `extra_hosts: ["host.docker.internal:host-gateway"]` (Linux Docker Desktop only; Windows/Mac use `host.docker.internal` natively). |
| **2. Verify from backend** | `docker exec newsintel_backend python3 -c "import httpx; print(httpx.get('http://host.docker.internal:11434/api/tags').status_code)"` → 200. |
| **3. Pull model** | On host machine: `ollama pull llama3` (or configured `ollama_model`). |
| **4. Set env** | Ensure `OLLAMA_ENABLED=true` in `.env.production.local` (already true) + `OLLAMA_BASE_URL=http://host.docker.internal:11434`. |
| **5. Recreate** | `docker compose -f docker-compose.local.yml up -d --force-recreate backend` |
| **6. Verify** | - `health_check()` → `GET /api/tags` → 200 + model list includes `llama3`.<br>- `get_provider()` under `AI_PROVIDER=auto` → returns `OllamaProvider` (not None). |
| **7. Activate** | Proceed to OpenAI Sequence F **with** `AI_PROVIDER=auto` now functional; auto-router uses Ollama first (free, local), then OpenAI fallback. |
| **Rollback** | Remove `extra_hosts` from Compose → revert `OLLAMA_ENABLED=false` → recreate. |

**Sequence H is REQUIRED before Sequence F if using `AI_PROVIDER=auto`.**

### Sequence I — Nominatim Enable (Code Change Needed)
| Step | Detail |
|---|---|
| **1. Code change** | Add to `backend/app/core/config.py` (Settings class): <br>`enable_nominatim: bool = False` <br>`nominatim_base_url: str = "https://nominatim.openstreetmap.org"` <br>`nominatim_user_agent: str = "ABBAD-INTEL/0.1"` |
| **2. Rebuild image** | `docker build -t newsintel-backend:oa06-candidate-20261213-part58-new .` (or new tag). |
| **3. Update Compose** | `image: newsintel-backend:oa06-candidate-20261213-part58-new` in `docker-compose.local.yml`. |
| **4. Set env** | Add `ENABLE_NOMINATIM=true` to `.env.production.local`. |
| **5. Recreate** | `docker compose up -d --force-recreate backend`. |
| **6. Verify** | - `NominatimProvider.configured` → `True`.<br>- One test `geocode("Beirut, Lebanon")` → resolves. |
| **7. Activate** | Nominatim source appears in `geo/*` endpoints; gazetteer fallback on 429 works. |
| **Rollback** | Remove `ENABLE_NOMINATIM` → revert `config.py` to original → rebuild/recreate. |

**Sequence I requires source code change** — not a config-only P0 action. PART62 documents it but does not execute it. Must be separately authorized.
