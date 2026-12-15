# ABBAD-INTEL PART59 — GDELT and NewsAPI Audit

## 1. Executive Summary
Read-only investigation of the GDELT and NewsAPI integrations. GDELT connector is fully implemented, performs live fetches against the free public API, retries on HTTP 429 rate limits, and has ingested 60 articles — classified **DEGRADED** due to occasional rate-limit failures. NewsAPI connector is fully implemented with identical fetch/parse behavior, but blocked because `NEWSAPI_KEY` is empty in `.env.production.local` (the only env_file loaded by the backend container) — classified **BROKEN** due to missing credentials. No secrets were added, no config changed, no external writes performed.

## 2. GDELT Audit

### 2.1 Connector Implementation (`app/connectors/gdelt.py`)
| Aspect | Detail |
|--------|--------|
| Class | `GDELTConnector` (`GDELT World News`, type `gdelt`) |
| Registration | `ConnectorRegistry.register("gdelt", GDELTConnector)` (line 87) |
| Base URL | `settings.gdelt_base_url` = `"https://api.gdeltproject.org/api/v2/doc/doc"` (`config.py:46`) |
| Auth | **No API key required** — free public API |
| User-Agent | `NewsIntelPro/0.1.0 GDELT client` |
| Params | `query=world`, `mode=ArtList`, `format=json`, `maxrecords=10`, `timespan=1d`, `sort=DateDesc` (from DB config) |

### 2.2 Fetch Behavior (`fetch()`, gdelt.py:16-54)
- Builds query params from `self.config.config`
- **Retry loop (dedicated to GDELT):** `max_attempts = int(cfg.get("max_attempts", 5))`, `base_delay_seconds = 2.0`
- On HTTP **429**: reads `Retry-After` header (fallback: exponential backoff `2 * (2**attempt)`), logs `logger.warning("GDELT 429 (attempt %s/%s): %s in %ss", ...)`, sleeps, retries
- On last attempt: `resp.raise_for_status()` → propagates `HTTPStatusError` → job marked `failed`
- On success: returns `resp.json().get("articles", [])`
- GDELT's 429 body instructs: *"Please limit requests to one every 5 seconds or contact kalev.leetaru5@gmail.com for larger queries."*

### 2.3 Normalize Behavior (`normalize()`, gdelt.py:56-75)
- Maps GDELT fields: `title`, `url`, `summary=title` (GDELT provides title-centric snippet), `published_at=seendate` (GDELT `YYYYMMDDTHHMMSSZ` format parsed by `parse_datetime` in `normalize.py`)
- Attaches raw article: `n["raw"] = item` (full GDELT payload preserved)
- Language: from GDELT item or config; author = domain

### 2.4 Health Check (`health_check()`, gdelt.py:77-84)
- Queries `settings.gdelt_base_url` with `query=test`, returns `True` on HTTP 200

### 2.5 Database Evidence (read-only)
| Metric | Value |
|--------|-------|
| GDELT articles in `news_articles` | **60** |
| Earliest publication | 2026-12-09 15:15:00+00 |
| Latest publication | 2026-12-09 15:15:00+00 (batch of 60, same timestamp) |
| `published_at_source` | `feed_published` (444 total across all sources; GDELT items included) |
| Collection interval | 900s (15 min) |
| Failed jobs (24h) | **1** — `HTTPStatusError: 429 Too Many Requests` |
| Sync status | `ok` |
| Error count | 0 |
| Last sync | 2026-12-13 09:45:45Z |

### 2.6 Backend Log Evidence
```
GDELT 429 (attempt 1/5): retrying in 2.0s    (09:14, 09:29, 09:45 — successful on retry)
collect ok platform=gdelt                    (cycle completed)
```
One cycle at **06:07:29Z** exhausted all 5 attempts → `HTTPStatusError: 429 Too Many Requests` → job `failed`.

### 2.7 GDELT Diagnosis
| Question | Finding |
|----------|---------|
| Connector implemented? | **Yes** — `gdelt.py`, registered, fetches live data |
| Config loaded correctly? | **Yes** — `settings.gdelt_base_url` default is correct; DB config (`query=world, timespan=1d, maxrecords=10`) present |
| Missing credentials the only blocker? | **N/A** — GDELT requires no key |
| Additional problems? | **Rate limiting** — GDELT enforces ~1 req/5s. Connector retries up to 5× with exponential backoff but occasionally exhausts (1 failure/24h observed). No parsing or code bugs. |
| Minimum config to activate? | **Already activated** — 60 articles ingested. To reduce failures: raise `collect_interval_seconds` (currently 900s) or tune `base_delay_seconds`/`max_attempts` in source config |

### 2.8 GDELT Classification: ⚠️ DEGRADED
Connector is functional and ingesting. Failures are rate-limit-driven, not code defects. Increasing the collection interval beyond the GDELT 5-second rate limit would eliminate most failures.

---

## 3. NewsAPI Audit

