"""Multimedia intelligence router: gallery feed, detail, stats, types."""

from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict
from sqlalchemy import func, or_, select

from app.api.deps import require_permission
from app.core.database import AsyncSessionLocal
from app.db.models import MediaAsset, NewsArticle, SocialPost

router = APIRouter(prefix="/media", tags=["media"],
                   dependencies=[Depends(require_permission("media:read"))])


class MediaRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    type: str
    url: str
    thumbnail_url: Optional[str] = None
    platform: Optional[str] = None
    caption: Optional[str] = None
    mime_type: Optional[str] = None
    duration_seconds: Optional[int] = None
    size_bytes: Optional[int] = None
    source_id: Optional[int] = None
    news_article_id: Optional[int] = None
    social_post_id: Optional[int] = None
    created_at: Optional[datetime] = None


class MediaListResponse(BaseModel):
    items: list[MediaRead]
    total: int
    page: int
    size: int


@router.get("/stats")
async def media_stats():
    async with AsyncSessionLocal() as session:
        total = (await session.execute(select(func.count()).select_from(MediaAsset))).scalar_one()
        by_type = (await session.execute(
            select(MediaAsset.type, func.count(MediaAsset.id)).group_by(MediaAsset.type)
            .order_by(func.count(MediaAsset.id).desc()))).all()
        by_platform = (await session.execute(
            select(MediaAsset.platform, func.count(MediaAsset.id))
            .where(MediaAsset.platform.is_not(None)).group_by(MediaAsset.platform)
            .order_by(func.count(MediaAsset.id).desc()))).all()
        linked_articles = (await session.execute(
            select(func.count(func.distinct(MediaAsset.news_article_id)))
            .where(MediaAsset.news_article_id.is_not(None)))).scalar_one()
        linked_posts = (await session.execute(
            select(func.count(func.distinct(MediaAsset.social_post_id)))
            .where(MediaAsset.social_post_id.is_not(None)))).scalar_one()
        latest = (await session.execute(select(func.max(MediaAsset.created_at)))).scalar_one()
    return {
        "total_assets": total,
        "by_type": [{"type": t, "count": n} for t, n in by_type],
        "by_platform": [{"platform": p, "count": n} for p, n in by_platform],
        "linked_articles": linked_articles,
        "linked_social_posts": linked_posts,
        "latest_collected_at": latest,
    }


@router.get("/types")
async def media_types():
    async with AsyncSessionLocal() as session:
        rows = (await session.execute(
            select(MediaAsset.type, func.count(MediaAsset.id)).group_by(MediaAsset.type)
            .order_by(func.count(MediaAsset.id).desc()))).all()
    return {"types": [{"type": t, "count": n} for t, n in rows]}


@router.get("", response_model=MediaListResponse)
async def list_media(
    page: int = Query(1, ge=1),
    size: int = Query(24, ge=1, le=100),
    type: Optional[str] = None,
    platform: Optional[str] = None,
    q: Optional[str] = None,
    date_from: Optional[datetime] = None,
    date_to: Optional[datetime] = None,
    sort: str = Query("date_desc", pattern="^(date_desc|date_asc)$"),
):
    stmt = select(MediaAsset)
    count_stmt = select(func.count()).select_from(MediaAsset)
    conditions = []
    if type:
        conditions.append(MediaAsset.type == type)
    if platform:
        conditions.append(MediaAsset.platform == platform)
    if date_from is not None:
        conditions.append(MediaAsset.created_at >= date_from)
    if date_to is not None:
        conditions.append(MediaAsset.created_at <= date_to)
    if q:
        like = f"%{q}%"
        conditions.append(or_(MediaAsset.caption.ilike(like), MediaAsset.url.ilike(like)))
    for cond in conditions:
        stmt = stmt.where(cond)
        count_stmt = count_stmt.where(cond)
    order = (MediaAsset.created_at.desc() if sort == "date_desc" else MediaAsset.created_at.asc())
    stmt = stmt.order_by(order).offset((page - 1) * size).limit(size)
    async with AsyncSessionLocal() as session:
        total = (await session.execute(count_stmt)).scalar_one()
        items = (await session.execute(stmt)).scalars().all()
        return MediaListResponse(
            items=[MediaRead.model_validate(m) for m in items],
            total=total, page=page, size=size)


@router.get("/{media_id}")
async def get_media_detail(media_id: int):
    async with AsyncSessionLocal() as session:
        asset = (await session.execute(select(MediaAsset).where(
            MediaAsset.id == media_id))).scalar_one_or_none()
        if not asset:
            raise HTTPException(404, "media asset not found")

        article = None
        if asset.news_article_id:
            a = (await session.execute(select(NewsArticle).where(
                NewsArticle.id == asset.news_article_id))).scalar_one_or_none()
            if a:
                article = {"id": a.id, "title": a.title, "url": a.url,
                           "published_at": a.published_at}

        post = None
        if asset.social_post_id:
            p = (await session.execute(select(SocialPost).where(
                SocialPost.id == asset.social_post_id))).scalar_one_or_none()
            if p:
                post = {"id": p.id, "platform": p.platform, "account_name": p.account_name,
                        "url": p.url, "published_at": p.published_at,
                        "post_text": (p.post_text or "")[:300]}

        return {
            "asset": MediaRead.model_validate(asset),
            "related_article": article,
            "related_social_post": post,
            "metadata": asset.media_metadata or {},
        }
