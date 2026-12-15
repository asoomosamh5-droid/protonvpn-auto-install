"""Lightweight asyncio scheduler: periodically collects all active sources
and runs due monitoring rules (sequential by design = concurrency limit)."""

import asyncio

from app.core.config import settings
from app.core.logging import get_logger
from app.services.collector import collect_all_active
from app.services.monitoring import run_due_rules

logger = get_logger(__name__)
_task: asyncio.Task | None = None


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
        try:
            rule_summaries = await run_due_rules()
            if rule_summaries:
                logger.info("scheduled monitoring rules: %s run", len(rule_summaries))
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.warning("scheduled monitoring rules failed: %s", exc)
        try:
            from app.ai.jobs import process_pending_ai_jobs

            ai_results = await process_pending_ai_jobs()
            if ai_results:
                logger.info("scheduled AI jobs: %s processed", len(ai_results))
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.warning("scheduled AI jobs failed: %s", exc)
        try:
            from app.services.geo import normalize_unlocated_articles

            geo_stats = await normalize_unlocated_articles(limit=20)
            if geo_stats["country_set"] or geo_stats["location_set"]:
                logger.info("scheduled geo normalization: %s", geo_stats)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.warning("scheduled geo normalization failed: %s", exc)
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
        await asyncio.sleep(interval)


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
