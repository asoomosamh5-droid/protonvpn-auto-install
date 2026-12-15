# ABBAD-INTEL PART61 — Complete API Inventory

## 1. Executive Summary

Comprehensive read-only audit of every external API, service, provider, connector, and integration required by ABBAD INTEL. Based on backend source code (connector modules, config, geocoding providers, AI providers, satellite/camera architectures), database state, runtime environment variables, and frontend feature mapping.

**Total integrations discovered: 19**
- **P0 (Critical path): 9** — News: 3, Social: 6
- **P1 (Intelligence): 6** — Maps/Geocoding: 2, Satellite: 1, Camera: 1, AI: 2
- **P2 (Enrichment): 0 implemented** — Weather, Maritime, Aviation, Public Safety, Web Search: 0
- **Absent/Not Implemented: 4+** — Weather, Maritime, Aviation, Public Safety, Web Search

**Operational status:**
| Status | Count | Examples |
|--------|-------|----------|
| ✅ Operational | 2 | Al Jazeera RSS, Gazetteer |
| ⚠️ Degraded | 1 | GDELT (rate limited) |
| ❌ Unconfigured | 11 | NewsAPI, X, YouTube, Reddit, Telegram, Meta, TikTok, Nominatim, OpenAI, Ollama, Satellites, Cameras |
| 🚫 Absent | 5 | Weather, Maritime, Aviation, Public Safety, Web Search |

---

## 2. Master Inventory Table

| # | Category | Provider | Current Status | Implementation | Credentials | Auth Type | Data Coverage | Rate Limits | Cost | Licensing | Priority | Recommendation |
|---|----------|----------|----------------|----------------|-------------|-----------|---------------|-------------|------|-----------|----------|----------------|
| 1 | News | Al Jazeera RSS | ✅ OPERATIONAL | `rss.py` (feedparser) | None | None | Arabic news, ~394 articles | None (self-hosted feed) | Free | Feed TOS | P0 | **KEEP** |
| 2 | News | GDELT | ⚠️ DEGRADED | `gdelt.py` (httpx) | None | Public API | Global events, 60 articles | ~1 req/5s (429) | Free | GDELT TOS | P0 | **REPAIR** (tune interval) |
| 3 | News | NewsAPI | ❌ UNCONFIGURED | `newsapi.py` (httpx) | `NEWSAPI_KEY` | API Key | Top headlines/everything | 100-500 req/day | Free tier / Paid | NewsAPI TOS | P0 | **CONFIGURE** |
| 4 | Social | X (Twitter) | ❌ UNCONFIGURED | `x.py` (httpx) | `X_BEARER_TOKEN` | Bearer Token | Recent search, 100/tweet | 450 req/15min (v2 Essential) | Free tier / Paid | X Developer TOS | P0 | **CONFIGURE** |
| 5 | Social | YouTube | ❌ UNCONFIGURED | `youtube.py` (httpx) | `YOUTUBE_API_KEY` | API Key | Search, videos, channels | 10k units/day | Free | YouTube API TOS | P0 | **CONFIGURE** |
| 6 | Social | Reddit | ❌ UNCONFIGURED | `reddit.py` (httpx) | `REDDIT_CLIENT_ID`, `REDDIT_CLIENT_SECRET` | OAuth2 client_credentials | Subreddit search, posts | 60 req/min (app-only) | Free | Reddit API TOS | P0 | **CONFIGURE** |
| 7 | Social | Telegram | ❌ UNCONFIGURED | `telegram.py` (httpx) | `TELEGRAM_BOT_TOKEN` | Bot Token | getUpdates (public channels) | 30 req/s (per bot) | Free | Telegram Bot API TOS | P0 | **CONFIGURE** |
| 8 | Social | Meta (FB/IG) | ❌ UNCONFIGURED | `meta.py` (stub) | `META_ACCESS_TOKEN` | OAuth2 + App Review | Graph API (permission-gated) | Variable | Free / Paid | Meta Platform TOS | P0 | **REJECT** (requires approval) |
| 9 | Social | TikTok | ❌ UNCONFIGURED | `tiktok.py` (stub) | `TIKTOK_ACCESS_TOKEN` | OAuth2 + Approval | Research/Display API (vetting) | Variable | Free / Paid | TikTok Developer TOS | P0 | **REJECT** (requires vetting) |
| 10 | Maps | Gazetteer | ✅ OPERATIONAL | `geocoding/providers.py` (local) | None | None | Cities/countries from seed | Unlimited | Free | Internal | P0 | **KEEP** |
| 11 | Maps | Nominatim (OSM) | ❌ UNCONFIGURED | `geocoding/providers.py` (httpx) | `ENABLE_NOMINATIM`, `NOMINATIM_USER_AGENT` | None (policy-based) | Global geocoding/reverse | 1 req/s (policy) | Free | OSM Nominatim TOS | P1 | **CONFIGURE** |
| 12 | Satellite | Copernicus/Sentinel | ❌ UNCONFIGURED | `satellites/provider.py` (interface) | TBD (OAuth2/Creds) | OAuth2/API Key | Sentinel-1/2/3 imagery | Variable | Free (Copernicus) | Copernicus TOS | P1 | **IMPLEMENT** |
| 13 | Satellite | NASA Earthdata | ❌ UNCONFIGURED | `satellites/provider.py` (enum) | TBD | OAuth2/Earthdata Login | MODIS, VIIRS, Landsat | Variable | Free | NASA TOS | P1 | **IMPLEMENT** |
| 14 | Camera | Traffic/City | ❌ UNCONFIGURED | `cameras/provider.py` (interface) | TBD | Various | ONVIF/JSON feeds, public cams | Variable | Varies | Varies | P1 | **IMPLEMENT** |
| 15 | AI | OpenAI-compatible | ❌ UNCONFIGURED | `ai/providers.py` (httpx) | `OPENAI_API_KEY`, `OPENAI_BASE_URL` | Bearer Token | Chat, JSON, embeddings | RPM/TPM limits | Paid | OpenAI TOS | P1 | **CONFIGURE** |
| 16 | AI | Ollama (local) | ❌ UNCONFIGURED | `ai/providers.py` (httpx) | `OLLAMA_ENABLED`, `OLLAMA_BASE_URL` | None (local) | Local LLMs (llama3, etc.) | Hardware-bound | Free | Model licenses | P1 | **CONFIGURE** |
| 17 | Weather | — | 🚫 ABSENT | — | — | — | — | — | — | — | P2 | **IMPLEMENT** |
| 18 | Maritime | — | 🚫 ABSENT | — | — | — | — | — | — | — | P2 | **IMPLEMENT** |
| 18 | Aviation | — | 🚫 ABSENT | — | — | — | — | — | — | — | P2 | **IMPLEMENT** |
| 19 | Public Safety | — | 🚫 ABSENT | — | — | — | — | — | — | — | P2 | **IMPLEMENT** |
| 20 | Web Search | — | 🚫 ABSENT | — | — | — | — | — | — | — | P2 | **IMPLEMENT** |

