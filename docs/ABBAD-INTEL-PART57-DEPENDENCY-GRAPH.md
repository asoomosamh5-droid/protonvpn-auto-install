# PART57 — Dependency Graph

## Node Types
- **SC**: Source-code fix
- **DB**: Database migration
- **EXT**: Optional database extension (pgvector)
- **ENV**: External credentials / configuration (env vars)
- **FE**: Frontend work
- **BE**: Backend work
- **RT**: Runtime deployment / container recreate
- **TV**: Functional verification / test

---

## Task Nodes

| ID | Task | Type(s) | Depends On |
|----|------|---------|------------|
| T0 | Fix `/api/v1/map/events` 500 (remove `event_metadata` access) | SC, BE, RT, TV | — |
| T1 | Install pgvector extension | EXT, DB, RT, TV | — (independent) |
| T2 | Configure GDELT source / fix collection errors | ENV, BE, TV | T0 (uses same pipeline) |
| T3 | Configure NewsAPI key | ENV, BE, TV | T2 |
| T4 | Configure X (Twitter) Bearer token | ENV, BE, TV | — |
| T5 | Configure Reddit OAuth credentials | ENV, BE, TV | — |
| T6 | Configure YouTube API key | ENV, BE, TV | — |
| T7 | Configure Telegram Bot token | ENV, BE, TV | — |
| T8 | Configure Meta Access Token (+ app review) | ENV, BE, TV | — |
| T9 | Configure TikTok token | ENV, BE, TV | — |
| T10 | Configure OpenAI API key | ENV, BE, TV | — |
| T11 | Connect Satellite providers (requires API research) | ENV, BE, FE, TV | — |
| T12 | Connect Camera feeds (requires provider) | ENV, BE, FE, TV | — |
| T12b | Add `event_metadata` column to Event model (if semantic fix needed) | SC, DB, BE, RT, TV | T0 |
| T13 | Full regression test suite after each change | TV | all prior |

---

## Dependency Edges

```
T0 (SC/BE/RT) ──→ (none)  [INDEPENDENT, P0]

T1 (EXT/DB) ──→ (none)  [INDEPENDENT, P1]

T2 (ENV) ──→ T0 (shares collector pipeline)  
T3 (ENV) ──→ T2 (both source configs)

T4–T10 (ENV) ──→ (none) [Each independent, social platforms]
T11, T12 (ENV/FE/BE) ──→ (none) [Sat/Cam separate]

T12b (SC/DB) ──→ T0 [ALTERNATIVE to T0: if `event_metadata` column needed]
```

---

## Parallelization Groups

| Phase | Tasks | Notes |
|-------|-------|-------|
| Phase 1 (P0) | T0 | Single code change, deploy backend only, verify `/map/events` 200 |
| Phase 2 (P1) | T1 | Optional; pgvector install — independent of code changes |
| Phase 3 (P1) | T2, T3 | Source configs; can run in parallel with T1 |
| Phase 4 (P2) | T4–T10 | Social platform env vars; independent per platform |
| Phase 5 (P3) | T11, T12 | Satellite/Camera — requires provider engagement; deferred |

---

## Critical Path

1. **T0** → **T2** → **T3** (core ingestion pipeline)
2. T0 is single-file change, no DB, no migration — deployable immediately.

---

## Rollback Independence

- T0 rollback: revert `map.py` (no DB)
- T1 rollback: `DROP EXTENSION vector;` (only if used — currently none)
- T2–T10 rollback: remove env var, redeploy backend
- T11–T12 rollback: remove env vars, no code
- T12b rollback: migration down + revert model + map.py revert

---

## Verification Gates

| Task | Verification |
|------|-------------|
| T0 | `/map/events` 200, payload shape correct, PART53 regression PASS |
| T1 | `ai/status.semantic_search.available: true` |
| T2 | GDELT `CollectionJob` status "completed", articles appear in `/news` |
| T3 | NewsAPI articles appear in `/news` |
| T4–T10 | `/social` platforms show `configured: true`, posts ingested |
| T11 | `/satellites/providers` non-empty, scenes appear |
| T12 | `/cameras` >1 camera, live/snapshot metadata |
| All | Full PART53 regression suite PASS after each phase |

---

## Minimal Next Phase Recommendation

**Phase 1: T0 only** — Fix map/events 500. No DB, no migrations, single file change. Verifies `/map/events` 200 and PART53 regression. All other tasks are independent and can proceed in parallel after T0.