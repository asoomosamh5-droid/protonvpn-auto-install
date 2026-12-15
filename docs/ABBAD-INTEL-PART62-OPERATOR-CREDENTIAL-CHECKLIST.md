# ABBAD-INTEL PART62 — Operator Credential Checklist

## 1. Purpose

Sanitized checklist for the operator (human with provider accounts) to prepare credentials **outside** this system. This document lists **what must be obtained**, **what can be set without credentials**, **what requires provider approval**, and **activation dependencies**. **No secrets are requested or stored in this report.**

---

## 2. Credentials the Operator MUST Obtain (External Accounts Required)

| Provider | Credential(s) | Where to Get | Approval / Wait Time | Cost | Notes |
|---|---|---|---|---|---|
| **NewsAPI** | `NEWSAPI_KEY` | https://newsapi.org/register | Instant (email verify) | Free tier (100 req/day, dev only) | **ToS: dev/non-commercial only.** Production requires paid. |
| **X (Twitter)** | `X_BEARER_TOKEN` | https://developer.x.com → Projects & Apps | Minutes (App create) | **Free tier may NOT include read endpoints.** Paid Basic ~$100/mo likely needed for `search/recent`. | **Operator must verify current tier capabilities before obtaining.** |
| **YouTube** | `YOUTUBE_API_KEY` | Google Cloud Console → APIs & Services → Credentials | Minutes (GCP project + enable YouTube Data API v3) | Free (10k units/day quota) | Restrict key by IP/referrer. |
| **Reddit** | `REDDIT_CLIENT_ID`, `REDDIT_CLIENT_SECRET` | https://www.reddit.com/prefs/apps → "create another app..." → type "script" | Minutes + **possible Responsible Builder review (days)** | Free (60 req/min app-only) | Note `reddit_user_agent` already set in code (`newsintel-pro/0.1.0`). |
| **Telegram** | `TELEGRAM_BOT_TOKEN` | @BotFather in Telegram app | Seconds | Free | Bot must be added as admin to each target channel. |
| **OpenAI** | `OPENAI_API_KEY` | https://platform.openai.com/api-keys | Seconds (requires billing method) | **Pay-as-you-go** (no free tier after trial) | Set hard spend limit in OpenAI dashboard. |

---

## 3. Settings That Can Be Configured WITHOUT Credentials

| Setting | Variable | Where | Current Value | Proposed | Effect |
|---|---|---|---|---|---|
| GDELT collection interval | `COLLECT_INTERVAL_SECONDS` | `.env.production.local` | **absent** (default 900 = 15 min) | `1800` (30 min) or `3600` (1 hour) | Reduces GDELT 429 rate-limit errors; trades freshness for stability. Affects **all** scheduled sources. |
| Ollama enablement | `OLLAMA_ENABLED` | `.env.production.local` | `true` (but unreachable) | `false` **or** fix network + pull model | Disables Ollama in auto-router to avoid timeout tax if not fixed. |
| AI provider selection | `AI_PROVIDER` | `.env.production.local` | `auto` | `openai` (if using OpenAI) | Forces OpenAI provider; avoids Ollama timeout fallback when Ollama unreachable. |
| Ollama base URL | `OLLAMA_BASE_URL` | `.env.production.local` | `http://host.docker.internal:11435` | Valid reachable URL (e.g., `http://<host-ip>:11434`) | **Requires Compose network fix** — see below. |
| AI model (OpenAI) | `OPENAI_MODEL` | `.env.production.local` | `gpt-4o-mini` (default) | Any available model | Changes model used for AI jobs. |
| AI timeouts/batch | `AI_TIMEOUT_SECONDS`, `AI_MAX_TOKENS`, `AI_JOB_BATCH_SIZE`, `AI_WORKER_CONCURRENCY` | `.env.production.local` | `60`, `2000`, `5`, `1` | Tune for cost/latency | Cost control knobs. |
| Nominatim opt-in | `ENABLE_NOMINATIM` | `.env.production.local` + **code change** | N/A (not implemented) | `true` | **NOT env-only** — requires adding fields to `Settings` class (`config.py`) + backend rebuild. See Discrepancy D-3. |

---

## 4. Providers Requiring Platform Approval (Cannot Activate Until Approved)

| Provider | Approval Type | Where | Typical Timeline | Notes |
|---|---|---|---|---|
| **Meta (Facebook/Instagram)** | App Review + Business Verification | https://developers.facebook.com → App → App Review | Days–weeks | Connector `meta.py` **stub**: even with token, refuses without approved permissions (`pages_read_engagement`, `instagram_basic`, etc.). |
| **TikTok** | Research/Display API Vetting | https://developers.tiktok.com | Weeks+ (eligibility-gated) | Connector `tiktok.py` **stub**: even with token, refuses. Not available to general integrators. |

**Operator action:** Do NOT obtain tokens for Meta/TikTok until approval is confirmed. Code will reject regardless.

---

## 5. Services That Can Be Activated Immediately (Code Complete, Network Ready)

