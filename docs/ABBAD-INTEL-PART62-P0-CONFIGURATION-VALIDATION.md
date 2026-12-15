# ABBAD-INTEL PART62 — P0 Configuration Validation

## 1. Scope & Authorization

**PART62 is READ-ONLY.** This document validates the 8 proposed P0 environment changes from PART61 against the current codebase (`backend/app/core/config.py:44-71`), container runtime (`.env.production.local` mounted to `newsintel_backend`), and Compose topology (`docker-compose.local.yml:17-25`). No configuration was modified.

---

## 2. The Eight Proposed P0 Changes (from PART61 Roadmap §2)

| # | Variable | Provider | Proposed Action |
|---|----------|----------|-----------------|
| P0-1 | `NEWSAPI_KEY` | NewsAPI | Set in `.env.production.local` |
| P0-2 | `collect_interval_seconds` | GDELT | Change 900 → 1800+ (was "env var / DB config" — PART61 ambiguity) |
| P0-3 | `X_BEARER_TOKEN` | X | Set in `.env.production.local` |
| P0-4 | `TELEGRAM_BOT_TOKEN` | Telegram | Set in `.env.production.local` |
| P0-5 | `REDDIT_CLIENT_ID` + `REDDIT_CLIENT_SECRET` | Reddit | Set in `.env.production.local` |
| P0-6 | `YOUTUBE_API_KEY` | YouTube | Set in `.env.production.local` |
| P0-7 | `OPENAI_API_KEY` | OpenAI | Set in `.env.production.local` |
| P0-8 | `ENABLE_NOMINATIM` | Nominatim | Set `=true` in env |

---

## 3. Verified Current State (runtime checkpoint)

Evidence: `docker-compose.local.yml:17-19` — `env_file: [.env.production.local]` on `newsintel_backend`; `environment:` overrides for `POSTGRES_HOST`, `REDIS_HOST`, etc. (no API keys there).

| Var | Location (`.env.production.local`) | Present? | Empty? | config.py field | Type | Default |
|-----|------------------------------------|----------|--------|-----------------|------|---------|
| `NEWSAPI_KEY` | line present | YES (present) | EMPTY | `settings.newsapi_key` (line 45) | `str` | `""` |
| `X_BEARER_TOKEN` | line present | YES | EMPTY | `settings.x_bearer_token` (line 47) | `str` | `""` |
| `REDDIT_CLIENT_ID` | line present | YES | EMPTY | `settings.reddit_client_id` (line 48) | `str` | `""` |
| `REDDIT_CLIENT_SECRET` | line present | YES | EMPTY | `settings.reddit_client_secret` (line 49) | `str` | `""` |
| `YOUTUBE_API_KEY` | line present | YES | EMPTY | `settings.youtube_api_key` (line 51) | `str` | `""` |
| `TELEGRAM_BOT_TOKEN` | line present | YES | EMPTY | `settings.telegram_bot_token` (line 52) | `str` | `""` |
| `OPENAI_API_KEY` | line present | YES | EMPTY | `settings.openai_api_key` (line 55) | `str` | `""` |
| `collect_interval_seconds` | **NOT PRESENT** | NO | N/A | `settings.collect_interval_seconds` (line 71) | `int` | `900` |
| `ENABLE_NOMINATIM` | **NOT PRESENT** | NO | N/A | **does NOT exist in Settings class** (lines 6-71) | N/A | N/A |

**Additional relevant vars present in `.env.production.local`:**
- `GDELT_BASE_URL=https://api.gdeltproject.org/api/v2/doc/doc` (SET — correct default)
- `OLLAMA_ENABLED=true` (SET — CONTRADICTS PART61 which reported `false`)
- `OLLAMA_BASE_URL=http://host.docker.internal:11435` (SET — backend-reachable form)
- `AI_PROVIDER=auto` (SET)