---

## 3. Implementation Paths (File References)

| Provider | Connector/File | Key Symbols | DB Models | API Endpoints |
|----------|----------------|-------------|-----------|---------------|
| Al Jazeera RSS | `app/connectors/rss.py:RSSConnector` | `fetch()`, `normalize()`, `health_check()` | `NewsSource` (type=rss) | `/api/v1/sources` |
| GDELT | `app/connectors/gdelt.py:GDELTConnector` | `fetch()` with 5× retry, `normalize()` | `NewsSource` (type=gdelt) | `/api/v1/sources` |
| NewsAPI | `app/connectors/newsapi.py:NewsAPIConnector` | `_key()`, `fetch()`, `normalize()` | `NewsSource` (type=newsapi) | `/api/v1/sources` |
| X | `app/connectors/x.py:XConnector` | `_token()`, `fetch()`, `normalize()` | `NewsSource` (type=x) | `/api/v1/sources` |
| YouTube | `app/connectors/youtube.py:YouTubeConnector` | `_key()`, `fetch()`, `normalize()` | `NewsSource` (type=youtube) | `/api/v1/sources` |
| Reddit | `app/connectors/reddit.py:RedditConnector` | `_creds()`, `_access_token()`, `fetch()` | `NewsSource` (type=reddit) | `/api/v1/sources` |
| Telegram | `app/connectors/telegram.py:TelegramConnector` | `_token()`, `_api()`, `fetch()` | `NewsSource` (type=telegram) | `/api/v1/sources` |
| Meta | `app/connectors/meta.py:MetaConnector` | `_token()`, `fetch()` raises NOT CONFIGURED | `NewsSource` (type=meta) | `/api/v1/sources` |
| TikTok | `app/connectors/tiktok.py:TikTokConnector` | `_token()`, `fetch()` raises NOT CONFIGURED | `NewsSource` (type=tiktok) | `/api/v1/sources` |
| Gazetteer | `app/services/geocoding/providers.py:GazetteerProvider` | `geocode()`, `configured=True` | — | `/api/v1/geo/*` |
| Nominatim | `app/services/geocoding/providers.py:NominatimProvider` | `geocode()`, `reverse_geocode()`, `configured=ENABLE_NOMINATIM` | — | `/api/v1/geo/*` |
| Satellites | `app/services/satellites/provider.py:SatelliteProvider` | `search()`, `check_health()`, `configured` | `SatelliteScene`, `SatelliteSource` | `/api/v1/satellites/*` |
| Cameras | `app/services/cameras/provider.py:CameraProvider` | `get_cameras()`, `check_health()`, `configured` | `Camera`, `CameraSource` | `/api/v1/cameras/*` |
| OpenAI | `app/ai/providers.py:OpenAICompatibleProvider` | `chat()`, `chat_json()`, `health_check()`, `configured` | — | `/api/v1/ai/*` |
| Ollama | `app/ai/providers.py:OllamaProvider` | `chat()`, `chat_json()`, `health_check()`, `configured` | — | `/api/v1/ai/*` |

