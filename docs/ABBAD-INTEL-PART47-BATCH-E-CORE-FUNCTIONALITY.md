# ABBAD INTEL — PART47: Batch E — Core Functionality Tests

## Purpose

Verify RSS/GDELT news collection, news display, basic map, and basic search after Batch A–D (runtime active, OA-01 auth active). **Not executed in PART47** — preparation only.

---

## Scope (Initial Local Launch Only)

- RSS / GDELT collection via **free providers** (no provider keys required)
- News display from collected items
- Basic map functionality (static MapLibre map + API data)
- Basic search (simple text query via news API)

**Excluded:** paid social providers, satellite feeds, camera feeds, semantic search (pgvector), AI chat/summarize/translate (M1). These require separate decisions (I3, M1) and are NOT gated here.

---

## Preconditions

- Batch A+B+C executed: frontend/backend on shared network, API at `localhost:8000`, frontend at `localhost:3000`.
- OA-01 auth active (GET `/json-sources` requires `json-sources:read`).
- News scheduler/collector present in backend source.
- RSS/GDELT connector configured (free; no keys).

## Required Approvals

| Approval | Status | Why Needed Here |
|---|---|---|
| None (runtime already active) | — | Batch E is read-only verification; no new OA |
| (conditional) OA-02 | PENDING | Only needed if feed creation/mutation via UI desired |
| (conditional) I3 | NOT NEEDED | RSS/GDELT/JSON free providers need no keys |

## Exact Files / Services Affected

| Area | Files / Endpoints | Check |
|---|---|---|
| Collection | `backend/app/api/v1/json_sources.py` (scheduler/sources) + `news.py` | Sources list, scheduler status, feed items |
| News display | `frontend/src/app/...` + `backend/app/api/v1/news.py` | `/news` page loads; `/api/v1/news/*` returns items |
| Basic map | `frontend/src/app/...` + `backend/app/api/v1/map.py` | Map page loads; `/api/v1/map/*` OK |
| Basic search | `backend/app/api/v1/news.py` (`/search` route) | `/api/v1/news/search?q=...` returns 200 |

## Commands to Execute Later

```bash
# E0. Preflight: API base reachable
curl -s -o /dev/null -w "%{http_code}\n" http://localhost:8000/api/v1/health
# Expected: 200

# E1. RSS/GDELT collection — source list (free providers)
TOKEN=<valid_token>
curl -s -o /dev/null -w "%{http_code}\n" -H "Authorization: Bearer $TOKEN" http://localhost:8000/api/v1/json-sources
# Expected: 200 (list of sources incl. RSS/GDELT if configured)

# E2. News collection status (read-only: check scheduler/last run via logs)
docker compose -p newsintel logs backend --tail 50 2>/dev/null | grep -iE "collect|rss|gdelt|schedul|feed" | tail -20
# Expected: recent collect/feed entries present OR scheduler idle (no error)

# E3. News display (get news items)
curl -s -o /dev/null -w "%{http_code}\n" -H "Authorization: Bearer $TOKEN" http://localhost:8000/api/v1/news/
# Expected: 200 (empty list acceptable; 200 = collection pipeline functional)

# E4. Basic search (simple query)
curl -s -o /dev/null -w "%{http_code}\n" -H "Authorization: Bearer $TOKEN" "http://localhost:8000/api/v1/news/search?q=test"
# Expected: 200 (search API functional; results may be empty)

# E5. Basic map
curl -s -o /dev/null -w "%{http_code}\n" -H "Authorization: Bearer $TOKEN" http://localhost:8000/api/v1/map/
# Expected: 200 (map API functional; pgvector NOT required for basic map)

# E6. Frontend pages load
curl -s -o /dev/null -w "%{http_code}\n" http://localhost:3000/news
curl -s -o /dev/null -w "%{http_code}\n" http://localhost:3000/map
# Expected: 200 each

# E7. Map frontend loads static resources
curl -s http://localhost:3000/map | grep -o "maplibre\|MapLibre" | head -1
# Expected: maplibre present (static map resources included)
```

## Expected Results

| Check | Expected | Notes |
|---|---|---|
| GET /api/v1/json-sources | 200 | Free provider sources visible |
| Scheduler/feed logs | Recent collect entries OR idle (no crash) | Collection functional |
| GET /api/v1/news/ | 200 | News display pipeline works |
| GET /api/v1/news/search?q=test | 200 | Basic search functional |
| GET /api/v1/map/ | 200 | Basic map API works |
| Frontend /news | 200 | Page loads |
| Frontend /map | 200 + maplibre | Static map present |

## Rollback

N/A — read-only. If any check fails, fall back to Batch A/D rollback (restore previous image).

## Verification Evidence (at execution time)

- [ ] `curl` outputs E1–E7 (HTTP codes)
- [ ] Backend logs tail showing collect/scheduler activity or idle cleanly
- [ ] Frontend page HTML includes maplibre reference
- [ ] Search API returns JSON (empty array acceptable)

## Notes

- **Do not trigger collection that inserts news into DB** without separate operator decision (modifies production records). Batch E verifies the pipeline is functional (200 responses) without forcing data ingestion.
- pgvector/semantic search not required — basic search uses full-text/ILIKE style queries.

---

*Batch E prepared, not executed. No commands run in PART47.*