> **DISCREPANCY D-1 (Ollama):** PART61 matrix (§6, and AI audit §2.2) claimed `OLLAMA_ENABLED=false` and "feature disabled." Live runtime evidence in PART62 (`.env.production.local` grep) shows `OLLAMA_ENABLED=true` and `OLLAMA_BASE_URL=http://host.docker.internal:11435`. PART61 was incorrect on this point. Backend-container connectivity test from the running backend: `httpx.ConnectError [Errno -2] Name or service not known` for `host.docker.internal` — meaning Ollama at that address is **NOT reachable** from `newsintel_backend` on the current networks (no host-gateway mapping configured in `docker-compose.local.yml:13-30`). The Ollama provider will therefore fail health checks and return `NOT CONFIGURED`/`unreachable` at runtime regardless of the flag. This must be flagged to the operator; the fix is a Compose `extra_hosts: ["host.docker.internal:host-gateway"]` or equivalent — **a Compose change, not a credential change** (PART62 does not apply it).

> **DISCREPANCY D-2 (collect_interval_seconds):** PART61 roadmap P0-2 says "Tune GDELT `collect_interval_seconds` ... Env var / DB config" — ambiguous. Code evidence: `config.py:71` defines `collect_interval_seconds: int = 900` as a Settings field; the variable is **absent** from `.env.production.local` (default 900 applies). It is an **environment variable** (`COLLECT_INTERVAL_SECONDS`), not a DB value. Changing it requires adding/setting `COLLECT_INTERVAL_SECONDS=1800` in `.env.production.local` and recreating the backend container.

> **DISCREPANCY D-3 (ENABLE_NOMINATIM):** PART61 correctly noted `ENABLE_NOMINATIM` is "NOT IN SETTINGS" (via `getattr(settings, "enable_nominatim", False)`, `providers.py:247`). Setting `ENABLE_NOMINATIM=true` in `.env.production.local` **will work** because Pydantic `BaseSettings` with `extra="ignore"` (`config.py:7`) — wait: with `extra="ignore"`, unknown env vars are **ignored**, so `getattr(settings, "enable_nominatim", False)` would always return `False` unless the field is defined. Since `Settings` has no `enable_nominatim` field, the attribute does not exist on the settings object, and `getattr(..., False)` returns `False` permanently. **Part61's P0-8 will NOT take effect via env alone** — it requires adding `enable_nominatim: bool = False` (and optionally `nominatim_base_url`, `nominatim_user_agent`) to the `Settings` class in `config.py`, which is a **source-code change**. This contradicts PART61's "0 code changes" claim for P0-8. The change is trivial (3 lines) but must be explicitly authorized as a code change, not a config-only change. PART62 flags this and does NOT make the change.

---

## 4. Per-Variable Verification Detail

### P0-1 — `NEWSAPI_KEY`
| Field | Value |
|---|---|
| Component | `backend/app/connectors/newsapi.py` (`NewsAPIConnector`, `_key()` line 15-17) → `GET https://newsapi.org/v2/{top-headlines|everything}` |
| Secret? | **SECRET** — provider API key |
| Currently configured? | No — line present, value empty |
| File | `.env.production.local` → `settings.newsapi_key` (`backend/app/core/config.py:45`) |
| Format / validation | 32-char hex string issued by NewsAPI. Code validates only non-empty: `if not key: raise ConnectorNotConfiguredError` (line 21-22); `health_check()` (lines 64-73) does `GET /v2/top-headlines?pageSize=1` and returns `status == 200`. No format regex. |
| Account / subscription required? | Yes — registration at newsapi.org. Free tier: 100 req/day, results 1 month old, **dev-only** (not for production use — NewsAPI ToS). Production/paid plan required for commercial deploy. |
| Container recreation? | **YES** — `env_file` changes require backend recreation (`docker compose up -d --force-recreate backend`) to re-read env. Frontend unaffected. |
| Service affected | Backend only (collector worker inside backend process) |
| External cost? | Free tier $0; paid from ~$449/mo (Business) if scale needed |
| **Verification (post-activation)** | (1) `GET /api/v1/social/x/status` or sources health shows newsapi configured (via `settings.newsapi_key` truthiness). (2) Container collector logs: no `ConnectorNotConfiguredError: NEWSAPI_KEY is not configured`. (3) Article count grows with source=newsapi. (4) `health_check()` returns 200. |
| **PART62 test status** | **NOT TESTED** — credential absent; no outbound call made. |