---

## 4. Credentials Matrix (Env Vars)

| Env Variable | Config Path | Required By | Status | Notes |
|--------------|-------------|-------------|--------|-------|
| `NEWSAPI_KEY` | `settings.newsapi_key` | NewsAPI | EMPTY | `.env.production.local` only |
| `X_BEARER_TOKEN` | `settings.x_bearer_token` | X | EMPTY | `.env.production.local` only |
| `REDDIT_CLIENT_ID` | `settings.reddit_client_id` | Reddit | EMPTY | |
| `REDDIT_CLIENT_SECRET` | `settings.reddit_client_secret` | Reddit | EMPTY | |
| `YOUTUBE_API_KEY` | `settings.youtube_api_key` | YouTube | EMPTY | |
| `TELEGRAM_BOT_TOKEN` | `settings.telegram_bot_token` | Telegram | EMPTY | |
| `META_ACCESS_TOKEN` | `settings.meta_access_token` | Meta | EMPTY | |
| `TIKTOK_ACCESS_TOKEN` | `settings.tiktok_access_token` | TikTok | EMPTY | |
| `OPENAI_API_KEY` | `settings.openai_api_key` | OpenAI | EMPTY | |
| `OPENAI_BASE_URL` | `settings.openai_base_url` | OpenAI | DEFAULT | Default: `https://api.openai.com/v1` |
| `OLLAMA_ENABLED` | `settings.ollama_enabled` | Ollama | FALSE | |
| `OLLAMA_BASE_URL` | `settings.ollama_base_url` | Ollama | DEFAULT | Default: `http://localhost:11434` |
| `AI_PROVIDER` | `settings.ai_provider` | AI Router | DEFAULT | Default: `auto` |
| `ENABLE_NOMINATIM` | `getattr(settings, "enable_nominatim", False)` | Nominatim | FALSE | Not in Settings class |
| `NOMINATIM_BASE_URL` | `getattr(settings, "nominatim_base_url", ...)` | Nominatim | DEFAULT | Default: `https://nominatim.openstreetmap.org` |
| `NOMINATIM_USER_AGENT` | `getattr(settings, "nominatim_user_agent", ...)` | Nominatim | DEFAULT | Default: `ABBAD-INTEL/0.1` |
| `GDELT_BASE_URL` | `settings.gdelt_base_url` | GDELT | DEFAULT | Default: GDELT DOC 2.0 API |

---

## 5. Classification Summary

| Classification | Count | Integrations |
|----------------|-------|--------------|
| ✅ OPERATIONAL | 2 | Al Jazeera RSS, Gazetteer |
| ⚠️ DEGRADED | 1 | GDELT |
| ❌ UNCONFIGURED (connector exists) | 9 | NewsAPI, X, YouTube, Reddit, Telegram, Meta, TikTok, Nominatim, OpenAI, Ollama, Satellites, Cameras |
| 🚫 ABSENT (no implementation) | 5 | Weather, Maritime, Aviation, Public Safety, Web Search |

---

## 6. Actionable Next Steps (from inventory)

1. **P0:** Configure NewsAPI (single env var) → unlocks international coverage
2. **P0:** Tune GDELT `collect_interval_seconds` from 900 → 1800+ to reduce 429
3. **P0:** Configure X, YouTube, Reddit, Telegram (each 1-2 env vars) → social intelligence
3. **P1:** Enable Nominatim (`ENABLE_NOMINATIM=true`) → global geocoding
4. **P1:** Implement satellite provider (Copernicus/Sentinel Hub) → Earth observation
5. **P1:** Implement camera provider (ONVIF/JSON) → traffic/city cameras
5. **P1:** Configure OpenAI or Ollama → AI features (summarization, clustering, chat)
6. **P2:** Add weather, maritime, aviation, public safety integrations → enrichment

---

## 7. Verification Status

- All backend source files inspected (`app/connectors/*.py`, `app/services/geocoding/providers.py`, `app/services/satellites/provider.py`, `app/services/cameras/provider.py`, `app/ai/providers.py`, `app/core/config.py`)
- Database state verified (`news_sources`, `satellite_scenes`, `cameras`)
- Runtime env vars listed (names only, from `.env` and `.env.production.local`)
- Frontend pages mapped (`intel-map.tsx`, `social-feed.tsx`, `ai-center.tsx`, `media-gallery.tsx`)
- No code changes, no `.env` modifications, no API calls made