"""Background AI job queue (Part 12).

Jobs are rows in `ai_jobs`, drained by the scheduler loop
(`process_pending_ai_jobs`). Rules:
- No heavy inference in request handlers: APIs only enqueue.
- Duplicate prevention: an existing pending/running job for the same
  (type, article/post, target_language) is returned instead of a second one.
- Bounded retries: transient provider failures requeue until max_attempts;
  NOT CONFIGURED fails immediately (retrying cannot help).
- Idempotency: extraction/summaries/translations/claims upsert or replace
  per-article outputs; unchanged articles are skipped in batch selection.
"""

import asyncio
from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai import clustering, extraction, resolution
from app.ai.analysis import (extract_claims, looks_arabic, summarize_article,
                             translate_article)
from app.ai.providers import (KeylessMTProvider, ProviderError,
                              ProviderNotConfiguredError, get_provider)
from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.core.logging import get_logger
from app.db.models import (AIJob, ArticleSummary, ArticleTranslation, Claim,
                           EventSource, NewsArticle, NewsEntity, SocialPost)
from app.services.audit import log_action

logger = get_logger(__name__)

JOB_TYPES = {"entity_extraction", "entity_resolution", "event_clustering",
             "summarization", "translation", "claim_extraction", "full_analysis"}

_STALE_AFTER = timedelta(minutes=15)


def _now() -> datetime:
    return datetime.now(timezone.utc)


async def enqueue_ai_job(session: AsyncSession, job_type: str, *,
                         news_article_id: Optional[int] = None,
                         social_post_id: Optional[int] = None,
                         target_language: Optional[str] = None,
                         requested_by: Optional[int] = None,
                         actor_email: Optional[str] = None) -> tuple[AIJob, bool]:
    """Insert a job unless an equivalent pending/running one already exists."""
    conditions = [
        AIJob.job_type == job_type,
        AIJob.status.in_(["pending", "running"]),
    ]
    if news_article_id is not None:
        conditions.append(AIJob.news_article_id == news_article_id)
    if social_post_id is not None:
        conditions.append(AIJob.social_post_id == social_post_id)
    if target_language is not None:
        conditions.append(AIJob.target_language == target_language)
    # Batch jobs (no target) dedupe against other batch jobs of the same type.
    if news_article_id is None and social_post_id is None:
        conditions.append(AIJob.news_article_id.is_(None), AIJob.social_post_id.is_(None))

    existing = (await session.execute(select(AIJob).where(*conditions)
                                      .order_by(AIJob.created_at.desc()))).scalars().first()
    if existing:
        return existing, False

    job = AIJob(job_type=job_type, status="pending",
                news_article_id=news_article_id, social_post_id=social_post_id,
                target_language=target_language, requested_by=requested_by,
                max_attempts=settings.ai_max_attempts)
    session.add(job)
    await session.flush()
    if requested_by is not None:  # Batch 81: system enqueues must not flood the audit log (36k rows seen in prod)
        await log_action(session, user_id=requested_by, action=f"ai_job.enqueue.{job_type}",
                     resource_type="ai_job", resource_id=job.id,
                     details={"news_article_id": news_article_id,
                              "social_post_id": social_post_id,
                              "target_language": target_language})
    return job, True


async def _batch_targets(session: AsyncSession, job: AIJob, limit: int) -> list[NewsArticle]:
    if job_type_is(job, "entity_extraction"):
        stmt = (select(NewsArticle).where(~NewsArticle.id.in_(
            select(NewsEntity.news_article_id))).order_by(NewsArticle.published_at.desc()).limit(limit))
    elif job_type_is(job, "summarization"):
        stmt = (select(NewsArticle).where(~NewsArticle.id.in_(
            select(ArticleSummary.news_article_id))).order_by(NewsArticle.published_at.desc()).limit(limit))
    elif job_type_is(job, "claim_extraction"):
        stmt = (select(NewsArticle).where(~NewsArticle.id.in_(
            select(Claim.news_article_id).where(Claim.news_article_id.is_not(None))))
            .order_by(NewsArticle.published_at.desc()).limit(limit))
    elif job_type_is(job, "event_clustering"):
        stmt = (select(NewsArticle).where(~NewsArticle.id.in_(
            select(EventSource.news_article_id))).order_by(NewsArticle.published_at.desc()).limit(limit))
    elif job_type_is(job, "translation") and job.target_language:
        stmt = (select(NewsArticle).where(~NewsArticle.id.in_(
            select(ArticleTranslation.news_article_id).where(
                ArticleTranslation.target_language == job.target_language)))
            .order_by(NewsArticle.published_at.desc()).limit(limit))
    elif job_type_is(job, "full_analysis"):
        stmt = (select(NewsArticle).where(~NewsArticle.id.in_(
            select(ArticleSummary.news_article_id))).order_by(NewsArticle.published_at.desc()).limit(limit))
    else:  # entity_resolution is handled without article targets
        return []
    return (await session.execute(stmt)).scalars().all()


