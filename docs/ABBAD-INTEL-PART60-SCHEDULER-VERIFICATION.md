# ABBAD-INTEL PART60 — Scheduler Verification

## 1. Code Path Inspection

The scheduler's collection loop is in `backend/app/services/scheduler.py` (`_loop`):

```python
async def _loop() -> None:
    interval = max(int(settings.collect_interval_seconds), 30)
    while True:
        try:
            results = await collect_all_active()
            ok = sum(1 for r in results if r["status"] == "completed")
            logger.info("scheduled collection: %s/%s sources ok", ok, len(results))
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.warning("scheduled collection failed: %s", exc)
        ...
```

`collect_all_active()` in `backend/app/services/collector.py:541-558` filters on `NewsSource.is_active.is_(True)` (line 550):

```python
rows = (await session.execute(select(
    NewsSource.id, NewsSource.last_success_at, NewsSource.last_sync_at,
    NewsSource.collect_interval_seconds).where(
    NewsSource.is_active.is_(True)))).all()
```

**Result:** Inactive sources are excluded at the query level. No code change needed.

## 2. Empirical Verification

| Check | Method | Result |
|-------|--------|--------|
| New jobs for source 59 after disable | `SELECT COUNT(*) FROM collection_jobs WHERE source_id=59 AND created_at > '2026-12-13 18:42:06.214129+00'` (after ~5-minute wait for scheduler cycle) | **0** |
| Total new jobs after disable (any source) | Checked via `collection_jobs` ordered by created_at DESC | No new jobs with source_id=59 |

**Scheduler interval:** `settings.collect_interval_seconds = 300` (5 minutes); verified that the scheduler continued to run other sources (Al Jazeera, GDELT, NewsAPI) after the change.

## 3. Behavior During Transition

Job id **1588** for source 59 was created by the scheduler at `2026-12-13 18:42:06.017462+00` — **before** the UPDATE committed at `18:42:06.214129+00` (a ~200ms gap). This single queued job is **NOT** counted as a post-disable failure; it was already in-flight when the transaction committed. It executes/fails on its own (as documented; not cancelled, per authorization).

## 4. Code Path Verification Score

| Criterion | Result |
|-----------|--------|
| Scheduler respects `is_active=false` | ✅ VERIFIED (query filter `NewsSource.is_active.is_(True)` confirmed in code and empirically — 0 new jobs) |
| No code modification needed | ✅ CONFIRMED |
| Other sources unaffected | ✅ CONFIRMED (Al Jazeera, GDELT, NewsAPI still collected on schedule) |

## 5. Runtime Behavior (No Restart Required)

- Scheduler task (`_loop`) runs in-process in the backend container
- Each cycle re-queries `news_sources`; the newly-inactive source is excluded automatically
- No container restart, no code reload needed; `is_active` is read fresh each cycle

## 6. Classification

**VERIFIED** — empirical evidence (0 new jobs for source 59) and code-path inspection both confirm the scheduler respects `is_active = false`.
