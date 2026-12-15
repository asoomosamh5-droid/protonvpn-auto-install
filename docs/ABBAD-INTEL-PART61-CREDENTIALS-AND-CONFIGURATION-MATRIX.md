# ABBAD-INTEL PART61 — Credentials and Configuration Matrix

## 1. Executive Summary

Complete credential and configuration matrix for all 19 discovered integrations. All values redacted (status only). PART61 was read-only — no `.env` modifications performed.

## 2. Environment Variables Matrix

| Variable Name | Config Field | File | Status | Used By |
|---|---|---|---|---|
| `NEWSAPI_KEY` | `settings.newsapi_key` | `.env.production.local` | EMPTY | NewsAPI connector |
| `X_BEARER_TOKEN` | `settings.x_bearer_token` | `.env.production.local` | EMPTY | X connector |
| `REDDIT_CLIENT_ID` | `settings.reddit_client_id` | `.env.production.local` | EMPTY | Reddit connector |
| `REDDIT_CLIENT_SECRET` | `settings.reddit_client_secret` | `.env.production.local` | EMPTY | Reddit connector |
| `YOUTUBE_API_KEY` | `settings.youtube_api_key` | `.env.production.local` | EMPTY | YouTube connector |
| `TELEGRAM_BOT_TOKEN` | `settings.telegram_bot_token` | `.env.production.local` | EMPTY | Telegram connector |
| `META_ACCESS_TOKEN` | `settings.meta_access_token` | `.env.production.local` | EMPTY | Meta connector |
| `TIKTOK_ACCESS_TOKEN` | `settings.tiktok_access_token` | `.env.production.local` | EMPTY | TikTok connector |
| `OPENAI_API_KEY` | `settings.openai_api_key` | `.env.production.local` | EMPTY | OpenAI provider |
| `OPENAI_BASE_URL` | `settings.openai_base_url` | `.env.production.local` | DEFAULT | OpenAI provider (default: `https://api.openai.com/v1`) |
| `OLLAMA_ENABLED` | `settings.ollama_enabled` | `.env.production.local` | `false` | Ollama provider |
| `OLLAMA_BASE_URL` | `settings.ollama_base_url` | `.env.production.local` | DEFAULT | Ollama provider (default: `http://localhost:11434`) |
| `AI_PROVIDER` | `settings.ai_provider` | `.env.production.local` | DEFAULT (`auto`) | AI router |
| `ENABLE_NOMINATIM` | `getattr(settings, "enable_nominatim", False)` | NOT IN SETTINGS | NOT SET | NominatimProvider (not in Settings class) |
| `NOMINATIM_BASE_URL` | `getattr(settings, "nominatim_base_url", ...)` | NOT IN SETTINGS | DEFAULT | NominatimProvider |
| `NOMINATIM_USER_AGENT` | `getattr(settings, "nominatim_user_agent", ...)` | NOT IN SETTINGS | DEFAULT | NominatimProvider |
| `GDELT_BASE_URL` | `settings.gdelt_base_url` | `.env.production.local` | DEFAULT | GDELT connector |
| `SECRET_KEY` | `settings.secret_key` | `.env.production.local` | REDACTED | JWT signing |

## 3. Configuration Paths

| Config | Path | Type |
|---|---|---|
| Provider API keys (NewsAPI, X, Reddit, YouTube, Telegram, Meta, TikTok, OpenAI) | `backend/app/core/config.py:42-61` (`Settings` class) → env vars → Pydantic settings | Runtime env |
| Geocoding opt-in (`enable_nominatim`, `nominatim_base_url`, `nominatim_user_agent`) | `backend/app/services/geocoding/providers.py` via `getattr(settings, ...)` — NOT defined in Settings class | Runtime env (if present) |
| Satellite provider credentials | `backend/app/services/satellites/provider.py`: `_env_config()` reading env vars (specific names TBD) | Runtime env (future) |
| Camera provider credentials | `backend/app/services/cameras/provider.py`: env-based (specific implementation pending) | Runtime env (future) |
| News source activation | `news_sources.is_active` (DB) | Database |
| Source-level config | `news_sources.config` (JSONB) | Database |
| Connector sources (social feeds) | `app/api/v1/social.py` endpoint reports per-platform `configured` flags | Runtime status |

## 4. Registration / Approval Requirements

| Provider | Registration Required | Approval Process | Timeline | Cost |
|----------|----------------------|------------------|----------|------|
| NewsAPI | Yes (newsapi.org) | None (instant key) | Minutes | Free tier (100 req/day) |
| X | Yes (developer.x.com) | App creation, no vetting for Basic tier | Minutes | Free tier present |
| YouTube | Yes (Google Cloud) | API key creation | Minutes | Free (10k units/day) |
| Reddit | Yes (reddit.com/prefs/apps) | App creation (script type) | Minutes | Free |
| Telegram | Yes (BotFather) | Bot creation | Minutes | Free |
| Meta | Yes (developers.facebook.com) | **App Review required** (permissions review) | Days–weeks | Free / Paid |
| TikTok | Yes (developers.tiktok.com) | **Vetting required** (Research API) | Days–weeks | Free / Paid |
| OpenAI | Yes (platform.openai.com) | None (instant key) | Seconds | Paid (usage-based) |
| Nominatim | No (public) | None | N/A | Free (1 req/s policy) |
| Copernicus | Yes (Copernicus Data Space) | Registration | Minutes | Free |
| NASA Earthdata | Yes (earthdata.nasa.gov) | Free registration | Minutes | Free |

## 5. Credential Security

- All `.env` files are outside the repository root scope; secrets never committed to git in this audit (verified: no `.env` values printed)
- `settings.py` ensures `SECRET_KEY` has a development fallback only; production `.env.production.local` overrides
- Frontend `NEXT_PUBLIC_API_URL` is public-facing; all API keys remain server-side only (verified: frontend `next.config.js` rewrites `/api/v1/*` → backend without key exposure)
- No secrets were printed, logged, or modified during PART61

## 6. Summary

| Credential Status | Count |
|---|---|
| EMPTY (not configured) | 10 (NEWSAPI_KEY, X_BEARER_TOKEN, REDDIT_CLIENT_ID, REDDIT_CLIENT_SECRET, YOUTUBE_API_KEY, TELEGRAM_BOT_TOKEN, META_ACCESS_TOKEN, TIKTOK_ACCESS_TOKEN, OPENAI_API_KEY, + `ENABLE_NOMINATIM=false`) |
| DEFAULT (usable without config) | 4 (OPENAI_BASE_URL, OLLAMA_BASE_URL, AI_PROVIDER, GDELT_BASE_URL) |
| NOT IN SETTINGS (dynamic getattr) | 3 (ENABLE_NOMINATIM, NOMINATIM_BASE_URL, NOMINATIM_USER_AGENT) |
| PRESENT as features-off flags | 1 (OLLAMA_ENABLED=false) |
