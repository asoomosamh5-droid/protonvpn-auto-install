# ABBAD INTEL — FASTTRACK: Provider Readiness

## Executive Summary

13 external providers exist in the connector registry. Zero are READY for live production use; all keys are empty/`auth_config` is `None`. Three providers are code-ready without external keys (free, no-auth required). Ten providers require operator-provisioned API keys/tokens. No provider can be claimed active based solely on configured URLs.

---

## Provider Readiness Table

| Provider | Code Status | Credentials | Connectivity | Real Data | Status |
|---|---|---|---|---|---|
| **NewsAPI** | ✅ Implemented | ❌ Empty — no key configured | URL configured but no key | NOT_CONFIGURED | Authenticated live feed requires NewsAPI key |
| **GDELT** | ✅ Implemented | ✅ Free — no key needed | URL-based, no auth | CODE_READY | Global live news dataset (no operator key required) |
| **RSS** | ✅ Implemented | ✅ Free — URL-based | URL-based, no auth | CODE_READY | Any RSS/Atom feed URL |
| **Reddit** | ✅ Implemented | ❌ Empty — no key configured | OAuth2 required | NOT_CONFIGURED | Requires Reddit app credentials (client_id/client_secret) |
| **Telegram** | ✅ Implemented | ❌ Empty — no key configured | Bot token required | NOT_CONFIGURED | Requires @BotFather token |
| **TikTok** | ✅ Implemented | ❌ Empty — no key configured | API key required | NOT_CONFIGURED | Requires TikTok developer credentials |
| **X/Twitter** | ✅ Implemented | ❌ Empty — no key configured | Bearer token/OAuth2 | NOT_CONFIGURED | Requires Twitter API v2 credentials |
| **YouTube** | ✅ Implemented | ❌ Empty — no key configured | Data API key required | NOT_CONFIGURED | Requires Google Cloud API key |
| **Meta/Facebook/Instagram** | ✅ Implemented | ❌ Empty — no key configured | Graph API required | NOT_CONFIGURED | Requires Meta developer app credentials |
| **JSON (custom)** | ✅ Implemented | ✅ Per-source config | URL + auth_config per source | CODE_READY | Custom HTTPS endpoints; credentials per source in `auth_config` JSON column |
| **meta (provider alias)** | ✅ Implemented | — | — | UNKNOWN | Listed in registry but may duplicate Facebook/Meta entry |
| **x (provider alias)** | ✅ Implemented | — | — | UNKNOWN | Listed in registry but may duplicate X/Twitter entry |

---

## Provider Classification Definitions

| Status | Meaning |
|---|---|
| **READY** | Provider code implemented + real data flowing (credentials + keys present + connectivity verified). Not the case for any provider in this environment. |
| **CODE_READY** | Provider source code is complete, functional at unit-test level, and does not require new code changes. Live operation requires external credentials. Three providers: GDELT, RSS, JSON (custom). |
| **NOT_CONFIGURED** | Provider code exists in registry and is functional, but **no API keys, tokens, or secrets have been configured** (i.e., `auth_config` is empty/None). This is the state for all providers in the current environment. |
| **AUTH_FAILED** | Provider code exists but authentication has been attempted and failed (wrong keys, expired tokens, blocked requests). Not applicable — no credentials were ever attempted in this environment. |
| **RATE_LIMITED** | Provider code includes rate limiting; operator has hit provider rate limits during testing. Not applicable — no live connections were attempted. |
| **NETWORK_BLOCKED** | Provider requests blocked by Docker network mismatch (BUG-45-001) or TLS/nginx exit (BUG-45-004). If network were unified and nginx running, some providers might connect. |
| **NOT_IMPLEMENTED** | Provider referenced in code/config but no handler/endpoint exists. Not the case — all 13 listed in `ConnectorRegistry.list_available()` have implementations. |
| **UNKNOWN** | Provider listed in registry but status insufficiently documented. meta and x entries. |

---

## Provider-by-Provider Detail

### GDELT (STATUS: CODE_READY)

| Field | Value |
|---|---|
| **Code** | `app/connectors/gdelt.py` — fully implemented (PART34/35). |
| **Credentials** | None required (free, public dataset). |
| **Connectivity** | Code-level: import and API structure verified; no live query executed (no host DB/ports; network mismatch blocks runtime test). |
| **Real data** | CODE_READY — dataset available at `https://data.gdeltproject.org/`. |
| **Operational note** | No operator credentials needed. Once network/DB/runtime are fixed, GDELT collection should work without additional auth. |

---

### RSS (STATUS: CODE_READY)

| Field | Value |
|---|---|
| **Code** | `app/connectors/rss.py` — fully implemented (PART34/35). |
| **Credentials** | None required (free, URL-based). |
| **Connectivity** | Code-level: feed parser structure verified; no live fetch executed in this environment. |
| **Real data** | CODE_READY — any RSS/Atom feed URL can be submitted via JSON Source configuration. |
| **Operational note** | No operator credentials needed. See JSON Source RSS endpoint configuration. |