### P0-2 — `COLLECT_INTERVAL_SECONDS` (GDELT tuning)
| Field | Value |
|---|---|
| Component | `backend/app/core/config.py:71` → consumed by scheduler (`enable_scheduler`, `collect_interval_seconds`) for **all** source polling, not GDELT alone |
| Secret? | **NON-SECRET** setting (interval in seconds) |
| Currently configured? | NO — absent from `.env.production.local`; default `900` (15 min) applies |
| Format / validation | Integer seconds. Pydantic `int` coercion; no range validation in code. PART61 proposes ≥1800 (30 min). |
| Account / subscription? | **NO** — GDELT DOC 2.0 API is free and keyless (`gdelt.py` line 14; URL from `settings.gdelt_base_url`, line 46 default `https://api.gdeltproject.org/api/v2/doc/doc`, and `.env.production.local` already sets it correctly) |
| Container recreation? | **YES** — env_file change; backend recreate |
| Service affected | Backend (scheduler cadence for **all** connectors — Al Jazeera RSS, GDELT, NewsAPI, etc. poll less frequently; trades freshness for rate-limit headroom) |
| External cost? | $0 (GDELT free) |
| Verification | Collector logs show GDELT 429 retries (`logger.warning "GDELT 429..."`, `gdelt.py:46`) decrease/disappear; job success rate for gdelt source ↑; other sources' freshness still acceptable (≥30-min cadence) |
| PART62 status | **PARTIALLY VERIFIED** — code path verified (`gdelt.py` 5-attempt backoff lines 31-54, dedup/normalize present). **No live GDELT call made in PART62** (read-only; a live call would be a free GET but PART62 defers to avoid quota/log noise). |

### P0-3 — `X_BEARER_TOKEN`
| Field | Value |
|---|---|
| Component | `backend/app/connectors/x.py` (`XConnector._token()` lines 15-17) → `GET https://api.twitter.com/2/tweets/search/recent` (Bearer) |
| Secret? | **SECRET** — OAuth2 bearer token |
| Currently | Line present, EMPTY |
| File/field | `.env.production.local` → `settings.x_bearer_token` (`config.py:47`) |
| Format / validation | Long opaque bearer token (no format check in code; `if not token: raise` line 21-22). `health_check()` (lines 67-78): `GET search/recent?query=news&max_results=10` → 200. |
| Account / subscription | Yes — X Developer account + App (Basic tier). **NOTE:** X API v2 tiers/pricing changed significantly since PART61; Free tier was severely restricted in 2025 (write-only mostly; read endpoints heavily paywalled). Operator must confirm current tier availability — **PART62 does not guarantee the free tier still permits search/recent**. |
| Container recreation | YES |
| Service | Backend |
| Cost? | Free tier may no longer suffice — paid tiers from ~$100/mo (Basic) / $5,000/mo (Pro) historically. **Operator must verify current pricing.** |
| Verification | Connector health 200; logs free of `X_BEARER_TOKEN is not configured`; new `social_posts` rows with `platform=x` |
| PART62 status | **NOT TESTED** — no credential present |

### P0-4 — `TELEGRAM_BOT_TOKEN`
| Field | Value |
|---|---|
| Component | `telegram.py` (`TelegramConnector`) → Bot API `getUpdates` / `getMe` |
| Secret? | **SECRET** |
| Currently | Line present, EMPTY |
| File/field | `.env.production.local` → `settings.telegram_bot_token` (`config.py:52`) |
| Format / validation | `<bot_id>:<35-char hash>` issued by @BotFather; no format regex in code (`if not token: raise`, line 30-31). `health_check()` (lines 83-91): `GET getMe` → 200 + `ok=true`. |
| Account | Yes — Telegram account + create bot via @BotFather (free, minutes). Bot must be **added to channels** it should read — `getUpdates` only returns updates for chats the bot is in (`telegram.py:12-20` docstring: never bypasses private-channel restrictions). |
| Recreation | YES |
| Service | Backend |
| Cost | $0 |
| Verification | `getMe` 200; `getUpdates` returns updates if bot is in any chat; posts with public permalinks stored (`normalize` skips non-public, lines 49-51) |
| PART62 | **NOT TESTED** |

