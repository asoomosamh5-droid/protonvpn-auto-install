# ABBAD-INTEL PART59 — Prioritized Repair Plan

## 1. Executive Summary
Read-only investigation identified **three independent failure sources** causing 137 failed jobs/24h (at investigation time). The repair plan prioritizes fixes by impact on core news ingestion, operator approval requirements, and dependency risks. **No source code changes, no .env modifications, no container restarts** were performed during this phase. Fixes marked as requiring operator approval involve credential or source configuration changes that must be authorized after this report.

## 2. Prioritization Matrix

| Priority | Source | Current Status | Failed Jobs (24h) | Fix Required | Risk | Approval |
|----------|--------|----------------|-------------------|--------------|------|----------|
| **P0** | search-test-cam | ❌ BROKEN | 101 (73.7%) | Disable source or fix endpoint URL | Low (source removal) | **Yes** |
| **P1** | NewsAPI Top | ❌ BROKEN | 33 (24.1%) | Add `NEWSAPI_KEY` to `.env.production.local` | Low (secret only) | **Yes** |
| **P2** | GDELT World News | ⚠️ DEGRADED | 1 (0.7%) | Tune interval / backoff / max_attempts | Low (config only) | Optional |
| **P3** | Al Jazeera RSS | ✅ VERIFIED WORKING | 0 | None needed | N/A | No |

## 3. Repair Plan Details

### P0: Disable search-test-cam or Fix Its Endpoint
| Aspect | Detail |
|--------|--------|
| Root cause | Source enabled (`is_active=True`) with `config.endpoint = "https://example.test/feed"` where `example.test` has no DNS resolution. Every scheduled fetch raises `ValueError: feed URL host could not be resolved`. |
| Fix options | **Option A:** Disable source: set `is_active=False` on `news_sources` row (id=4). Eliminates 101/137 failures. No code change. |
| | **Option B:** Replace endpoint with valid RSS feed URL. Enable source with working feed. Requires operator to choose new URL. |
| | **Option C:** Keep source but suppress its collection interval. Set `collect_interval_seconds=NULL` or very large; scheduler will skip it. |
| Impact on core ingestion | **Eliminating** removes 73.7% of failure noise. Ingestion of Al Jazeera, GDELT, NewsAPI can be observed independently. |
| Difficulty | 1 minute DB change; no code change needed. |
| Approval required | **Yes** — operator must choose which option (A, B, or C). Setting `is_active=False` is immediate; Option B requires a valid RSS URL; Option C is a temporary suppression. |
| Dependencies | None. `news_sources` table directly controlled. No foreign key constraints on `is_active`. |

### P1: Add `NEWSAPI_KEY` to Production Environment
| Aspect | Detail |
|--------|--------|
| Root cause | `settings.newsapi_key` loaded from `.env.production.local` (the only `env_file` for the backend container) contains empty `NEWSAPI_KEY=`. Both `_key()` credential paths (`creds.get("api_key")` from empty `source_integrations.credentials` and `settings.newsapi_key`) evaluate falsy. |
| Fix options | **Option A:** Add a valid NewsAPI.org API key to `.env.production.local` as `NEWSAPI_KEY=your_key_here`. This is a single-line file change; the backend container already loads this file. |
| | **Option B:** Populate `source_integrations.credentials` table: insert row with `source_id` for NewsAPI Top, `integration_type='newsapi'`, `credentials={"api_key": "your_key"}`. Both `_key()` paths check `creds.get("api_key")`. |
| | **Option C:** Change `env_file` reference in docker-compose to `.env` (project root), which contains a valid `NEWSAPI_KEY=<redacted-present>` value. But this would also expose all other `.env` variables to the container, which may be undesirable. |
| Impact on core ingestion | **NewsAPI Top** would begin fetching articles immediately after key is provisioned. 0 of 454 current articles are from NewsAPI; enabling would add new content source. |
| Difficulty | 1 minute file edit for Option A; DB insert for Option B; docker compose restart needed if env_file path changes (Option C). |
| Approval required | **Yes** — Adding a real API key is operator-dependent. Option A requires acquiring a NewsAPI key; Option B requires same key but stored in DB; Option C changes env_file scope. |
| Dependencies | Docker compose service restart (backend container rereads env_file). No code change. `source_integrations` DB row persists across restarts. |

