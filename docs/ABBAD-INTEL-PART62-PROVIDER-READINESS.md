# ABBAD-INTEL PART62 — Provider Readiness Assessment

## 1. Scope & Method

Read-only assessment of each integration's readiness for production activation. Criteria: code completeness, credential requirements, platform approval state, network reachability, cost, and verification path. **No live API calls, no credentials tested, no config changes.**

---

## 2. NewsAPI — Connector: ✅ Complete, Credential: ❌ Missing

| Aspect | Status |
|---|---|
| **Connector** | `newsapi.py` — full `fetch`/`normalize`/`health_check`; supports `top-headlines` (country/category/sources) + `everything` (query/sources/language/date/sort). Pagination via `pageSize` (default 25). |
| **Credential** | `NEWSAPI_KEY` (empty). Reads from `self.config.credentials.api_key` OR `settings.newsapi_key`. |
| **API Plan** | NewsAPI free tier: 100 req/day, results ≤1 month old, **development/non-commercial only** (ToS: "for development purposes only"). Production requires paid plan ($449+/mo). **Operator must verify commercial license needed.** |
| **Rate limits** | 100 req/day free. Per-endpoint: `top-headlines` 1 req/sec typical; `everything` similar. Connector has no internal rate limiting — scheduler interval (`collect_interval_seconds`) is the only guard. |
| **Validation method (safe, no billable call)** | `health_check()`: `GET /v2/top-headlines?pageSize=1` — 1 req. Free tier allows; still counts toward 100/day. Alternative: `GET /v2/sources` (no key? actually requires key). No free test without key. **First verification = 1 billable call** (counts against daily). |
| **Config needed** | Only `NEWSAPI_KEY`. Source config in DB (`news_sources`): `{"country": "us"}` already present (PART59 source id=2). Could add `query`, `category`, `language`. |
| **Risk** | Free tier may be insufficient for production volume. Dev-only ToS. |

---

## 3. X (Twitter) — Connector: ✅ Complete, Credential: ❌ Missing

| Aspect | Status |
|---|---|
| **Connector** | `x.py` — `fetch` does `GET /2/tweets/search/recent` with `query` (required), `max_results` (≤100, default 25), `tweet.fields`, `expansions=author_id`, `user.fields`. Normalizes to social schema. |
| **Credential** | `X_BEARER_TOKEN` (empty). Reads from `self.config.credentials.bearer_token` OR `settings.x_bearer_token`. |
| **Platform approval** | X Developer Portal → App (Basic tier). **Major caveat:** Since 2025, X API v2 free tier is **write-only** for most endpoints. Read endpoints (`search/recent`, `users/by/username`) are **paywalled** (Basic: $100/mo, Pro: $5,000/mo). Operator must **confirm current tier allows `search/recent`** — no guarantee free tier works. |
| **Rate limits** | Essential (Basic): 500,000 posts/mo read cap; rate 450 req/15-min window (30/min). Elevated/Pro higher. Connector has no client-side limiter. |
| **Validation (safe)** | `health_check()`: `GET search/recent?query=news&max_results=10` — 1 call, counts against monthly read cap. If on paid Basic, cheap. If free tier lacks read, returns 403. |
| **Config needed** | Token + source config `{"query": "..."}` (required by connector: `if not query: raise ValueError`). Default source config may be missing `query` — must add. |
| **Risk** | API access may require paid tier. Platform policy volatile. |

---

## 4. YouTube — Connector: ✅ Complete, Credential: ❌ Missing

| Aspect | Status |
|---|---|
| **Connector** | `youtube.py` — `GET /youtube/v3/search` with `part=snippet`, `type=video`, `q` (required), `maxResults` (≤50, default 25), `order`, `channelId`, `regionCode`, `publishedAfter`. Normalizes with thumbnails. |
| **Credential** | `YOUTUBE_API_KEY` (empty). Reads from `self.config.credentials.api_key` OR `settings.youtube_api_key`. |
| **Platform** | Google Cloud → Enable YouTube Data API v3 → Create API key. Restrict by HTTP referrer / IP recommended. |
| **Quota** | Default 10,000 units/day. `search.list` = 100 units. At default `maxResults=25`, one collection = 100 units. Scheduler interval 900s (15 min) → 96 calls/day = 9,600 units ≈ full quota. **Must tune interval or `maxResults` or request quota increase.** |
| **Validation (safe)** | `health_check()`: `GET search?q=news&maxResults=1` → 100 units (1 call). |
| **Config needed** | Key + source config `{"query": "..."}` (required — connector uses `cfg.get("query")` but health check uses `q=news`). Source config may need `query`. |
| **Risk** | Quota exhaustion if interval too short. No cost for quota within limit. |