### P0-5 — `REDDIT_CLIENT_ID` + `REDDIT_CLIENT_SECRET`
| Field | Value |
|---|---|
| Component | `reddit.py` (`RedditConnector`) → `POST https://www.reddit.com/api/v1/access_token` (client_credentials) → `oauth.reddit.com/r/{subreddit}/new` or `/search` |
| Secret? | `REDDIT_CLIENT_ID` = semi-secret identifier; `REDDIT_CLIENT_SECRET` = **SECRET** |
| Currently | Both lines present, EMPTY |
| File/field | `.env.production.local` → `settings.reddit_client_id/secret` (`config.py:48-49`); UA from `settings.reddit_user_agent` (line 50, default `newsintel-pro/0.1.0`) — already set, no change needed |
| Format | ID ~14-22 chars; secret ~27+ chars. Code: `if not cid or not secret: raise` (lines 23-24). |
| Account | Yes — reddit.com/prefs/apps → create "script" type app (your own account). Responsible Builder Policy approval may be required for new apps (Reddit tightened app approvals). Operator confirms approval state in Reddit portal. |
| Recreation | YES |
| Service | Backend |
| Cost | $0 (app-only OAuth, 60 req/min) |
| Verification | Token exchange 200; `health_check()` GET `/r/news/new?limit=1` 200 (lines 91-103) |
| PART62 | **NOT TESTED** |

### P0-6 — `YOUTUBE_API_KEY`
| Field | Value |
|---|---|
| Component | `youtube.py` (`YouTubeConnector`) → `GET https://www.googleapis.com/youtube/v3/search` (Data API v3) |
| Secret? | **SECRET** (treat as such; restrict by HTTP referrer/IP in Google Cloud) |
| Currently | Line present, EMPTY |
| File/field | `.env.production.local` → `settings.youtube_api_key` (`config.py:51`) |
| Format | `AIza...` (39 chars typical). Code: `if not key: raise` (line 22-23). `health_check()` (lines 70-80): search `q=news&maxResults=1` → 200. |
| Account | Yes — Google Cloud project + enable **YouTube Data API v3** + create API key (minutes). Default quota 10,000 units/day; `search.list` costs 100 units/call → verify quota math before scheduling. |
| Recreation | YES |
| Service | Backend |
| Cost | $0 within default quota; quota increase requires Google review |
| Verification | `health_check()` 200; `search` returns items; quota usage in GCP console |
| PART62 | **NOT TESTED** |

### P0-7 — `OPENAI_API_KEY`
| Field | Value |
|---|---|
| Component | `ai/providers.py` (`OpenAICompatibleProvider`) → `POST {base}/chat/completions`, `GET {base}/models` |
| Secret? | **SECRET** |
| Currently | Line present, EMPTY → `configured` returns `False` (line 118-119), `get_provider()` (lines 222-235) returns `None` under `AI_PROVIDER=auto` → AI jobs raise `ProviderNotConfiguredError` |
| File/field | `.env.production.local` → `settings.openai_api_key` (`config.py:55`); supporting: `openai_base_url` (line 56, default `https://api.openai.com/v1`), `openai_model` (line 57, default `gpt-4o-mini`), `ai_max_tokens=2000`, `ai_timeout_seconds=60`, `ai_job_batch_size=5`, `ai_worker_concurrency=1`, `ai_max_attempts=3` (lines 63-67) |
| Format | `sk-...` / `sk-proj-...` key. No regex; non-empty check only. |
| Account | Yes — OpenAI platform account + billing method (pay-as-you-go; no subscription plan). |
| Recreation | YES |
| Service | Backend (AI job worker) |
| Cost? | **YES — paid per token.** `gpt-4o-mini` is cheap (~$0.15/1M in, $0.60/1M out at list). With `ai_max_tokens=2000`, batch 5, concurrency 1 → bounded. Operator **must** set a spend limit in OpenAI dashboard. Every AI job completion consumes quota — PART62 made **zero** paid calls. |
| Verification | `health_check()` GET `/models` 200 (lines 127-134); one manual AI summary job completes; token usage visible in OpenAI dashboard matches expectations |
| PART62 | **NOT TESTED** (would consume paid quota) |

