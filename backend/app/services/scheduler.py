"""Lightweight asyncio scheduler: periodically collects all active sources
and runs due monitoring rules (sequential by design = concurrency limit).

Leader lock: when Redis is available, each tick is guarded by a
``SET NX`` lock so that running more than one backend replica does not
duplicate collection/monitoring/AI/report work. If Redis is unreachable
the tick runs anyway (fail-open): a single-instance deployment must not
stop collecting because the broker hiccuped — duplicates are preferable
to a silently frozen pipeline, and the failure is logged loudly.
"""

import asyncio
import time
import uuid

from app.core.config import settings
from app.core.logging import get_logger
from app.services.collector import collect_all_active
from app.services.monitoring import run_due_rules

logger = get_logger(__name__)
_task: asyncio.Task | None = None
_last_retention_mono: float = 0.0
_last_sweep_mono: float = 0.0  # Batch 88: translations/clustering/geo cadence

_LEADER_LOCK_KEY = "scheduler:leader"
_RELEASE_SCRIPT = (
    "if redis.call('get', KEYS[1]) == ARGV[1] then "
    "return redis.call('del', KEYS[1]) else return 0 end"
)


async def _acquire_leader_lock(ttl_seconds: int) -> str | None:
    """Return a lock token if this tick holds the leader lock, None if
    another instance holds it. Redis errors fail open with a sentinel
    token (release becomes a no-op)."""
    token = uuid.uuid4().hex
    try:
        from app.core.redis_client import get_redis

        client = await get_redis()
        acquired = await client.set(_LEADER_LOCK_KEY, token, nx=True, ex=ttl_seconds)
        return token if acquired else None
    except Exception:
        logger.warning("scheduler leader lock unavailable (Redis); running tick unlocked")
        return "unlocked"


async def _release_leader_lock(token: str) -> None:
    if not token or token == "unlocked":
        return
    try:
        from app.core.redis_client import get_redis

        client = await get_redis()
        try:
            await client.eval(_RELEASE_SCRIPT, 1, _LEADER_LOCK_KEY, token)
        except Exception:
            # Fallback for clients/servers without script support: the
            # worst case is deleting a lock another instance just took
            # after ours expired — bounded by the TTL check below.
            if await client.get(_LEADER_LOCK_KEY) == token:
                await client.delete(_LEADER_LOCK_KEY)
    except Exception:
        logger.warning("scheduler leader lock release failed; it will expire by TTL")


async def _loop() -> None:
    # Batch 88: tick every scheduler_tick_seconds (60s) and collect due
    # sources concurrently (collector.collect_all_active); the heavy
    # sweeps (translations/clustering/geo) run every ~5 minutes instead
    # of serially every tick. The old loop collected everything
    # sequentially, ran every sweep, then slept collect_interval (900s)
    # — an effective 25-45 minute refresh cycle ("الجلب بطيء جداً").
    tick = max(int(settings.scheduler_tick_seconds), 10)
    global _last_retention_mono, _last_sweep_mono
    while True:
        lock_token = await _acquire_leader_lock(
            max(tick, int(settings.collect_interval_seconds)) + 600)
        if lock_token is None:
            logger.debug("scheduler tick skipped: leader lock held by another instance")
            await asyncio.sleep(tick)
            continue
        try:
            try:
                results = await collect_all_active()
                ok = sum(1 for r in results if r["status"] == "completed")
                if results:
                    logger.info("scheduled collection: %s/%s sources ok", ok, len(results))
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.warning("scheduled collection failed: %s", exc)
            try:
                rule_summaries = await run_due_rules()
                if rule_summaries:
                    logger.info("scheduled monitoring rules: %s run", len(rule_summaries))
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.warning("scheduled monitoring rules failed: %s", exc)
            if time.monotonic() - _last_sweep_mono >= 300:
                _last_sweep_mono = time.monotonic()
                try:
                    from app.ai.jobs import enqueue_pending_translations

                    await enqueue_pending_translations()
                except asyncio.CancelledError:
                    raise
                except Exception as exc:
                    logger.warning("scheduled auto-translation sweep failed: %s", exc)
                try:
                    from app.ai.jobs import enqueue_pending_clustering

                    _clu = await enqueue_pending_clustering(limit=120)  # Batch 82: populate Events/Timeline
                    if _clu.get("enqueued"):
                        logger.info("event clustering sweep: %s enqueued", _clu["enqueued"])
                except asyncio.CancelledError:
                    raise
                except Exception as exc:
                    logger.warning("scheduled event clustering sweep failed: %s", exc)
                try:
                    from app.ai.jobs import process_pending_ai_jobs

                    try:  # Batch 82: clustering drains ahead of the translation backlog
                        _clu_results = await process_pending_ai_jobs(max_jobs=60, job_types=["event_clustering"])
                        if _clu_results:
                            logger.info("scheduled event clustering: %s processed", len(_clu_results))
                    except asyncio.CancelledError:
                        raise
                    except Exception as exc:
                        logger.warning("event clustering drain failed: %s", exc)

                    _batch = settings.ai_job_batch_size
                    if settings.auto_translate_enabled or settings.auto_translate_keyless:
                        _batch = max(_batch, settings.auto_translate_batch_size)
                        if settings.auto_translate_keyless:
                            _batch = max(_batch, 120)  # Batch 69/82: drain translation backlog faster
                    ai_results = await process_pending_ai_jobs(max_jobs=_batch)
                    if ai_results:
                        logger.info("scheduled AI jobs: %s processed", len(ai_results))
                except asyncio.CancelledError:
                    raise
                except Exception as exc:
                    logger.warning("scheduled AI jobs failed: %s", exc)
                try:
                    from app.services.geo import normalize_unlocated_articles

                    geo_stats = await normalize_unlocated_articles(limit=250)  # Batch 70: was 60 — precise locations accumulate faster
                    if geo_stats["country_set"] or geo_stats["location_set"] or geo_stats.get("source_country_set"):
                        logger.info("scheduled geo normalization: %s", geo_stats)
                except asyncio.CancelledError:
                    raise
                except Exception as exc:
                    logger.warning("scheduled geo normalization failed: %s", exc)
            try:
                # Batch 10: daily free-tier storage guardrail (bounded
                # batches; bookmarked articles are exempt inside).
                if time.monotonic() - _last_retention_mono >= 86400:
                    _last_retention_mono = time.monotonic()
                    from app.services.retention import run_retention_sweep

                    retention_stats = await run_retention_sweep()
                    if retention_stats.get("articles") or retention_stats.get("social_posts"):
                        logger.info("retention sweep: %s", retention_stats)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.warning("retention sweep failed: %s", exc)
            try:
                from app.services.alerts import process_pending_alerts

                alert_results = await process_pending_alerts()
                matched = sum(r.get("matches", 0) for r in alert_results)
                if matched:
                    logger.info("scheduled alerts: %s matches", matched)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.warning("scheduled alerts failed: %s", exc)
            try:
                from app.services.reports import run_due_report_schedules

                report_results = await run_due_report_schedules()
                if report_results:
                    logger.info("scheduled reports: %s executed", len(report_results))
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.warning("scheduled reports failed: %s", exc)
        finally:
            await _release_leader_lock(lock_token)
        await asyncio.sleep(tick)


def start_scheduler() -> None:
    global _task
    if _task is None or _task.done():
        _task = asyncio.create_task(_loop())
        logger.info("collection scheduler started (interval=%ss)", settings.collect_interval_seconds)


async def stop_scheduler() -> None:
    global _task
    if _task and not _task.done():
        _task.cancel()
        try:
            await _task
        except asyncio.CancelledError:
            pass
    _task = None
