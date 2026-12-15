# ABBAD-INTEL PART62 — Security and Rollback Plan

## 1. Authorization Boundary & Read-Only Guarantee

**PART62 is strictly read-only.** This document describes rollback procedures **only in the event that an operator subsequently decides to apply** the 8 P0 changes documented herein. **No configuration changes have been made during this session.** No `.env` files were modified, no containers were restarted, no secrets were written. The following rollback plans assume the operator will apply changes and later decide to reverse them.

---

## 2. Per-Change Rollback Procedures

### A. NewsAPI (`NEWSAPI_KEY`)
| Action | Command |
|---|---|
| **Rollback** | 1. On deployment host: remove `NEWSAPI_KEY=<value>` line from `.env.production.local` (or comment it out).<br>2. `docker compose -f docker-compose.local.yml up -d --force-recreate backend` |
| **Effect** | `settings.newsapi_key` returns `""` (empty); `NewsAPIConnector._key()` → `ConnectorNotConfiguredError: NEWSAPI_KEY is not configured`; all NewsAPI collection jobs fail until key re-added; existing articles in DB preserved (not deleted). |
| **Verification** | `grep "ConnectorNotConfiguredError.*NEWSAPI_KEY"` in collector logs; scheduler jobs for newsapi source fail as expected. |

### B. X (`X_BEARER_TOKEN`)
| Action | Command |
|---|---|
| **Rollback** | 1. Remove `X_BEARER_TOKEN=<token>` from `.env.production.local`.<br>2. `docker compose -f docker-compose.local.yml up -d --force-recreate backend` |
| **Effect** | `settings.x_bearer_token` → `""`; `XConnector._token()` → raises `ConnectorNotConfiguredError`; `health_check()` returns `False`; scheduler jobs for `x` source fail; posts with `platform=x` remain in DB as read-only historical. |
| **Verification** | Logs contain `X_BEARER_TOKEN is not configured`; `/api/v1/sources` shows x source `configured=false`. |

### C. YouTube (`YOUTUBE_API_KEY`)
| Action | Command |
|---|---|
| **Rollback** | 1. Remove `YOUTUBE_API_KEY=<key>` from `.env.production.local`.<br>2. `docker compose -f docker-compose.local.yml up -d --force-recreate backend` |
| **Effect** | `settings.youtube_api_key` → `""`; `YouTubeConnector._key()` → raises `ConnectorNotConfiguredError`; scheduler jobs for `youtube` source fail; existing videos remain in DB. |
| **Verification** | `ConnectorNotConfiguredError.*YOUTUBE_API_KEY` in logs; youtube source `configured=false`. |

### D. Reddit (`REDDIT_CLIENT_ID` + `REDDIT_CLIENT_SECRET`)
| Action | Command |
|---|---|
| **Rollback** | 1. Remove `REDDIT_CLIENT_ID=<id>` and `REDDIT_CLIENT_SECRET=<secret>` from `.env.production.local`.<br>2. `docker compose -f docker-compose.local.yml up -d --force-recreate backend` |
| **Effect** | Both `settings.reddit_client_id` and `settings.reddit_client_secret` → `""`; `RedditConnector._creds()` → raises `ConnectorNotConfiguredError`; token exchange fails; scheduler jobs for `reddit` source fail; posts with `platform=reddit` remain. |
| **Verification** | Both vars absent/empty in env; reddit source `configured=false` in `/api/v1/sources`. |

### E. Telegram (`TELEGRAM_BOT_TOKEN`)
| Action | Command |
|---|---|
| **Rollback** | 1. Remove `TELEGRAM_BOT_TOKEN=<token>` from `.env.production.local`.<br>2. `docker compose -f docker-compose.local.yml up -d --force-recreate backend` |
| **Effect** | `settings.telegram_bot_token` → `""`; `TelegramConnector._token()` → raises; `getMe` returns 401/empty; scheduler jobs for `telegram` source fail; channel posts remain as historical. |
| **Verification** | `ConnectorNotConfiguredError.*TELEGRAM_BOT_TOKEN` in logs; telegram source `configured=false`. |