---

## 5. Reddit — Connector: ✅ Complete, Credential: ❌ Missing

| Aspect | Status |
|---|---|
| **Connector** | `reddit.py` — OAuth2 client_credentials (`POST /api/v1/access_token`) → `oauth.reddit.com/r/{subreddit}/new` or `/search` with Bearer. `user_agent` from `settings.reddit_user_agent` (default set). |
| **Credentials** | `REDDIT_CLIENT_ID`, `REDDIT_CLIENT_SECRET` (both empty). Reads from `self.config.credentials` OR settings. |
| **Platform approval** | Reddit → prefs/apps → create "script" type app. **New policy (2024+):** New apps may require **Responsible Builder Policy** approval (manual review, days). Existing apps grandfathered. Operator must check app status in portal. |
| **Rate limits** | 60 req/min (app-only OAuth). Connector gets fresh token per fetch (line 41). No internal limiter — scheduler interval guards. |
| **Validation (safe)** | `health_check()`: token exchange + `GET /r/news/new?limit=1` → 2 calls. No quota cost. |
| **Config needed** | ID + secret + source config `{"subreddit": "..."}` OR `{"query": "..."}` (at least one required, line 38). |
| **Risk** | App approval delay if new app. Low cost otherwise. |

---

## 6. Telegram — Connector: ✅ Complete, Credential: ❌ Missing

| Aspect | Status |
|---|---|
| **Connector** | `telegram.py` — `GET /bot{token}/getUpdates` (long-poll style, limited to 100 by default, offset-tracking). Only returns updates for chats bot is member of (`channel_post` or `message`). Never bypasses private-chat restrictions (docstring lines 12-18). Media not downloaded; only file_id metadata. |
| **Credential** | `TELEGRAM_BOT_TOKEN` (empty). Reads from `self.config.credentials.bot_token` OR `settings.telegram_bot_token`. |
| **Platform** | @BotFather → create bot (instant, free). Add bot as admin to desired public channels. |
| **Rate limits** | 30 req/sec per bot (Bot API policy). Connector default `limit=100` per fetch. Scheduler interval guards. |
| **Validation (safe)** | `health_check()`: `GET getMe` → 1 call, free. |
| **Config needed** | Token + source config `{"limit": 100, "offset": 0}`. No query required — `getUpdates` returns all chats bot is in. |
| **Risk** | Bot must be manually added to each channel. No search/discovery capability. |

---

## 7. Meta (Facebook/Instagram) — Connector: ❌ Stub Only, Credential: ❌ Missing

| Aspect | Status |
|---|---|
| **Connector** | `meta.py` — **stub**. `_token()` reads `META_ACCESS_TOKEN` (empty). `fetch()` **always raises** `ConnectorNotConfiguredError` with requirements text (lines 28-32) — even with token, it refuses unless "approved Graph API permissions for the specific page/IG objects configured." No `normalize` (returns `[]`). `health_check()` returns `False`. |
| **Credential** | `META_ACCESS_TOKEN` (empty). Reads from `self.config.credentials.access_token` OR settings. |
| **Platform approval** | **MANDATORY.** Meta Developer Portal → App → **App Review** for permissions (e.g., `pages_read_engagement`, `instagram_basic`, `instagram_manage_insights`). Business Verification often required. Timeline: days–weeks. Most page/IG data unavailable without review. |
| **Risk** | **Cannot be activated without Meta approval.** Code explicitly blocks even with token. This is a **policy gate**, not a credential gap. |
| **PART62 verdict** | **NOT READY** — requires external approval process outside PART62/PART63 scope. Recommend leaving disabled. |

---

## 8. TikTok — Connector: ❌ Stub Only, Credential: ❌ Missing