def job_type_is(job: AIJob, name: str) -> bool:
    return job.job_type == name


async def _run_for_article(session: AsyncSession, job: AIJob, article: NewsArticle, provider) -> dict:
    if job.job_type == "entity_extraction":
        return await extraction.extract_article_entities(session, article, provider)
    if job.job_type == "summarization":
        return await summarize_article(session, article, provider)
    if job.job_type == "translation":
        if not job.target_language:
            raise ValueError("translation job requires target_language")
        return await translate_article(session, article, provider, job.target_language)
    if job.job_type == "claim_extraction":
        return await extract_claims(session, article, provider)
    if job.job_type == "event_clustering":
        result = await clustering.cluster_article(session, article)
        return {"article_id": article.id, **result}
    if job.job_type == "full_analysis":
        parts = {}
        parts["extraction"] = await extraction.extract_article_entities(session, article, provider)
        await session.flush()
        parts["clustering"] = await clustering.cluster_article(session, article)
        if provider is not None:
            parts["summary"] = await summarize_article(session, article, provider)
            parts["claims"] = await extract_claims(session, article, provider)
        else:
            parts["summary"] = {"status": "not_configured"}
            parts["claims"] = {"status": "not_configured"}
        parts["resolution"] = await resolution.resolve_all_entities(session, limit=200)
        return {"article_id": article.id, **parts}
    raise ValueError(f"unknown job type {job.job_type}")


async def execute_job(session: AsyncSession, job: AIJob) -> dict:
    """Execute one job inside the caller's session. Raises on failure after
    persisting job state transitions via the caller's commit in the worker."""
    provider = get_provider()  # None when nothing configured (lexicon path still runs)
    if job.job_type == "translation" and provider is None:
        provider = _resolve_translation_provider()  # Batch 69: keyless MT fallback
    job.provider = provider.name if provider else None
    job.model = provider.model if provider else extraction.LEXICON_MODEL
    job.started_at = _now()

    if job.job_type == "entity_resolution":
        result = await resolution.resolve_all_entities(session)
        return result

    requires_provider = job.job_type in ("summarization", "translation", "claim_extraction")
    if requires_provider and provider is None:
        raise ProviderNotConfiguredError(
            f"{job.job_type} requires an AI provider — NOT CONFIGURED")

    if job.news_article_id is not None:
        article = (await session.execute(select(NewsArticle).where(
            NewsArticle.id == job.news_article_id))).scalar_one_or_none()
        if not article:
            raise LookupError("target article not found")
        # Extraction/full-analysis first so clustering has entities to compare.
        return await _run_for_article(session, job, article, provider)

    if job.social_post_id is not None:
        post = (await session.execute(select(SocialPost).where(
            SocialPost.id == job.social_post_id))).scalar_one_or_none()
        if not post:
            raise LookupError("target social post not found")
        if job.job_type == "entity_extraction":
            return await extraction.extract_social_entities(session, post, provider)
        if job.job_type == "event_clustering":
            return {"social_post_id": post.id, **await clustering.cluster_social_post(session, post)}
        if job.job_type == "full_analysis":
            ext = await extraction.extract_social_entities(session, post, provider)
            clu = await clustering.cluster_social_post(session, post)
            return {"social_post_id": post.id, "extraction": ext, "clustering": clu}
        raise ValueError(f"job type {job.job_type} not supported for social posts")

    # Batch mode: bounded by settings.ai_job_batch_size.
    limit = max(1, settings.ai_job_batch_size)
    targets = await _batch_targets(session, job, limit)
    results = []
    for article in targets:
        # full_analysis batch is per-article sequential; provider may be None
        # only for extraction/clustering types (guarded above for others).
        results.append(await _run_for_article(session, job, article, provider))
        await session.flush()
    return {"batch": True, "processed": len(results), "items": results}