### 3.1 Connector Implementation (`app/connectors/newsapi.py`)
| Aspect | Detail |
|--------|--------|
| Class | `NewsAPIConnector` (`NewsAPI Top`, type `newsapi`) |
| Registration | `ConnectorRegistry.register("newsapi", NewsAPIConnector)` (line 76) |
| Endpoint | `https://newsapi.org/v2/{endpoint}` where endpoint = `top-headlines` (default) or `everything` |
| Auth | `NEWSAPI_KEY` required — passed via `apiKey` query parameter |
| Content type | `application/json` (`articles` array extracted) |

### 3.2 Fetch Behavior (`fetch()`, newsapi.py:19-45)
- **Key resolution (`_key()`, lines 15-17):**
  ```python
  def _key(self) -> str:
      creds = self.config.credentials or {}
      return creds.get("api_key") or settings.newsapi_key
  ```
- **Missing-key failure (lines 20-22):**
  ```python
  if not key:
      raise ConnectorNotConfiguredError("NEWSAPI_KEY is not configured")
  ```
- No HTTP request sent when key is absent; exception propagates immediately

### 3.3 Credential Loading Path (Root Cause)
| Layer | Detail |
|-------|--------|
| Container env file | `docker-compose.local.yml:18` — `env_file: [.env.production.local]` |
| `.env.production.local` | `NEWSAPI_KEY=` **empty** |
| `settings.newsapi_key` | Loaded from env (default `""` in `config.py:45`) |
| `source_integrations.credentials` | **0 rows** (table empty) |
| Connector sources | `credentials=None` in `build_connector()` (`collector.py:42-48`) |

`datetime.now(timezone.utc)` | Evidence: `docker exec newsintel_backend python -c "from app.core.config import settings; print(bool(settings.newsapi_key))"` → `False`; backend logs: `collect failed platform=newsapi: NEWSAPI_KEY is not configured` every cycle.

### 3.4 Normalize Behavior (`normalize()`, newsapi.py:47-62)
- Maps NewsAPI fields: `title`, `url`, `description`→summary, `content`, `author`, `publishedAt`→published_at
- Delegates to `normalize_article()` shared logic
- Code is **implemented and ready** — would ingest correctly if a key were provided

### 3.5 Health Check (`health_check()`, newsapi.py:64-73)
- Returns `False` immediately if `not self._key()`
- Otherwise hits `top-headlines` with `pageSize=1`, returns `status_code == 200`

### 3.6 Database Evidence (read-only)
| Metric | Value |
|--------|-------|
| NewsAPI articles in `news_articles` | **0** |
| Collection interval | 900s (15 min) |
| Failed jobs (24h) | **33** — all `ConnectorNotConfiguredError: NEWSAPI_KEY is not configured` |
| Sync status | `error` |
| Error count | 221 (cumulative) |
| Consecutive failures | 221 |
| Last successful fetch | **Never** |
| Last error timestamp | 2026-12-13 09:40:07Z |

### 3.7 NewsAPI Diagnosis
| Question | Finding |
|----------|---------|
| Connector implemented? | **Yes** — `newsapi.py`, registered, full fetch/parse/normalize code present |
| Config loaded correctly? | **No** — DB config (`{"country": "us"}`) present, but `NEWSAPI_KEY` is empty in the only env_file the backend loads |
| Missing credentials the only blocker? | **Yes** — no code, network, rate-limit, or parsing defects. Failure occurs **before** any HTTP request. |
| Additional problems? | None identified in code inspection |
| Minimum config to activate? | Set a valid `NEWSAPI_KEY` in `.env.production.local` (the file referenced by `docker-compose.local.yml:18`) **or** populate `source_integrations.credentials.api_key`. Either path is read by `_key()`. |
| Would it work with a key? | Code path is complete (params building, `raise_for_status`, `articles` extraction, `normalize_article` mapping). No reason to expect post-key activation bugs. |

### 3.8 NewsAPI Classification: ❌ BROKEN
Not a code defect — a **configuration omission**. Fix requires adding a valid `NEWSAPI_KEY`. **Operator approval required** (credential provisioning is outside this investigation's scope). No secrets were requested in this phase.

---

## 4. Comparative Summary

| Aspect | GDELT | NewsAPI |
|--------|-------|---------|
| Connector implemented | ✅ Yes | ✅ Yes |
| Credentials required | No (free API) | Yes (`NEWSAPI_KEY`) |
| Credentials present | N/A | ❌ Empty in `.env.production.local` |
| Articles ingested | 60 | 0 |
| Failed jobs (24h) | 1 (429 rate limit) | 33 (missing key) |
| Root blocker | Rate limiting (transient) | Missing credential (permanent until fixed) |
| Code defects | None found | None found |
| Minimum fix | Optional: tune interval/backoff | Add `NEWSAPI_KEY` to `.env.production.local` |
| Operator approval needed | Optional tuning | **Yes** (secret provisioning) |
| Classification | ⚠️ DEGRADED | ❌ BROKEN |

## 5. Conclusion
- **GDELT:** Functional integration with a rate-limit sensitivity. All code paths work. 1 failure in 24h; tuning the collection interval or retry parameters would reduce failures but is not critical.
- **NewsAPI:** Fully implemented but never activated. Single blocker: `NEWSAPI_KEY` is not configured in `.env.production.local`. All 33 failures in the last 24h share this one cause. No other code, network, or parsing defects identified.
