# ABBAD-INTEL PART61 — News and Social API Audit

## 1. Executive Summary

Read-only audit of all news and social media API integrations. 9 provider integrations discovered: Al Jazeera RSS (operational), GDELT (degraded by rate limits), NewsAPI, X, YouTube, Reddit, Telegram, Meta, TikTok (all unconfigured due to missing credentials). Plus the generic JSON connector as a pluggable fallback for arbitrary sources.

## 2. Category A: News and Media APIs (P0)

### 2.1 Al Jazeera RSS — ✅ OPERATIONAL
- **Implementation:** `backend/app/connectors/rss.py` (RSSConnector, feedparser)
- **Source type:** `rss`
- **Config:** `{"url": "https://www.aljazeera.net/aljazeerarss/...xml", "limit": 5, "language": "ar"}`
- **Credentials:** None (public RSS feed, no key)
- **Verified:** Feed accessible (HTTP 200 via redirect); 394 articles in `news_articles`; pipeline verified (fetch → parse → normalize → dedup → DB)
- **Coverage:** Arabic news, international wires, live feed
- **Status:** ✅ VERIFIED WORKING

### 2.2 GDELT — ⚠️ DEGRADED
- **Implementation:** `backend/app/connectors/gdelt.py` (GDELTConnector, httpx, 5 attempts with exponential backoff)
- **Source type:** `gdelt`
- **Config:** `{"query": "world", "timespan": "1d", "maxrecords": 10}`
- **Credentials:** None (free public API)
- **Verified:** 60 articles ingested; periodic 429 rate limit (~1 req/5s) caused 1 failed job in last 24h
- **Rate limit handling:** connector retries 5× with backoff (2s, 4s, 8s, 16s, 32s); occasionally exhausts
- **Status:** DEGRADED (rate limit), not a code defect

### 2.3 NewsAPI — ❌ UNCONFIGURED
- **Implementation:** `backend/app/connectors/newsapi.py` (NewsAPIConnector, httpx)
- **Source type:** `newsapi`
- **Config:** `{"country": "us"}`
- **Credentials:** `NEWSAPI_KEY` (empty in `.env.production.local`)
- **Failure:** `ConnectorNotConfiguredError: NEWSAPI_KEY is not configured` on every collection cycle (33 failed jobs/24h)
- **Data coverage if key present:** top headlines, everything, per-country/category/language queries
- **Status:** BROKEN (missing credential only)

### 2.4 Additional RSS/Atom sources
- Only one RSS source configured (Al Jazeera). No other RSS/Atom sources in `news_sources`.
- Generic JSON connector (`app/connectors/json.py`) supports arbitrary JSON API sources (categories: news, events, social, geolocation, cameras, satellites, maritime, aviation, disasters, weather, environment).

### 2.5 Candidate additional legitimate news providers (recommended in roadmap)
- Reuters (RSS/API), AP (RSS/API), BBC (RSS/API), CNN (RSS/API), Deutsche Welle (RSS/API), France 24, etc. — all available as RSS/JSON feeds; free.

## 3. Category B: Social Media APIs (P0)

All six social connectors are implemented with full fetch/normalize code but require credentials:

| Platform | Env Var(s) | Auth Type | Data | Status |
|----------|-------------|-----------|------|--------|
| X | `X_BEARER_TOKEN` | Bearer token | Recent search (v2), 100/tweet max | ❌ UNCONFIGURED (env var empty) |
| YouTube | `YOUTUBE_API_KEY` | API key | Search (v3), videos/channels | ❌ UNCONFIGURED (empty) |
| Reddit | `REDDIT_CLIENT_ID`, `REDDIT_CLIENT_SECRET` | OAuth2 client_credentials | Subreddit/recent posts, search | ❌ UNCONFIGURED (empty) |
| Telegram | `TELEGRAM_BOT_TOKEN` | Bot token | getUpdates, channel posts | ❌ UNCONFIGURED (empty) |
| Meta (FB/IG) | `META_ACCESS_TOKEN` | OAuth2 token (approval-gated) | Graph API (permission-gated) | ❌ UNCONFIGURED (empty; stub rejects without approved token) |
| TikTok | `TIKTOK_ACCESS_TOKEN` | OAuth2 token (vetting-gated) | Research/Display APIs | ❌ UNCONFIGURED (empty; stub rejects without approval) |

**Implementation files:**
- X: `app/connectors/x.py` (registered as "x" and "twitter")
- YouTube: `app/connectors/youtube.py` (registered as "youtube")
- Reddit: `app/connectors/reddit.py` (registered as "reddit")
- Telegram: `app/connectors/telegram.py` (registered as "telegram")
- Meta: `app/connectors/meta.py` (registered as "meta", "facebook", "instagram") — stub, always raises ConnectorNotConfiguredError
- TikTok: `app/connectors/tiktok.py` (registered as "tiktok") — stub, always raises ConnectorNotConfiguredError

**Evidence:** `app/core/config.py:47-54` defines the credential variables with empty defaults. Env files confirm all empty.

**Important:** Meta and TikTok connectors are deliberately stubs that raise `ConnectorNotConfiguredError` with requirement text describing that approval/vetting is required. No scraping is attempted (correct per design).

## 4. Classification

| Provider | Status | Root cause | Required action |
|----------|--------|------------|----------------|
| Al Jazeera RSS | ✅ OPERATIONAL | None | None |
| GDELT | ⚠️ DEGRADED | Rate limit (1/24h) | Tune interval (P0/P2) |
| NewsAPI | ❌ BROKEN | `NEWSAPI_KEY` empty | Configure (env var) |
| X | ❌ UNCONFIGURED | `X_BEARER_TOKEN` empty | Configure |
| YouTube | ❌ UNCONFIGURED | `YOUTUBE_API_KEY` empty | Configure |
| Reddit | ❌ UNCONFIGURED | `REDDIT_CLIENT_ID`/`REDDIT_CLIENT_SECRET` empty | Configure |
| Telegram | ❌ UNCONFIGURED | `TELEGRAM_BOT_TOKEN` empty | Configure |
| Meta | ❌ UNCONFIGURED | `META_ACCESS_TOKEN` empty; approval required | Reject in roadmap (P0) |
| TikTok | ❌ UNCONFIGURED | `TIKTOK_ACCESS_TOKEN` empty; vetting required | Reject in roadmap (P0) |