async def _execute_job_by_id(job_id: int) -> str:
    async with AsyncSessionLocal() as session:
        job = (await session.execute(select(AIJob).where(AIJob.id == job_id))).scalar_one()
        job.status = "running"
        job.attempts += 1
        job.started_at = _now()
        await session.commit()
        try:
            result = await execute_job(session, job)
            job.status = "completed"
            job.result = result
            job.error_message = None
            job.finished_at = _now()
            await log_action(session, user_id=job.requested_by, action=f"ai_job.completed.{job.job_type}",
                             resource_type="ai_job", resource_id=job.id)
            await session.commit()
            logger.info("ai job %s (%s) completed", job.id, job.job_type)
            return "completed"
        except ProviderNotConfiguredError as exc:
            await session.rollback()
            job = (await session.execute(select(AIJob).where(AIJob.id == job_id))).scalar_one()
            job.status = "failed"  # retrying cannot fix missing configuration
            job.error_message = f"NOT CONFIGURED: {exc}"
            job.finished_at = _now()
            await session.commit()
            logger.warning("ai job %s failed (not configured): %s", job_id, exc)
            return "failed"
        except (ProviderError, LookupError, ValueError) as exc:
            await session.rollback()
            job = (await session.execute(select(AIJob).where(AIJob.id == job_id))).scalar_one()
            retryable = isinstance(exc, ProviderError) and job.attempts < job.max_attempts
            job.status = "pending" if retryable else "failed"
            job.error_message = str(exc)[:2000]
            if not retryable:
                job.finished_at = _now()
            await session.commit()
            logger.warning("ai job %s attempt %s failed (%s): %s", job_id, job.attempts,
                           "will retry" if retryable else "final", exc)
            return job.status
        except Exception as exc:  # unexpected: fail the job, keep the loop alive
            await session.rollback()
            logger.exception("ai job %s crashed", job_id)
            job = (await session.execute(select(AIJob).where(AIJob.id == job_id))).scalar_one()
            job.status = "failed"
            job.error_message = f"{type(exc).__name__}: {exc}"[:2000]
            job.finished_at = _now()
            await session.commit()
            return "failed"


async def process_pending_ai_jobs(max_jobs: Optional[int] = None,
                                  job_types: Optional[list] = None) -> list[dict]:
    """Drain pending AI jobs (called by the scheduler). Bounded batch and
    concurrency from settings; each job runs in its own session."""
    batch = max_jobs or max(1, settings.ai_job_batch_size)
    semaphore = asyncio.Semaphore(max(1, settings.ai_worker_concurrency))
    async with AsyncSessionLocal() as session:
        # Recover stale running jobs (crashed workers) back to pending.
        stale = (await session.execute(select(AIJob).where(
            AIJob.status == "running", AIJob.started_at < _now() - _STALE_AFTER))).scalars().all()
        for job in stale:
            job.status = "pending" if job.attempts < job.max_attempts else "failed"
            if job.status == "failed":
                job.error_message = "stale running job timed out"
                job.finished_at = _now()
        if stale:
            await session.commit()
        # Batch 82: optional job-type priority drain (event clustering
        # runs ahead of the translation backlog so Events populate).
        _stmt = select(AIJob.id).where(AIJob.status == "pending")
        if job_types:
            _stmt = _stmt.where(AIJob.job_type.in_(list(job_types)))
        jobs = (await session.execute(_stmt.order_by(AIJob.created_at).limit(batch))).scalars().all()

    async def _run(job_id: int) -> dict:
        async with semaphore:
            status = await _execute_job_by_id(job_id)
        return {"job_id": job_id, "status": status}

    if not jobs:
        return []
    return await asyncio.gather(*(_run(jid) for jid in jobs))


def auto_translate_target(language: Optional[str], title: Optional[str] = None,
                          summary: Optional[str] = None) -> Optional[str]:
    """Batch 5: decide whether an article needs automatic translation.

    Returns the target language ('ar' by default) or None when the
    article is Arabic already. An unknown declared language falls back
    to a deterministic script check on title/summary.
    """
    lang = (language or "").strip().lower()
    if lang:
        return None if lang.startswith("ar") else settings.auto_translate_target_language
    if looks_arabic(title) or looks_arabic(summary):
        return None
    return settings.auto_translate_target_language


def _resolve_translation_provider():
    """Batch 69: the configured LLM provider when present, else the
    keyless MT provider (free public endpoints) when enabled."""
    provider = get_provider()
    if provider is not None:
        return provider
    if settings.auto_translate_keyless:
        return KeylessMTProvider()
    return None


_MAX_PENDING_TRANSLATIONS = 300  # Batch 81: producer/consumer backpressure


async def _pending_translation_count(session: AsyncSession) -> int:
    result = await session.execute(select(func.count(AIJob.id)).where(
        AIJob.job_type == "translation",
        AIJob.status.in_(["pending", "running"])))
    return result.scalar_one()