| Provider | Prerequisites | Activation Steps |
|---|---|---|
| **NewsAPI** | `NEWSAPI_KEY` obtained | 1. Set in `.env.production.local` 2. Recreate backend 3. Verify `health_check` + article ingest |
| **YouTube** | `YOUTUBE_API_KEY` obtained + quota math | 1. Set in `.env.production.local` 2. Recreate backend 3. Verify `health_check` + video ingest |
| **Reddit** | `REDDIT_CLIENT_ID` + `REDDIT_CLIENT_SECRET` + app approved | 1. Set both in `.env.production.local` 2. Recreate backend 3. Verify token exchange + subreddit ingest |
| **Telegram** | Bot created + added to channels | 1. Set `TELEGRAM_BOT_TOKEN` in `.env.production.local` 2. Recreate backend 3. Verify `getMe` + `getUpdates` |
| **OpenAI** | API key + billing + spend limit | 1. Set `OPENAI_API_KEY` in `.env.production.local` 2. **Set `AI_PROVIDER=openai`** (avoid Ollama timeout) 3. Recreate backend 4. Verify `/models` + one test job |
| **GDELT interval** | None | 1. Add `COLLECT_INTERVAL_SECONDS=1800` to `.env.production.local` 2. Recreate backend 3. Observe 0 failed jobs/24h |

---

## 6. Integrations That MUST Remain Disabled Until Prerequisites Met

| Integration | Blocking Prerequisite | Resolution Path |
|---|---|---|
| **Meta** | App Review approval + Business Verification | Submit review; wait; obtain token; set `META_ACCESS_TOKEN` (but code still needs non-stub implementation) |
| **TikTok** | API Vetting approval | Apply; wait; if approved, obtain token; set `TIKTOK_ACCESS_TOKEN` (code still stub) |
| **X** | **Verified read access on current tier** | Operator confirms Basic/Pro tier allows `search/recent`; then set token |
| **Ollama** | Network reachability + model pulled | Add `extra_hosts: ["host.docker.internal:host-gateway"]` to `backend` in `docker-compose.local.yml` **AND** `ollama pull llama3` on host; verify `curl http://host.docker.internal:11434/api/tags` from backend works; then `OLLAMA_ENABLED=true` works |
| **Nominatim** | Code change to `Settings` class | Add `enable_nominatim: bool = False`, `nominatim_base_url: str = "https://nominatim.openstreetmap.org"`, `nominatim_user_agent: str = "ABBAD-INTEL/0.1"` to `backend/app/core/config.py` → rebuild backend image → set `ENABLE_NOMINATIM=true` in `.env.production.local` → recreate backend |

---

## 7. Infrastructure Dependencies (Non-Credential)

| Dependency | Required For | Action |
|---|---|---|
| `extra_hosts: ["host.docker.internal:host-gateway"]` in `docker-compose.local.yml:backend` | Ollama | Edit Compose, `docker compose up -d --force-recreate backend` |
| Backend image rebuild (new tag) | Nominatim enablement, any Settings field addition | `docker build -t newsintel-backend:<new-tag> backend/` → update Compose `image:` → recreate |
| Ollama model pull (`ollama pull llama3` or configured model) | Ollama | Run on Ollama host machine |
| OpenAI spend limit | OpenAI | Set in platform.openai.com dashboard (billing → limits) |
| YouTube quota increase (if needed) | YouTube >10k units/day | Request in GCP console → APIs & Services → Quotas |
| Reddit Responsible Builder approval (if new app) | Reddit | Submit in Reddit app dashboard; wait |

---

## 8. Quick-Reference: Operator Inputs Checklist

| Item | Operator Provides? | Format | Where It Goes |
|---|---|---|---|
| `NEWSAPI_KEY` | ✅ YES | 32-char hex | `.env.production.local` |
| `X_BEARER_TOKEN` | ✅ YES | Bearer token | `.env.production.local` |
| `REDDIT_CLIENT_ID` | ✅ YES | ~14-22 chars | `.env.production.local` |
| `REDDIT_CLIENT_SECRET` | ✅ YES | ~27+ chars | `.env.production.local` |
| `YOUTUBE_API_KEY` | ✅ YES | `AIza...` | `.env.production.local` |
| `TELEGRAM_BOT_TOKEN` | ✅ YES | `<id>:<hash>` | `.env.production.local` |
| `OPENAI_API_KEY` | ✅ YES | `sk-...` / `sk-proj-...` | `.env.production.local` |
| `META_ACCESS_TOKEN` | ⏳ WAIT | OAuth token | **Do not set yet** (approval needed + code stub) |
| `TIKTOK_ACCESS_TOKEN` | ⏳ WAIT | OAuth token | **Do not set yet** (vetting needed + code stub) |
| `COLLECT_INTERVAL_SECONDS` | ✅ YES (config) | Integer seconds | `.env.production.local` |
| `ENABLE_NOMINATIM` | ✅ YES (config) + code | `true`/`false` | `.env.production.local` **+ `config.py` change** |
| `OLLAMA_ENABLED` | ✅ YES (config) | `true`/`false` | `.env.production.local` |
| `OLLAMA_BASE_URL` | ✅ YES (config) | URL | `.env.production.local` |
| `AI_PROVIDER` | ✅ YES (config) | `auto`/`openai`/`ollama` | `.env.production.local` |

> **Security reminder:** Never paste secrets into this report, chat, or commit logs. Enter them directly into `.env.production.local` on the deployment host with file permissions `600`.