| Aspect | Status |
|---|---|
| **Connector** | `tiktok.py` — **stub**. `_token()` reads `TIKTOK_ACCESS_TOKEN` (empty). `fetch()` always raises `ConnectorNotConfiguredError` with requirements text (lines 24-26) — "TikTok API access was not granted for this client." No scrape. |
| **Credential** | `TIKTOK_ACCESS_TOKEN` (empty). Reads from `self.config.credentials.access_token` OR settings. |
| **Platform** | TikTok Developers → apply for Research API / Display API / Content Posting API. **Vetting required** — eligibility by region, use-case, organization. Not available to general integrators. Timeline: weeks+ if approved. |
| **Risk** | **Cannot be activated without TikTok approval.** Same as Meta — policy gate. |
| **PART62 verdict** | **NOT READY** — leave disabled. |

---

## 9. OpenAI (AI) — Provider: ✅ Complete, Credential: ❌ Missing

| Aspect | Status |
|---|---|
| **Provider** | `ai/providers.py` (`OpenAICompatibleProvider`) — full `chat`, `chat_json`, `health_check`. `base_url` default `https://api.openai.com/v1`; `model` default `gpt-4o-mini`; bounded retry (429/5xx, 3 attempts, 0.5s backoff); max_tokens from settings (`ai_max_tokens=2000`). |
| **Credential** | `OPENAI_API_KEY` (empty). `configured = bool(settings.openai_api_key)` (line 118-119). |
| **Account** | platform.openai.com → API key → **billing method required** (pay-as-you-go, no subscription). Spend limits configurable in dashboard. |
| **Cost** | `gpt-4o-mini`: $0.15/1M input, $0.60/1M output (list). With `max_tokens=2000`, batch=5, concurrency=1 → worst-case ~$0.006 per batch if all output tokens used. Operator must set hard limit in OpenAI dashboard. |
| **Validation (paid)** | `health_check()`: `GET /models` — 1 free call. Actual job = paid. **PART62 does not test.** |
| **Router interaction** | `AI_PROVIDER=auto` (default) prefers Ollama first if `configured`, then OpenAI (lines 222-235). Since `OLLAMA_ENABLED=true` but unreachable, auto will timeout on Ollama then try OpenAI (if key set). **Recommend setting `AI_PROVIDER=openai` explicitly** if using OpenAI-only, to avoid Ollama timeout tax. |
| **Config needed** | Key + optionally `openai_base_url` (for proxies/LM Studio), `openai_model`, `ai_max_tokens`, `ai_timeout_seconds`. |
| **Risk** | Paid per use. No free tier after trial. Auto-router behavior with dead Ollama is a minor latency tax. |

---

## 10. Ollama (Local AI) — Provider: ✅ Complete, Credential: N/A, Network: ❌ Unreachable

| Aspect | Status |
|---|---|
| **Provider** | `ai/providers.py` (`OllamaProvider`) — `GET /api/tags` (health), `POST /api/chat` with `stream: false`, `format: json` for `chat_json`. `configured = settings.ollama_enabled` (line 172-173). |
| **Credential** | **None** — local HTTP service. |
| **Runtime state** | `.env.production.local`: `OLLAMA_ENABLED=true`, `OLLAMA_BASE_URL=http://host.docker.internal:11435`. |
| **Connectivity test (PART62)** | `docker exec newsintel_backend python -c "..."` → `httpx.ConnectError: [Errno -2] Name or service not known`. `host.docker.internal` **not resolvable** inside `newsintel_backend` on current networks (`docker-compose.local.yml:28-30` has `newsintel_data` and `newsintel_newsintel_net` — no `host.docker.internal` mapping). |
| **Fix required** | Compose change: add `extra_hosts: ["host.docker.internal:host-gateway"]` to `backend` service (Linux Docker Desktop) or run Ollama on a reachable host/IP. **This is a Compose/network change, not a credential change.** |
| **Validation (safe)** | Once reachable: `health_check()` GET `/api/tags` → returns models list; checks if `model` (default `llama3`) or base name matches any available. No cost. |
| **Model** | Default `llama3`. Operator must ensure `llama3` (or configured `ollama_model`) is pulled on Ollama host (`ollama pull llama3`). |
| **Risk** | If unreachable, `AI_PROVIDER=auto` falls through to OpenAI after Ollama timeout (3 attempts × timeout). Set `AI_PROVIDER=openai` or fix networking. |

