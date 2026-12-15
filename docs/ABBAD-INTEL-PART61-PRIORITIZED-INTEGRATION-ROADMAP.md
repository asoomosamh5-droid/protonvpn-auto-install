# ABBAD-INTEL PART61 — Prioritized Integration Roadmap

## 1. Priority Framework

| Priority | Definition | Timeline | Criteria |
|---|---|---|---|
| **P0 — Critical Path** | Unblock core intelligence pipeline | Immediate (Week 1–2) | Revenue/ops critical; existing code; 1–2 env vars; no external approval |
| **P1 — Intelligence Expansion** | Add strategic capabilities | Short-term (Week 3–6) | High value; implementation/config needed; low-moderate external dependency |
| **P2 — Enrichment & Advanced** | Competitive differentiation | Medium-term (Month 2–3) | New implementation; moderate cost/complexity; long-term value |

## 2. P0 — Critical Path (Week 1–2)

| # | Action | Provider | Effort | Dependencies | Outcome | Blockers |
|---|---|---|---|---|---|---|
| P0-1 | Set `NEWSAPI_KEY` in `.env.production.local` | NewsAPI | 5 min | Register at newsapi.org | +100–500 req/day international headlines | None |
| P0-2 | Tune GDELT `collect_interval_seconds` from 900 → 1800+ | GDELT | 5 min | Env var / DB config | Eliminate 429 rate limit (1 failed job/24h → 0) | None |
| P0-3 | Set `X_BEARER_TOKEN` in `.env.production.local` | X | 10 min | Create X Dev App (Basic tier) | +X recent search, social intelligence | X Dev portal (minutes) |
| P0-4 | Set `TELEGRAM_BOT_TOKEN` in `.env.production.local` | Telegram | 5 min | BotFather creation | +Telegram channels, alerts | None |
| P0-5 | Set `REDDIT_CLIENT_ID` + `REDDIT_CLIENT_SECRET` | Reddit | 10 min | Create Reddit app (script type) | +Subreddit monitoring | None |
| P0-6 | Set `YOUTUBE_API_KEY` in `.env.production.local` | YouTube | 5 min | Google Cloud console | +YouTube video search | Google Cloud (minutes) |
| P0-7 | Set `OPENAI_API_KEY` in `.env.production.local` | OpenAI | 5 min | OpenAI account | +AI chat, summarization, clustering | None |
| P0-8 | Set `ENABLE_NOMINATIM=true` in env | Nominatim | 5 min | None | +Global geocoding + reverse | None |

**P0 Totals:** 8 actions, ~50 minutes config, 0 code changes, 0 approvals

## 3. P1 — Intelligence Expansion (Week 3–6)

| # | Action | Provider | Effort | Dependencies | Outcome |
|---|---|---|---|---|---|
| P1-1 | Implement Copernicus/Sentinel Hub provider | Satellite | 2–3 days | Register Copernicus Data Space | Earth observation imagery search |
| P1-2 | Implement CameraProvider (ONVIF/JSON) | Camera | 3–5 days | Identify public camera feeds | Traffic/city camera visibility |
| P1-3 | Enable Ollama (local LLM) | AI | 30 min | GPU/CPU server with Ollama + models | Local AI fallback, privacy |
| P1-4 | Add additional RSS sources (Reuters, AP, BBC, DW) | News | 20 min each | Find feed URLs, add to `news_sources` | Broader news coverage |
| P1-5 | Add Gazetteer seeds (more cities/countries) | Maps | 1 hr | Extend `app/services/geo_seed.py` | Better local geocoding coverage |
| P1-6 | Implement map tile fallback (OpenStreetMap / CartoDB) | Maps | 2–3 days | Frontend tile source config | Tile layer for `intel-map.tsx` |

## 4. P2 — Enrichment & Advanced (Month 2–3)