### F. OpenAI (`OPENAI_API_KEY`)
| Action | Command |
|---|---|
| **Rollback** | 1. Remove `OPENAI_API_KEY=<key>` from `.env.production.local`.<br>2. If `AI_PROVIDER=openai` was set, change to `AI_PROVIDER=auto` (or leave auto; Ollama unconfigured → all AI jobs fail).<br>3. `docker compose -f docker-compose.local.yml up -d --force-recreate backend` |
| **Effect** | `settings.openai_api_key` → `""`; `OpenAICompatibleProvider.configured` → `False`; `get_provider()` under auto returns `None` (Ollama unreachable + OpenAI key absent); all AI job handlers raise `ProviderNotConfiguredError`; existing AI completions in DB preserved; OpenAI dashboard usage does **not** retract — operator must manually clear/contact OpenAI support if needed. |
| **Verification** | AI jobs fail with `ProviderNotConfiguredError`; `/api/v1/ai/*` endpoints return error; OpenAI dashboard shows no new usage after rollback (or operator contacts OpenAI to review). |

### G. GDELT Interval (`COLLECT_INTERVAL_SECONDS`)
| Action | Command |
|---|---|
| **Rollback** | 1. Remove or change `COLLECT_INTERVAL_SECONDS` line in `.env.production.local` (restore absent/900).<br>2. `docker compose -f docker-compose.local.yml up -d --force-recreate backend` |
| **Effect** | Scheduler reverts to default 900s (15 min) interval; GDELT 429 rate-limit errors may reappear on subsequent cycles; previously successful 30-min cadence cycles remain in history. |
| **Verification** | Scheduler logs show interval back to 900s or absent; GDELT 429 warnings return if interval too short. |

### H. Ollama (`OLLAMA_ENABLED` + `OLLAMA_BASE_URL` + `extra_hosts`)
| Action | Command |
|---|---|
| **Rollback** | 1. Remove `extra_hosts: ["host.docker.internal:host-gateway"]` from `docker-compose.local.yml` `backend:` service.<br>2. Set `OLLAMA_ENABLED=false` in `.env.production.local`.<br>3. `docker compose -f docker-compose.local.yml up -d --force-recreate backend` |
| **Effect** | `AI_PROVIDER=auto` → first tries Ollama → timeout (unreachable) → falls through to OpenAI (if key set) or returns `None` (if key absent).<br>`N/A` Ollama provider `configured` → `False` (since env var changed). |
| **Verification** | `health_check()` for Ollama returns `False`; auto-router does not hang on Ollama timeout. |

### I. Nominatim (`ENABLE_NOMINATIM`) — Code Change Rollback
| Action | Command |
|---|---|
| **Rollback** | 1. Revert `config.py:Settings` class to remove `enable_nominatim`, `nominatim_base_url`, `nominatim_user_agent` fields.<br>2. Remove `ENABLE_NOMINATIM=true` from `.env.production.local`.<br>3. Rebuild backend image to original tag: `docker build -t newsintel-backend:oa06-candidate-20261213-part58 .`<br>4. `docker compose -f docker-compose.local.yml up -d --force-recreate backend` |
| **Effect** | `NominatimProvider.configured` → `False` (always, via `getattr` fallback).<br>Nominatim geocode calls return `ProviderNotConfiguredError` / `None`. |
| **Verification** | `NominatimProvider().configured` → `False`; geocode logs show fallback to gazetteer. |

---

## 3. General Rollback Principles

