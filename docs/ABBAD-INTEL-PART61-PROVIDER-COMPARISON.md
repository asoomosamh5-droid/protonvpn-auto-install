# ABBAD-INTEL PART61 — Provider Comparison

## 1. Comparison of Available Providers

Legend: ✅ Operational, ⚠️ Degraded, ❌ Unconfigured/Broken, 🚫 Absent

| # | Provider | Domain | Status | Data Coverage | Reliability (observed) | Auth Complexity | Cost | Best For |
|---|---|---|---|---|---|---|---|---|
| 1 | Al Jazeera RSS | News | ✅ Operational | High (Arabic local) | High (394 articles, 0 failures) | None | Free | Core news |
| 2 | GDELT | News | ⚠️ Degraded | High (global wires) | Medium (60 articles, rate limit 1/24h) | None | Free | Global news |
| 3 | NewsAPI | News | ❌ Unconfigured | Medium (headlines/everything) | N/A (0 articles) | Low (1 key) | Free tier | International headlines |
| 4 | X (Twitter API) | Social | ❌ Unconfigured | Medium (posts, search) | N/A (0 posts) | Medium (1 token) | Free tier | Real-time social |
| 5 | YouTube | Social | ❌ Unconfigured | Medium (videos, channels) | N/A (0 videos) | Low (1 key) | Free tier | Video/social |
| 6 | Reddit | Social | ❌ Unconfigured | Medium (posts, subreddits) | N/A (0 posts) | Medium (OAuth2 creds) | Free | Reddit community |
| 7 | Telegram | Social | ❌ Unconfigured | Medium (channels, posts) | N/A (0 posts) | Low (bot token) | Free | Messaging channels |
| 8 | Meta (FB/IG) | Social | ❌ Unconfigured (stub) | Medium (graph data) | N/A (0 posts) | High (OAuth2 + app review) | Free / Paid | Social graph |
| 9 | TikTok | Social | ❌ Unconfigured (stub) | Medium (research API) | N/A (0 posts) | High (OAuth2 + vetting) | Free / Paid | Short video |
| 10 | Gazetteer | Maps | ✅ Operational | Low (city/country seed) | High | None | Free | Built-in geocoding |
| 11 | Nominatim | Maps | ❌ Not configured | High (global) | N/A | None (policy) | Free | Global geocoding |
| 12 | Satellite (Copernicus/Sentinel) | Satellite | ❌ Not configured | High (imagery) | N/A | Medium (free registration) | Free | Earth observation |
| 13 | Satellite (NASA Earthdata) | Satellite | ❌ Not configured | High (imagery) | N/A | Medium (OAuth2) | Free | Earth observation |
| 14 | Satellite (USGS) | Satellite | ❌ Not configured | Medium (datasets) | N/A | Varies | Free / Paid | Earth observation |
| 15 | Cameras (ONVIF/JSON) | Camera | ❌ Not configured | Medium (public cams) | N/A | Varies | Varies | Traffic/City |
| 16 | OpenAI-compatible | AI | ❌ Unconfigured | High (chat, reasoning) | N/A (0 jobs) | Medium (API key) | Paid | Advanced AI |
| 17 | Ollama (local) | AI | ❌ Not configured | Medium (local LLM) | N/A (0 jobs) | None (local) | Free | Local AI |
| 18 | WeatherAPI.com | Weather | 🚫 Absent | Medium (global) | N/A | Low (key) | Free tier | Weather enrichment |
| 19 | OpenSky / MarineTraffic | Maritime | 🚫 Absent | Medium (AIS) | N/A | Varies | Free / Paid | Maritime |
| 20 | OpenSky / FlightAware | Aviation | 🚫 Absent | Medium (flights) | N/A | Varies | Free / Paid | Aviation |
| 21 | GDACS / USGS Quakes | Public Safety | 🚫 Absent | Low (alerts) | N/A | None (public) | Free | Disaster alerts |

## 2. Category Comparison

| Dimension | News APIs (Al Jazeera, GDELT, NewsAPI) | Social APIs (X, YouTube, Reddit, Telegram, Meta, TikTok) | Maps/Satellite/Camera | AI APIs (OpenAI, Ollama) | Enrichment (Weather, Maritime, Aviation, Safety) |
|---|---|---|---|---|---|
| **Auth required** | None (RSS, GDELT); 1 key (NewsAPI) | 1–2 creds (most); app review/vetting (Meta, TikTok) | Varies (sat/cam implementations) | 1 key (OpenAI); none (Ollama local) | Varies |
| **Coverage breadth** | Moderate | Moderate | Narrow (architecture only) | Narrow (2 impls) | None |
| **Local availability** | Local (Al Jazeera) | None | Gazetter local only | Ollama local (but disabled) | None |
| **Rate limits observed** | Al Jazeera: none (self-fed); GDELT: 1 req/5s (429) | Unknown (unconfigured) | N/A | N/A | N/A |
| **Failure modes** | GDELT: 429 (1/24h) | All: not configured (0 articles) | All: not configured | All: not configured | None implemented |
| **Implementation maturity** | Mature (rss.py, gdelt.py, newsapi.py all complete) | Mature (x/youtube/reddit/telegram complete; meta/tiktok stubs) | Interface only (ABC) | Mature (2 providers complete) | None |

## 3. Recommended Provider Set (per domain)

| Domain | Recommended set | Rationale |
|---|---|---|
| News | Al Jazeera RSS (keep) + GDELT (repair interval) + NewsAPI (configure) | Local Arabic coverage + global wires + international headlines |
| Social | X (configure) + Telegram (configure) + Reddit (configure) + YouTube (configure) | Broad real-time social; Meta/TikTok deferred (approval) |
| Maps | Gazetteer (keep) + Nominatim (configure) | Local determinism + global coverage |
| Satellite | Copernicus/Sentinel Hub (free) | Free earth observation data |
| Camera | ONVIF / public CCTV JSON endpoints | Traffic/City visibility |
| AI | OpenAI (configure) | Advanced AI features; Ollama for local option |
| Enrichment | OpenWeatherMap, OpenSky, MarineTraffic, GDACS (implement phase) | Complement core domains |