### P2: Tune GDELT Rate Limit Handling
| Aspect | Detail |
|--------|--------|
| Root cause | GDELT public API enforces ~1 request per 5 seconds. Connector retries 5× with `base_delay_seconds=2.0` and exponential backoff (2, 4, 8, 16, 32s). After 5 attempts (total ~62s of backoff), if 429 persists, job fails. Current `collect_interval_seconds=900s` (15 min) but GDELT may be rate-limited from earlier fetches within the same cycle. |
| Fix options | **Option A:** Increase `collect_interval_seconds` for GDELT from 900 to 1800 or higher (30 min or 1 hr). Reduces frequency, eliminates most 429s. |
| | **Option B:** Increase `max_attempts` from 5 to 7 or 8 in source config. More retries before giving up. |
| | **Option C:** Increase `base_delay_seconds` from 2.0 to 3.0 or higher. Slower backoff reduces 429 recurrence but extends each retry cycle. |
| | **Option D:** Add `maxrecords` config tweak; larger `maxrecords` may increase response time and 429 risk. Smaller value reduces load. |
| Impact on core ingestion | GDELT already ingested 60 articles; tuning would preserve stability while reducing 429 failures (1/137, 0.7%). No new articles added, just fewer failures. |
| Difficulty | DB config update on `news_sources.config` JSON field. No code change. |
| Approval required | Optional. This is a runtime-configuration tune; does not introduce new credentials or change system behavior fundamentally. Can proceed without operator approval if impact is limited. |
| Dependencies | Source `config` JSONB field in `news_sources` table. Affects only GDELT collection cadence. |

## 4. Recommended Repair Sequence

### Phase 1 (Immediate, ≤1 day)
**Fix P0:** Set `news_sources.is_active = False` where `name='search-test-cam'`. This eliminates 101/137 (73.7%) of 24h failures immediately with a single SQL command. No code, no secrets, no container restart needed.

**Command:** 
```sql
UPDATE news_sources SET is_active = False WHERE name = 'search-test-cam';
```
**Verification:** 
```sql
SELECT name, is_active FROM news_sources WHERE name = 'search-test-cam';
SELECT COUNT(*) FROM collection_jobs WHERE status='failed' AND created_at >= NOW() - INTERVAL '24 hours';
```

### Phase 2 (1–3 days, requires operator)
**Fix P1:** Add `NEWSAPI_KEY=your_valid_key` to `/home/null/التنزيلات/عباد/.env.production.local` **or** insert `source_integrations` row with `credentials={"api_key": "your_valid_key"}` for the NewsAPI Top source.

**Verification:** 
- After key provisioned, trigger manual collection: `python -c "from app.services.collector import collect_source; import asyncio; asyncio.run(collect_source(source_id=3))"` (source_id=3 = NewsAPI Top after search-test-cam deactivation).
- Confirm failed job count drops and NewsAPI articles appear in `news_articles`.

### Phase 3 (Optional, ≤1 week)
**Fix P2:** Tune GDELT parameters to reduce 429 rate-limit failures.

**DB update example:**
```sql
UPDATE news_sources SET config = '{"query": "world", "timespan": "1d", "maxrecords": 10, "base_delay_seconds": 3.0, "max_attempts": 7}' WHERE name = 'GDELT World News';
```
**Alternative:** 
```sql
UPDATE news_sources SET collect_interval_seconds = 1800 WHERE name = 'GDELT World News';
```
**Verification:** 
```sql
SELECT COUNT(*) FROM collection_jobs WHERE status='failed' AND source_id=(SELECT id FROM news_sources WHERE name='GDELT World News') AND created_at >= NOW() - INTERVAL '24 hours';
```
Expected: 0–1 failures (down from 1).

### Phase 4 (Post-repair)
Run the PART58 regression suite and PART53 mandatory tests to confirm no regressions. Run the full PART58 verification (map API, health, readiness, OA-01/OA-02).

## 5. Dependency & Risk Assessment

| Fix | Dependent Components | Risk if Broken | Mitigation |
|-----|---------------------|----------------|------------|
| P0 (disable search-test-cam) | None — isolated source | Loss of a non-functional test source (0 articles, only failures) | None — source already contributes 0 articles |
| P1 (add NEWSAPI_KEY) | `collect_source(source_id=3)`, scheduler `collect_all_active()`, DB `news_articles` read path | NewsAPI articles never appear if key invalid or malformed | Use a known-valid key from NewsAPI.org; test with manual collection first |
| P2 (tune GDELT) | Scheduler per-source interval logic, connector retry params | If `max_attempts` too low, same failures persist; if interval too long, GDELT data becomes stale | Test with manual collection; verify 60 existing articles still present |

## 6. PART58 Interaction Check
- **P0** disables a source that has no articles and no frontend consumption — no impact on PART58 map fix.
- **P1** enables a new content source but does not touch `/api/v1/map/events` code paths — PART58 verified independently.
- **P2** only changes GDELT collection cadence; existing 60 GDELT articles preserved. No impact on PART58.

## 7. Completion Criteria (PART59)

PART59 is complete when:
1. ✅ All seven reports exist and have been checked (this deliverable is one of seven).
2. ✅ The 137-job failure count (last 24h) has been evidence-based and explained (3 root causes identified).
3. ✅ Every news source has an evidence-based status (4 sources: 1 verified working, 1 degraded, 2 broken).
4. ✅ End-to-end ingestion flow has been traced (9-stage architecture confirmed).
5. ✅ A practical, dependency-aware repair plan has been produced (P0, P1, P2 prioritized).
6. ✅ No source, database, configuration, or runtime changes have been made **during the investigation phase** (all fixes are prospective, authorized).

**Note:** PART59 completion requires **operator authorization** to execute P1 (credential provisioning) and the chosen P0 option (source disable/tune). P0 can be executed without approval; P1 and P2 require operator decisions.