async def enqueue_auto_translation(session: AsyncSession, article: NewsArticle) -> bool:
    """Enqueue an automatic translation job when one is needed and a
    provider is configured. Idempotent: existing translations and
    pending/running jobs are respected. Returns True when created."""
    if not settings.auto_translate_enabled and not settings.auto_translate_keyless:
        return False
    target = auto_translate_target(article.language, article.title, article.summary)
    if not target:
        return False
    if _resolve_translation_provider() is None:
        return False
    if await _pending_translation_count(session) >= _MAX_PENDING_TRANSLATIONS:
        return False  # Batch 81: backlog cap — drain first, enqueue later
    existing = (await session.execute(select(ArticleTranslation.id).where(
        ArticleTranslation.news_article_id == article.id,
        ArticleTranslation.target_language == target))).scalars().first()
    if existing is not None:
        return False
    _job, created = await enqueue_ai_job(
        session, "translation", news_article_id=article.id, target_language=target)
    return created


_MAX_PENDING_CLUSTERING = 300  # Batch 82: backpressure like translations


async def enqueue_pending_clustering(limit: Optional[int] = None) -> dict:
    """Batch 82: enqueue event_clustering jobs for recent articles not
    yet linked to any event. Deterministic (no provider needed) —
    this is what populates the Events/Timeline pages, which stayed
    empty because nothing ever enqueued clustering jobs.
    Stats returned like the translation sweep: {"considered", "enqueued"}.
    """
    stats = {"considered": 0, "enqueued": 0}
    cap = max(1, limit or 120)
    async with AsyncSessionLocal() as session:
        pending = (await session.execute(select(func.count(AIJob.id)).where(
            AIJob.job_type == "event_clustering",
            AIJob.status.in_(["pending", "running"])))).scalar_one()
        room = _MAX_PENDING_CLUSTERING - int(pending or 0)
        if room <= 0:
            return stats
        cap = min(cap, room)
        linked_ids = select(EventSource.news_article_id).where(
            EventSource.news_article_id.is_not(None))
        queued_ids = select(AIJob.news_article_id).where(
            AIJob.job_type == "event_clustering",
            AIJob.news_article_id.is_not(None),
            AIJob.status.in_(["pending", "running"]))
        rows = (await session.execute(
            select(NewsArticle.id).where(
                NewsArticle.id.not_in(linked_ids),
                NewsArticle.id.not_in(queued_ids))
            .order_by(NewsArticle.created_at.desc()).limit(cap))).scalars().all()
        stats["considered"] = len(rows)
        for aid in rows:
            _job, created = await enqueue_ai_job(session, "event_clustering", news_article_id=aid)
            if created:
                stats["enqueued"] += 1
        await session.commit()
    return stats


async def enqueue_pending_translations(limit: Optional[int] = None) -> dict:
    """Backfill sweep (scheduler): enqueue translations for recent
    articles that have neither an Arabic translation nor a queued job.
    Breaking stories first; bounded by auto_translate_sweep_limit.
    No-ops cleanly when no AI provider is configured."""
    stats = {"considered": 0, "enqueued": 0}
    if not settings.auto_translate_enabled and not settings.auto_translate_keyless:
        return stats
    if _resolve_translation_provider() is None:
        logger.debug("auto-translation sweep skipped: no translation backend configured")
        return stats
    cap = max(1, limit or settings.auto_translate_sweep_limit)
    if settings.auto_translate_keyless:
        cap = max(cap, 150)  # Batch 69: free-MT throughput for the backlog
    target = settings.auto_translate_target_language
    translated_ids = select(ArticleTranslation.news_article_id).where(
        ArticleTranslation.target_language == target)
    queued_ids = select(AIJob.news_article_id).where(
        AIJob.job_type == "translation",
        AIJob.target_language == target,
        AIJob.status.in_(["pending", "running"]),
        AIJob.news_article_id.is_not(None))
    async with AsyncSessionLocal() as session:
        if await _pending_translation_count(session) >= _MAX_PENDING_TRANSLATIONS:
            return stats  # Batch 81: backlog cap — producer was outrunning the 80/cycle drain
        stmt = (select(NewsArticle)
                .where(~NewsArticle.id.in_(translated_ids),
                       ~NewsArticle.id.in_(queued_ids),
                       or_(NewsArticle.language.is_(None),
                           ~NewsArticle.language.ilike("ar%")))
                .order_by(NewsArticle.is_breaking.desc(),
                          NewsArticle.published_at.desc())
                .limit(cap * 3))
        articles = (await session.execute(stmt)).scalars().all()
        for article in articles:
            if stats["considered"] >= cap:
                break
            stats["considered"] += 1
            if await enqueue_auto_translation(session, article):
                stats["enqueued"] += 1
        await session.commit()
    if stats["enqueued"]:
        logger.info("auto-translation sweep: %s", stats)
    return stats