---

## 11. Nominatim (Geocoding) — Provider: ✅ Complete, Config: ❌ Blocked by Code

| Aspect | Status |
|---|---|
| **Provider** | `geocoding/providers.py` (`NominatimProvider`) — `geocode()` + `reverse_geocode()`. Rate limiter 30/min internal; OSM policy 1 req/s. Falls back to gazetteer on any failure/429. |
| **Config** | `ENABLE_NOMINATIM` read via `getattr(settings, "enable_nominatim", False)` (line 247). **Absent from Settings class** → with `extra="ignore"`, env var is ignored → always `False`. Needs Settings fields + image rebuild (see Discrepancy D-3). |
| **Defaults** | `base_url` default `https://nominatim.openstreetmap.org` (line 241). `user_agent` default `ABBAD-INTEL/0.1` (line 242). |
| **Account** | **None** — public, policy-gated. |
| **Validation (safe)** | One geocode query (e.g., "Beirut, Lebanon") → resolves to lat/lng. Free. |
| **Risk** | Policy compliance: max 1 req/s, valid User-Agent, cache results. Internal limiter 30/min (0.5/s) is compliant. |

---

## 12. GDELT (News) — Connector: ✅ Operational, Tuning: ⚠️ Interval Adjustment

| Aspect | Status |
|---|---|
| **Connector** | `gdelt.py` — free DOC 2.0 API (no key). 5-attempt exponential backoff (2s, 4s, 8s, 16s, 32s) on 429 (lines 31-54). Reads `base_url` from `settings.gdelt_base_url` (already set in env). |
| **Credential** | **None.** |
| **Current state** | 1 failed job / 24h from rate limit (PART59). `collect_interval_seconds=900` (15 min) in code default; not in env. |
| **Tuning** | Set `COLLECT_INTERVAL_SECONDS=1800` (30 min) or higher in `.env.production.local` → reduces frequency, eliminates 429. Trade: GDELT freshness from 15m → 30m+. |
| **Validation** | `health_check()` GET with `query=test&maxrecords=1` → 200. Free. |
| **Cost** | $0. |

---

## 13. Readiness Summary Table

| Provider | Code Complete | Credential | Platform Approval | Network Ready | Cost | Activation Type |
|---|---|---|---|---|---|---|
| NewsAPI | ✅ | ❌ EMPTY | Instant key | ✅ | Free tier (dev only) | Env + container recreate |
| X | ✅ | ❌ EMPTY | App create (Basic tier) | ✅ | **Paid likely required** | Env + container recreate |
| YouTube | ✅ | ❌ EMPTY | GCP project + API enable | ✅ | Free (quota) | Env + container recreate |
| Reddit | ✅ | ❌ EMPTY | App create (+ review?) | ✅ | Free | Env + container recreate |
| Telegram | ✅ | ❌ EMPTY | BotFather (instant) | ✅ | Free | Env + container recreate |
| Meta | ❌ Stub | ❌ EMPTY | **App Review (days–weeks)** | N/A | Free/Paid | **BLOCKED** |
| TikTok | ❌ Stub | ❌ EMPTY | **Vetting (weeks+)** | N/A | Free/Paid | **BLOCKED** |
| OpenAI | ✅ | ❌ EMPTY | Instant key + billing | ✅ | **Paid per token** | Env + container recreate |
| Ollama | ✅ | N/A | N/A | ❌ `host.docker.internal` unreachable | Free (local HW) | Compose `extra_hosts` + pull model |
| Nominatim | ✅ | N/A (policy) | N/A | ✅ | Free | **Code change needed** (Settings fields) |
| GDELT | ✅ | None | N/A | ✅ | Free | Env `COLLECT_INTERVAL_SECONDS` + recreate |

**Immediately activatable (credentials only, code complete, network ready):** NewsAPI, YouTube, Reddit, Telegram, OpenAI, GDELT interval (6).  
**Blocked by platform approval:** Meta, TikTok (2).  
**Blocked by infrastructure:** Ollama (needs Compose network fix), Nominatim (needs code change).  
**Blocked by potential paid-tier requirement:** X (verify current Basic tier read access).
