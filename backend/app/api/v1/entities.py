"""Entities API: explorer list, profiles, related articles/events, manual merge."""

from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, or_, select

from app.ai.resolution import entity_profile, merge_entities
from app.api.deps import get_current_user, require_permission
from app.core.database import AsyncSessionLocal
from app.db.models import Country, Entity, Event, NewsArticle, NewsEntity, SocialEntity, User
from app.services.audit import log_action

router = APIRouter(prefix="/entities", tags=["entities"],
                   dependencies=[Depends(require_permission("entities:read"))])


class EntityBrief(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    entity_type: str
    value: str
    normalized_value: str
    language: Optional[str] = None
    aliases: list = Field(default_factory=list)
    article_count: int = 0
    social_post_count: int = 0
    canonical_entity_id: Optional[int] = None


class EntityListResponse(BaseModel):
    items: list[EntityBrief]
    total: int
    page: int
    size: int


@router.get("", response_model=EntityListResponse)
async def list_entities(
    page: int = Query(1, ge=1),
    size: int = Query(25, ge=1, le=100),
    type: Optional[str] = None,
    q: Optional[str] = None,
    language: Optional[str] = None,
    sort: str = Query("count_desc", pattern="^(count_desc|name|type)$"),
):
    stmt = select(Entity)
    count_stmt = select(func.count()).select_from(Entity)
    conditions = []
    if type:
        conditions.append(Entity.entity_type == type)
    if language:
        conditions.append(Entity.language == language)
    if q:
        like = f"%{q}%"
        conditions.append(or_(Entity.value.ilike(like), Entity.normalized_value.ilike(like)))
    for cond in conditions:
        stmt = stmt.where(cond)
        count_stmt = count_stmt.where(cond)

    article_counts = (select(NewsEntity.entity_id, func.count(NewsEntity.id).label("n"))
                      .group_by(NewsEntity.entity_id).subquery())
    post_counts = (select(SocialEntity.entity_id, func.count(SocialEntity.id).label("n"))
                   .group_by(SocialEntity.entity_id).subquery())
    stmt = (stmt.outerjoin(article_counts, article_counts.c.entity_id == Entity.id)
            .outerjoin(post_counts, post_counts.c.entity_id == Entity.id)
            .add_columns(func.coalesce(article_counts.c.n, 0), func.coalesce(post_counts.c.n, 0)))
    if sort == "count_desc":
        stmt = stmt.order_by((func.coalesce(article_counts.c.n, 0) + func.coalesce(post_counts.c.n, 0)).desc(), Entity.id)
    elif sort == "name":
        stmt = stmt.order_by(Entity.value)
    else:
        stmt = stmt.order_by(Entity.entity_type, Entity.value)
    stmt = stmt.offset((page - 1) * size).limit(size)

    async with AsyncSessionLocal() as session:
        total = (await session.execute(count_stmt)).scalar_one()
        rows = (await session.execute(stmt)).all()
        items = []
        for entity, ac, pc in rows:
            brief = EntityBrief.model_validate(entity)
            brief.article_count = int(ac)
            brief.social_post_count = int(pc)
            brief.canonical_entity_id = (entity.entity_metadata or {}).get("canonical_entity_id")
            items.append(brief)
        return EntityListResponse(items=items, total=total, page=page, size=size)


@router.get("/types")
async def entity_types():
    async with AsyncSessionLocal() as session:
        rows = (await session.execute(select(Entity.entity_type, func.count(Entity.id))
                                      .group_by(Entity.entity_type)
                                      .order_by(func.count(Entity.id).desc()))).all()
    return {"types": [{"type": t, "count": n} for t, n in rows]}


@router.get("/{entity_id}")
async def get_entity_detail(entity_id: int):
    async with AsyncSessionLocal() as session:
        entity = (await session.execute(select(Entity).where(
            Entity.id == entity_id))).scalar_one_or_none()
        if not entity:
            raise HTTPException(404, "entity not found")
        return await entity_profile(session, entity)


@router.get("/{entity_id}/articles")
async def get_entity_articles(entity_id: int,
                              page: int = Query(1, ge=1),
                              size: int = Query(20, ge=1, le=100)):
    async with AsyncSessionLocal() as session:
        entity = (await session.execute(select(Entity).where(
            Entity.id == entity_id))).scalar_one_or_none()
        if not entity:
            raise HTTPException(404, "entity not found")
        # Include canonical-group siblings (exact-normalized same type).
        group = (await session.execute(select(Entity.id).where(
            Entity.entity_type == entity.entity_type,
            Entity.normalized_value == entity.normalized_value))).scalars().all()
        base = (select(NewsArticle, NewsEntity.confidence, NewsEntity.mention_text,
                       NewsEntity.model, NewsEntity.extracted_at)
                .join(NewsEntity, NewsEntity.news_article_id == NewsArticle.id)
                .where(NewsEntity.entity_id.in_(group)))
        total = (await session.execute(select(func.count()).select_from(
            select(NewsEntity.news_article_id).where(NewsEntity.entity_id.in_(group)).subquery()))).scalar_one()
        rows = (await session.execute(base.order_by(NewsArticle.published_at.desc())
                                      .offset((page - 1) * size).limit(size))).all()
        return {
            "entity_id": entity_id, "total": total, "page": page, "size": size,
            "items": [{
                "id": a.id, "title": a.title, "url": a.url, "language": a.language,
                "published_at": a.published_at, "confidence": conf,
                "mention_text": mention, "model": model, "extracted_at": extracted,
            } for a, conf, mention, model, extracted in rows],
        }


@router.get("/{entity_id}/events")
async def get_entity_events(entity_id: int):
    async with AsyncSessionLocal() as session:
        entity = (await session.execute(select(Entity).where(
            Entity.id == entity_id))).scalar_one_or_none()
        if not entity:
            raise HTTPException(404, "entity not found")
        group = (await session.execute(select(Entity.id).where(
            Entity.entity_type == entity.entity_type,
            Entity.normalized_value == entity.normalized_value))).scalars().all()
        from app.db.models import EventSource
        rows = (await session.execute(
            select(Event).join(EventSource, EventSource.event_id == Event.id)
            .join(NewsEntity, NewsEntity.news_article_id == EventSource.news_article_id)
            .where(NewsEntity.entity_id.in_(group), EventSource.review_status != "rejected")
            .distinct().order_by(Event.start_at.desc()))).scalars().all()
        return {"entity_id": entity_id, "events": [{
            "id": e.id, "title": e.title, "event_status": e.event_status,
            "verification_status": e.verification_status, "start_at": e.start_at,
            "confidence_score": e.confidence_score,
        } for e in rows]}


class MergeRequest(BaseModel):
    into_entity_id: int


@router.post("/{entity_id}/merge")
async def merge_entity(entity_id: int, payload: MergeRequest, request: Request,
                       user: User = Depends(get_current_user)):
    """Human-approved merge of an alias entity into a canonical entity."""
    if payload.into_entity_id == entity_id:
        raise HTTPException(422, "cannot merge an entity into itself")
    async with AsyncSessionLocal() as session:
        try:
            result = await merge_entities(session, entity_id, payload.into_entity_id)
        except LookupError:
            raise HTTPException(404, "entity not found")
        except ValueError as exc:
            raise HTTPException(422, str(exc))
        await log_action(session, user_id=user.id, action="entity.merge",
                         resource_type="entity", resource_id=entity_id,
                         details=result, user_agent=request.headers.get("user-agent"))
        await session.commit()
        return result