| # | Action | Provider | Effort | Dependencies | Outcome |
|---|---|---|---|---|---|
| P2-1 | Implement Weather API (OpenWeatherMap) | Weather | 2–3 days | API key | Weather alerts, current/forecast |
| P2-2 | Implement Maritime AIS (MarineTraffic / OpenSky) | Maritime | 3–5 days | API key / registration | Vessel tracking, port intelligence |
| P2-3 | Implement Aviation ADS-B (OpenSky Network) | Aviation | 2–3 days | Registration (free non-commercial) | Flight tracking, airport status |
| P2-4 | Implement Public Safety (GDACS, USGS Quakes, NASA EONET) | Public Safety | 3–5 days | Public feeds (free) | Disaster/emergency alerts |
| P2-5 | Implement Web Search (Bing/SerpAPI) | Web Search | 2–3 days | API key | OSINT search enrichment |
| P2-6 | Implement PDF/Document parsing | Document | 2–3 days | Library selection (pdfplumber, etc.) | Document intelligence |
| P2-7 | Implement Vector search (pgvector / Qdrant) | Vector Search | 2–3 days | DB extension / service | Semantic search, RAG |

## 5. Dependency Graph

```
P0-2 (GDELT interval) ──┐
                        ├──→ Unblocks P1-1, P1-2 (clean pipeline)
P0-1 (NewsAPI key) ─────┤
P0-3 (X token) ─────────┤
P0-4 (Telegram) ────────┤
P0-5 (Reddit) ──────────┤
P0-6 (YouTube) ─────────┤
P0-7 (OpenAI) ──────────┤
P0-8 (Nominatim) ───────┘

P1-4 (RSS sources) ──────→ Extends news coverage
P1-5 (Gazetteer seeds) ──→ Improves geocoding
P1-6 (Map tiles) ────────→ Enables intel-map.tsx tiles

P2 all ──────────────────→ Independent enrichment (can parallelize)
```

## 6. Cost Estimate (Annual)

| Tier | Monthly Cost | Annual Cost | Notes |
|---|---|---|---|
| P0 (all free tiers) | $0 | $0 | NewsAPI free (100/day), X free, Telegram free, Reddit free, YouTube free, OpenAI pay-per-use (~$20–100/mo if active) |
| P1 (Satellite/Camera) | $0–$50 | $0–$600 | Copernicus free; Camera feeds free; Ollama hardware only |
| P2 (Enrichment) | $0–$200 | $0–$2,400 | WeatherAPI free tier; MarineTraffic paid; OpenSky free; GDACS free |
| **Total estimated (P0+P1)** | **$0–$50** | **$0–$600** | Conservative |

## 7. Risk Assessment

| Risk | Impact | Likelihood | Mitigation |
|---|---|---|---|
| X API rate limits change | Medium | Medium | Use free tier carefully; monitor 429 |
| Meta/TikTok approval delays | Low | High (if attempted) | Deferred to P2 or rejected |
| OpenAI cost overrun | High | Low | Set budget alerts; use `AI_MAX_TOKENS` |
| Copernicus API changes | Medium | Low | Use stable STAC/OGC APIs |
| Camera feed instability | Medium | Medium | Health checks; graceful degradation |

## 8. Go/No-Go Decision Points

| Decision | Criteria | Timeline |
|---|---|---|
| P0 complete? | All 8 env vars set, 0 failed jobs/24h | End of Week 2 |
| P1 start? | P0 complete; backend healthy | Week 3 |
| Satellite implementation? | P0 complete; Copernicus registered | Week 3–4 |
| Camera implementation? | P0 complete; public feeds identified | Week 4–5 |
| P2 start? | P1 satellite/camera healthy | Month 2 |

## 9. Summary

| Phase | Actions | Code Changes | Config Changes | New Implementations | Approvals Needed | Est. Completion |
|---|---|---|---|---|---|---|
| P0 | 8 | 0 | 8 env vars | 0 | 0 | Week 2 |
| P1 | 6 | 3 (sat, camera, tiles) | 2–3 env vars | 3 | 1 (Copernicus) | Week 6 |
| P2 | 7 | 7 (new connectors) | 7+ env vars | 7 | 4–5 | Month 3 |

**Recommendation:** Execute P0 immediately (config-only, highest ROI). P1 and P2 require development capacity.