### P0-8 — `ENABLE_NOMINATIM`
| Field | Value |
|---|---|
| Component | `geocoding/providers.py` (`NominatimProvider.configured`, line 247): `bool(getattr(settings, "enable_nominatim", False))` |
| Secret? | **NON-SECRET** boolean flag |
| Currently | **Variable absent** from `.env.production.local` AND **absent from Settings class** (`config.py:6-71` has no `enable_nominatim`, `nominatim_base_url`, or `nominatim_user_agent` field) |
| Format / validation | `base_url` default `https://nominatim.openstreetmap.org` (line 241); `user_agent` default `ABBAD-INTEL/0.1` (line 242). Rate limiter 30/min configured (line 238) but OSM usage policy is **≤1 req/s** — the internal limiter at 30/min (=0.5/s) is within policy; do not raise. |
| Account | **NO** — public endpoint, no key; requires valid User-Agent (already defaulted) + policy compliance (max 1 req/s, cache aggressively, no bulk scraping) |
| Recreation | YES (if code change applied) |
| **Critical caveat** | With `extra="ignore"` (`config.py:7`), `ENABLE_NOMINATIM=true` in the env file is **silently ignored** because no such field exists on `Settings`. **P0-8 as PART61 specified (env-only) will NOT work.** Requires adding fields to `Settings` (`enable_nominatim: bool = False`, `nominatim_base_url: str = ...`, `nominatim_user_agent: str = ...`) — a source change requiring separate authorization + backend image rebuild. PART62 does not apply it. |
| Service | Backend |
| Cost | $0 (public); self-hosting Nominatim is an alternative if volume grows |
| Verification | `NominatimProvider.configured == True`; one test geocode resolves a query gazetteer misses; logs show no 429 |
| PART62 | **BLOCKED — needs code change (see Discrepancy D-3)** |

---

## 5. Discrepancy Summary (PART61 vs Current Code/Runtime)

| # | PART61 Claim | Verified Reality | Severity |
|---|---|---|---|
| D-1 | `OLLAMA_ENABLED=false`, "feature disabled" | `true`, base_url `http://host.docker.internal:11435` — but **unreachable** from backend container (no host-gateway) | **High** — PART61 wrong; Ollama activation needs Compose `extra_hosts`, not credentials |
| D-2 | P0-2: "Env var / DB config" | Env var only (`COLLECT_INTERVAL_SECONDS`, `config.py:71`), absent from file, default 900 | Low (ambiguity resolved) |
| D-3 | P0-8 env-only, "0 code changes" | `ENABLE_NOMINATIM` ignored by Pydantic (`extra="ignore"`); needs Settings fields + image rebuild | **High** — P0-8 is not config-only |
| D-4 | P0 count "8 actions, 0 approvals" | 7 are env-only; P0-8 needs code. X tier availability (P0-3) may require paid plan — "0 approvals" overstated | Medium |
| D-5 | (no flag) | `OLLAMA_ENABLED=true` + `AI_PROVIDER=auto` means auto-router **prefers Ollama first** (`providers.py:231-234`); since Ollama is unreachable, `health_check` fails → falls through to OpenAI (also unconfigured) → AI jobs fail. If operator sets `OPENAI_API_KEY` only, auto still tries Ollama first, waits timeout, then OpenAI — small latency tax per job until `AI_PROVIDER=openai` is set or Ollama fixed. |

**PART62 verdict:** 7 of 8 P0 changes verified as genuine env-only changes; P0-8 is blocked pending a code change; D-1/D-5 require operator decision on Ollama networking before any AI activation.