- **One change at a time:** Always roll back a single P0 change before applying another. The 8 changes are designed to be applied **one provider at a time**, per the Activation Sequence ordering.
- **Preserve DB state:** All rollback procedures preserve existing `news_articles`, `news_sources`, `social_posts`, `ai_jobs`, etc. No rollback deletes historical data.
- **Container recreation:** Every env_file change requires `docker compose up -d --force-recreate backend` to re-read env. The frontend (`newsintel_frontend`) is never affected by these changes (CORS, rewrite proxy unchanged).
- **Log verification:** After any rollback, inspect `docker compose logs newsintel_backend` for expected `ConnectorNotConfiguredError` messages matching the changed variable.
- **Partial failure:** If a rollback step fails mid-way (e.g., docker compose error), manual intervention may be needed: verify `.env.production.local` state and re-run the recreate command.

---

## 4. Security Safeguards (In-Force During PART62)

| Safeguard | Status |
|---|---|
| `.env.production.local` outside repository scope | ✅ — never committed; changes manual on deployment host only. |
| No secrets printed, logged, or exposed | ✅ — all values redacted; only variable names and "present/empty" status shown. |
| No container restarts during PART62 | ✅ — this deliverable is analysis only; no `docker compose` commands executed in this session. |
| No API calls made (NewsAPI health, X search, etc.) | ✅ — PART62 is read-only; live calls deferred to operator. |
| No DB writes or migrations | ✅ — PART62 touches no database. |
| Rollback procedures documented but not executed | ✅ — ready for operator use if/when changes are applied. |

---

## 5. Authorization Checklist Before Applying Any Change

**Operator must confirm ALL of the following before running any `docker compose up` with env changes:**

- [ ] The intended credential has been obtained from the provider (per Operator Credential Checklist PART62).
- [ ] The variable's format/value is correctly set in `.env.production.local` (verified via `grep`).
- [ ] The target provider's current tier/plan supports the intended access (e.g., X Basic tier read access confirmed; OpenAI billing/spend limit set).
- [ ] No other P0 change is currently in-flight (one at a time, per Activation Sequence ordering).
- [ ] Rollback procedure for this specific change is understood and commands are available.
- [ ] `docker compose -f docker-compose.local.yml up -d --force-recreate backend` has been tested or is a known good command on this host.
- [ ] Operator accepts that OpenAI changes incur **paid per-token costs** and sets a spend limit in the OpenAI dashboard beforehand.
- [ ] For `AI_PROVIDER=openai`: operator has decided between explicit `openai` vs `auto` (with Ollama fix Sequence H if choosing auto).
- [ ] `ENABLE_NOMINATIM` change is **blocked** unless the operator also authorizes the `config.py` code change + image rebuild (Discrepancy D-3).

**If any item is unchecked, defer that change until resolved.**

---

## 6. Cost & Quota Rollback Notes

| Provider | Cost/Quota Impact | Rollback Effect |
|---|---|---|
| NewsAPI | Free tier 100 req/day; counts against daily limit. | Removing key → scheduler stops counting toward 100/day; no retroactive refund; operator must contact NewsAPI if daily quota was overrun. |
| OpenAI | **Paid per token.** `gpt-4o-mini`: $0.15/1M in, $0.60/1M out. | Removing key → no **new** charges after rollback; **existing** usage on OpenAI dashboard is not automatically reversed — operator must contact OpenAI support if retrospective adjustment is needed. |
| X | Free tier may not include read (paywall). If on paid tier → monthly cap. | Removing key → no further charges after rollback; prior monthly usage remains billed. |
| YouTube | Free quota 10k units/day. | Removing key → no further quota consumption; existing daily usage not reversed. |
| Reddit | Free 60 req/min app-only. | Removing key → no further consumption. |
| Telegram | Free. | Removing key → no cost impact. |

---

## 7. Summary

**The 6 rollback procedures (A–F) cover the 6 credential-based P0 changes** (NewsAPI, X, YouTube, Reddit, Telegram, OpenAI). G–I cover interval/Nominatim/Ollama. **All rollbacks are reversible via env-file edit + container recreate.** No data is destroyed; only active collection is interrupted. The operator should keep this section available for reference whenever applying P0 changes.
