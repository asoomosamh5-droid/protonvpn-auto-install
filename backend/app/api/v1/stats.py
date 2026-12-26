"""Dashboard statistics aggregated from real database rows."""

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import func, select

from app.api.deps import require_permission
from app.core.database import AsyncSessionLocal
from app.db.models import Category, CollectionJob, Country, NewsArticle, NewsSource
from app.services.retention import storage_summary

router = APIRouter(prefix="/stats", tags=["stats"],
                   dependencies=[Depends(require_permission("stats:read"))])


@router.get("/dashboard")
async def dashboard_stats():
    now = datetime.now(timezone.utc)
    day_ago = now - timedelta(hours=24)
    async with AsyncSessionLocal() as session:
        total_articles = (await session.execute(
            select(func.count()).select_from(NewsArticle))).scalar_one()
        breaking = (await session.execute(
            select(func.count()).select_from(NewsArticle).where(
                NewsArticle.is_breaking.is_(True)))).scalar_one()
        latest_24h = (await session.execute(
            select(func.count()).select_from(NewsArticle).where(
                NewsArticle.published_at >= day_ago))).scalar_one()
        active_sources = (await session.execute(
            select(func.count()).select_from(NewsSource).where(
                NewsSource.is_active.is_(True)))).scalar_one()
        total_sources = (await session.execute(
            select(func.count()).select_from(NewsSource))).scalar_one()
        failed_24h = (await session.execute(
            select(func.count()).select_from(CollectionJob).where(
                CollectionJob.status == "failed", CollectionJob.created_at >= day_ago))).scalar_one()
        last_success = (await session.execute(
            select(func.max(CollectionJob.finished_at)).where(
                CollectionJob.status == "completed"))).scalar_one()

        by_country_rows = (await session.execute(
            select(Country.code, Country.name_en, Country.name_ar, func.count(NewsArticle.id))
            .join(NewsArticle, NewsArticle.country_id == Country.id)
            .group_by(Country.id).order_by(func.count(NewsArticle.id).desc()).limit(15))).all()
        by_category_rows = (await session.execute(
            select(Category.id, Category.name, Category.slug, Category.color, func.count(NewsArticle.id))
            .join(NewsArticle, NewsArticle.category_id == Category.id)
            .group_by(Category.id).order_by(func.count(NewsArticle.id).desc()).limit(15))).all()
        by_language_rows = (await session.execute(
            select(NewsArticle.language, func.count(NewsArticle.id))
            .where(NewsArticle.language.is_not(None))
            .group_by(NewsArticle.language)
            .order_by(func.count(NewsArticle.id).desc()).limit(15))).all()

        sources = (await session.execute(select(NewsSource).order_by(NewsSource.name))).scalars().all()
        recent_jobs = (await session.execute(
            select(CollectionJob).order_by(CollectionJob.created_at.desc()).limit(10))).scalars().all()
        source_names = {s.id: s.name for s in sources}

    return {
        "total_articles": total_articles,
        "breaking_articles": breaking,
        "latest_24h": latest_24h,
        "active_sources": active_sources,
        "inactive_sources": total_sources - active_sources,
        "total_sources": total_sources,
        "failed_jobs_24h": failed_24h,
        "last_successful_collection": last_success,
        "by_country": [{"code": c, "name_en": en, "name_ar": ar, "count": n}
                       for c, en, ar, n in by_country_rows],
        "by_category": [{"id": i, "name": nm, "slug": sl, "color": col, "count": n}
                        for i, nm, sl, col, n in by_category_rows],
        "by_language": [{"language": lang, "count": n} for lang, n in by_language_rows],
        "sources": [{
            "id": s.id, "name": s.name, "type": s.type, "is_active": s.is_active,
            "sync_status": s.sync_status, "last_sync_at": s.last_sync_at, "error_count": s.error_count,
        } for s in sources],
        "recent_jobs": [{
            "id": j.id, "source_id": j.source_id, "source_name": source_names.get(j.source_id),
            "job_type": j.job_type, "status": j.status, "started_at": j.started_at,
            "finished_at": j.finished_at, "items_collected": j.items_collected,
            "error_message": j.error_message,
        } for j in recent_jobs],
    }


@router.get("/storage")
async def storage_stats():
    """Free-tier storage snapshot + retention config (Batch 11).

    Same stats:read gate as the dashboard endpoint (router-level).
    Row counts are exact COUNT(*)s — cheap at free-tier scale and
    they are the operator's early warning before Neon fills up.
    """
    async with AsyncSessionLocal() as session:
        return await storage_summary(session)