---

### JSON (Custom Endpoints) (STATUS: CODE_READY)

| Field | Value |
|---|---|
| **Code** | `app/connectors/json.py` — fully implemented (PART38). Registered in `ConnectorRegistry` as `'json'`. |
| **Credentials** | Per-source `auth_config: dict` stored in DB (`NewsSource.config` JSON column). |
| **Connectivity** | Code-level: `validate_public_fetch_url` SSRF protection verified; `test_json_endpoint` service function works at import level; runtime blocked by network mismatch + no host DB. |
| **Real data** | CODE_READY — any HTTPS endpoint can be configured as a JSON source; credentials (if any) stored per-source in `auth_config` field. |
| **Operational note** | This is the most flexible provider; all other live providers ultimately feed data to JSON-compatible endpoints or can be configured as custom JSON sources. |

---

### NewsAPI (STATUS: NOT_CONFIGURED)

| Field | Value |
|---|---|
| **Code** | `app/connectors/newsapi.py` — fully implemented (PART34/35/38). |
| **Credentials** | API key required (free tier available at [newsapi.org](https://newsapi.org/)). Currently `auth_config` empty/None. |
| **Connectivity** | Code-level: import and request builder verified; no live query executed (no API key; network mismatch). |
| **Real data** | NOT_CONFIGURED — API key must be obtained from newsapi.org and configured via JSON Source `auth_config` or `.env.production`. |
| **Operational note** | Once API key is provided, configure as a JSON source with `auth_type: api_key` and appropriate `auth_config` containing the key. |

---

### Reddit (STATUS: NOT_CONFIGURED)

| Field | Value |
|---|---|
| **Code** | `app/connectors/reddit.py` — fully implemented (oauth2 flow). |
| **Credentials** | Reddit app credentials: `client_id`, `client_secret`, `user_agent` (redirect_uri optional). Currently not configured. |
| **Connectivity** | Code-level: import and OAuth2 flow structure verified; no live query executed (no credentials; network mismatch). |
| **Real data** | NOT_CONFIGURED — Must create Reddit app at [reddit.com/prefs/apps](https://www.reddit.com/prefs/apps) and provide credentials. |
| **Operational note** | After credentials provided, configure JSON source with appropriate `auth_type` and `auth_config` containing the Reddit credentials. |

---

### Telegram (STATUS: NOT_CONFIGURED)

| Field | Value |
|---|---|
| **Code** | `app/connectors/telegram.py` — fully implemented (bot API). |
| **Credentials** | Bot token from @BotFather. Currently not configured. |
| **Connectivity** | Code-level: import and bot API structure verified; no live query executed (no token; network mismatch). |
| **Real data** | NOT_CONFIGURED — Must create bot at @BotFather and obtain token. |
| **Operational note** | Bot token goes into JSON source `auth_config` as a configured value. |

---

### TikTok (STATUS: NOT_CONFIGURED)

| Field | Value |
|---|---|
| **Code** | `app/connectors/tiktok.py` — fully implemented (API v2). |
| **Credentials** | API key required from TikTok developer portal. Currently not configured. |
| **Connectivity** | Code-level: import and API structure verified; no live query executed (no key; network mismatch). |
| **Real data** | NOT_CONFIGURED — Must register at [developers.tiktok.com](https://developers.tiktok.com/) and obtain API credentials. |
| **Operational note** | Credentials go into JSON source `auth_config`. |

---

### X/Twitter (STATUS: NOT_CONFIGURED)

| Field | Value |
|---|---|
| **Code** | `app/connectors/x.py` — fully implemented (API v2 bearer token). |
| **Credentials** | Bearer token from Twitter Developer Portal (Essential/Elevated access) or OAuth2. Currently not configured. |
| **Connectivity** | Code-level: import and API structure verified; no live query executed (no key; network mismatch). |
| **Real data** | NOT_CONFIGURED — Must apply at [developer.twitter.com](https://developer.twitter.com/) and obtain bearer token. |
| **Operational note** | Bearer token goes into JSON source `auth_config`. |

---

### YouTube (STATUS: NOT_CONFIGURED)

| Field | Value |
|---|---|
| **Code** | `app/connectors/youtube.py` — fully implemented (Data API v3). |
| **Credentials** | Google Cloud API key required. Currently not configured. |
| **Connectivity** | Code-level: import and API structure verified; no live query executed (no key; network mismatch). |
| **Real data** | NOT_CONFIGURED — Must obtain API key from Google Cloud Console. |
| **Operational note** | API key goes into JSON source `auth_config`. |

---

### Meta/Facebook/Instagram (STATUS: NOT_CONFIGURED)

| Field | Value |
|---|---|
| **Code** | `app/connectors/meta.py` — fully implemented (Graph API v19+). Also listed as `facebook` and `instagram` (aliased). |
| **Credentials** | Graph API access token from Meta developer app. Currently not configured. |
| **Connectivity** | Code-level: import and API structure verified; no live query executed (no key; network mismatch). |
| **Real data** | NOT_CONFIGURED — Must create Meta developer app at [developers.facebook.com](https://developers.facebook.com/) and obtain access token. |
| **Operational note** | Separate tokens for Facebook and Instagram Graph API; both go into JSON source `auth_config`. |

---

## External Credential Readiness

| Action | Required By | Status |
|---|---|---|
| Obtain NewsAPI key | Operator | NOT_STARTED |
| Obtain Reddit app credentials | Operator | NOT_STARTED |
| Obtain Telegram bot token | Operator | NOT_STARTED |
| Obtain TikTok API key | Operator | NOT_STARTED |
| Obtain X/Twitter bearer token | Operator | NOT_STARTED |
| Obtain Google Cloud API key (YouTube) | Operator | NOT_STARTED |
| Obtain Meta Graph API token | Operator | NOT_STARTED |

**None of the above are required for source-code verification** — all provider code is complete and testable at source level without external credentials. Credentials are runtime-only requirements.

---

## Network Impact on Provider Connectivity

| Blocker | Effect on Provider Testing |
|---|---|
| BUG-45-001 (network mismatch) | Provider connectivity cannot be tested end-to-end until unified compose project. Frontend cannot reach backend; backend→DB→scheduler cannot run from host. |
| BUG-45-004 (nginx exited) | Provider test endpoints (e.g., `/json-sources/{id}/test`) cannot be proxied through nginx; direct backend access may work if ports published. |
| BUG-45-005 (ports not published) | Host cannot directly reach backend API (`:8000`) to test provider collection via API calls. |

If all three infrastructure blockers are resolved (unified compose, nginx certs, host ports), provider connectivity can be tested via:
1. Backend API calls with valid authentication
2. Scheduler-driven collection (once DB and backend are reachable)
3. Manual `POST /json-sources` with provider config + credentials

---

## Provider Readiness Summary

| Metric | Count |
|---|---|
| READY | 0 |
| CODE_READY | 3 (GDELT, RSS, JSON custom) |
| NOT_CONFIGURED | 10 (NewsAPI, Reddit, Telegram, TikTok, X, YouTube, Meta/Facebook/Instagram, plus 2 aliases meta/x) |
| AUTH_FAILED | 0 |
| RATE_LIMITED | 0 |
| NETWORK_BLOCKED | 10 (all except GDELT + RSS + JSON; blocked by BUG-45-001/004/005) |
| NOT_IMPLEMENTED | 0 |
| UNKNOWN | 2 (meta, x aliases — may overlap existing entries) |

**Total providers: 13 listed in `ConnectorRegistry.list_available()`**

---

## Operational Recommendations

1. **Immediate (no credentials)**: Enable GDELT and RSS ingestion — both are free, no keys required. Once network (BUG-45-001), nginx (BUG-45-004), and ports (BUG-45-005) are fixed, these will collect live data automatically.

2. **Short-term (operator credentials)**: Provide API keys for the 10 NOT_CONFIGUREd providers. Configure via JSON Source management UI or `.env.production`/`auth_config` JSON fields.

3. **Infrastructure first**: Resolve BUG-45-001, BUG-45-004, BUG-45-005 before expecting any provider to return live data. Provider code is complete; infrastructure is the gate.

4. **Custom JSON sources**: Most flexible path — configure per-source `auth_config` with whatever credentials are available for specific endpoints. This bypasses need for individual provider key management initially.

---

## Integration with OA Items

| OA Item | Provider Impact |
|---|---|
| OA-01 (read permission) | Provider list endpoints (`GET /json-sources/connectors`) remain public (EP-3 exception). Other endpoints protected after OA-01 deployment + OA-06/OA-07. |
| OA-02 (granular mutations) | After OA-02 + OA-06/OA-07, authorized roles can create/update JSON sources with provider configs + credentials. |
| OA-03 (wildcard) | Optional; simplifies provider access for roles needing all perms. |
| OA-04 (rate limiting) | Would limit provider test/preview endpoint calls per-IP; OA-04 pending. |
| OA-05 (CSRF) | Would require frontend token handling for provider test/preview POSTs; OA-05 pending. |
| OA-06/OA-07 | Required to activate any provider code in production runtime (stale images block all source fixes). |
| OA-08 (DB purge) | Removes any residual `auth_config` from DB if credential rotation needed. |
| OA-10 (Nginx) | Required for HTTPS edge routing; currently nginx exited blocks ALL provider proxy traffic. |

---

## Evidence Classification

| Classification | Count |
|---|---|
| CODE_READY | 3 |
| NOT_CONFIGURED | 10 |
| NETWORK_BLOCKED | 10 (overlap — all 10 are also network-blocked) |
| VERIFIED_IN_SOURCE | 13 (all listed in registry) |

---

*Document generated 2026-12-12. Provider code verified at source level; external credentials absent. No runtime provider testing executed (infrastructure blockers prevent container/external access).*
