"""Batch 10: free-tier storage guardrail.

The free databases are tiny (Neon free: 0.5GB) while ~130 sources
ingest continuously. Once a day the scheduler purges articles and
social posts older than ``RETENTION_MAX_AGE_DAYS`` (default 90), in
bounded batches so no single DELETE stalls the small Postgres.
Bookmarked articles are exempt — a saved article is never silently
deleted. Child rows (translations, media assets, AI jobs, bookmarks
of purged parents) disappear via their ON DELETE CASCADE FKs; media
assets are also deleted explicitly first so the intent is plain.
"""

from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy import and_, delete, or_, select

from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.core.logging import get_logger
from app.db.models import Bookmark, MediaAsset, NewsArticle, SocialPost

logger = get_logger(__name__)


def retention_cutoff(now: Optional[datetime] = None) -> Optional[datetime]:
    """Cutoff below which content is purged; None when retention is off."""
    days = int(settings.retention_max_age_days or 0)
    if days <= 0:
        return None
    return (now or datetime.now(timezone.utc)) - timedelta(days=days)


def _old_article_ids_stmt(cutoff: datetime, limit: int):
    bookmarked = select(Bookmark.news_article_id)
    return (
        select(NewsArticle.id)
        .where(
            or_(
                NewsArticle.published_at < cutoff,
                and_(
                    NewsArticle.published_at.is_(None),
                    NewsArticle.fetched_at < cutoff,
                ),
            ),
            ~NewsArticle.id.in_(bookmarked),
        )
        .order_by(NewsArticle.fetched_at.asc())
        .limit(limit)
    )


def _old_social_ids_stmt(cutoff: datetime, limit: int):
    return (
        select(SocialPost.id)
        .where(
            or_(
                SocialPost.published_at < cutoff,
                and_(
                    SocialPost.published_at.is_(None),
                    SocialPost.fetched_at < cutoff,
                ),
            )
        )
        .order_by(SocialPost.fetched_at.asc())
        .limit(limit)
    )


async def purge_old_content(
    session,
    cutoff: datetime,
    *,
    batch_size: Optional[int] = None,
    max_batches: Optional[int] = None,
) -> dict:
    """Delete batches of content older than cutoff (commits per batch)."""
    batch_size = int(batch_size or settings.retention_batch_size or 1000)
    max_batches = int(max_batches or settings.retention_max_batches or 5)
    stats = {"articles": 0, "social_posts": 0, "media_assets": 0}

    for _ in range(max_batches):
        ids = (await session.execute(
            _old_article_ids_stmt(cutoff, batch_size))).scalars().all()
        if not ids:
            break
        res = await session.execute(
            delete(MediaAsset).where(MediaAsset.news_article_id.in_(ids)))
        if res.rowcount and res.rowcount > 0:
            stats["media_assets"] += int(res.rowcount)
        await session.execute(
            delete(NewsArticle).where(NewsArticle.id.in_(ids)))
        stats["articles"] += len(ids)
        await session.commit()

    for _ in range(max_batches):
        ids = (await session.execute(
            _old_social_ids_stmt(cutoff, batch_size))).scalars().all()
        if not ids:
            break
        res = await session.execute(
            delete(MediaAsset).where(MediaAsset.social_post_id.in_(ids)))
        if res.rowcount and res.rowcount > 0:
            stats["media_assets"] += int(res.rowcount)
        await session.execute(
            delete(SocialPost).where(SocialPost.id.in_(ids)))
        stats["social_posts"] += len(ids)
        await session.commit()

    return stats


async def run_retention_sweep() -> dict:
    """Scheduler entry point: no-op cleanly when retention is disabled."""
    cutoff = retention_cutoff()
    if cutoff is None:
        logger.debug("retention sweep skipped: disabled (RETENTION_MAX_AGE_DAYS=0)")
        return {"enabled": False, "articles": 0, "social_posts": 0, "media_assets": 0}
    async with AsyncSessionLocal() as session:
        stats = await purge_old_content(session, cutoff)
    if stats["articles"] or stats["social_posts"]:
        logger.info("retention sweep purged: %s (cutoff %s)", stats, cutoff.isoformat())
    return {"enabled": True, "cutoff": cutoff.isoformat(), **stats}


async def storage_summary(session) -> dict:
    """Row counts + retention config for /stats/storage (Batch 11).

    Gives the operator a free-tier early warning: if the article
    count keeps climbing toward the Neon free ceiling while retention
    is disabled, the System Health page shows it before Postgres
    refuses writes.
    """
    from sqlalchemy import func

    from app.db.models import NewsSource

    async def _count(stmt) -> int:
        return int((await session.execute(stmt)).scalar_one() or 0)

    articles = await _count(select(func.count()).select_from(NewsArticle))
    social = await _count(select(func.count()).select_from(SocialPost))
    media = await _count(select(func.count()).select_from(MediaAsset))
    bookmarks = await _count(select(func.count()).select_from(Bookmark))
    active_sources = await _count(
        select(func.count()).select_from(NewsSource)
        .where(NewsSource.is_active.is_(True)))
    oldest = (await session.execute(
        select(func.min(NewsArticle.fetched_at)))).scalar_one()
    newest = (await session.execute(
        select(func.max(NewsArticle.fetched_at)))).scalar_one()
    cutoff = retention_cutoff()
    return {
        "articles": articles,
        "social_posts": social,
        "media_assets": media,
        "bookmarks": bookmarks,
        "active_sources": active_sources,
        "oldest_article_at": oldest.isoformat() if oldest else None,
        "newest_article_at": newest.isoformat() if newest else None,
        "retention_enabled": cutoff is not None,
        "retention_max_age_days": int(settings.retention_max_age_days or 0),
        "retention_cutoff": cutoff.isoformat() if cutoff else None,
    }
