"""Events API: intelligence list/detail, related articles/entities, manual review."""

from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict
from sqlalchemy import func, or_, select

from app.api.deps import get_current_user, require_permission
from app.core.database import AsyncSessionLocal
from app.db.models import (Country, Entity, Event, EventSocialSource, EventSource,
                           Location, NewsArticle, NewsEntity, SocialEntity, SocialPost, User)
from app.services.audit import log_action

router = APIRouter(prefix="/events", tags=["events"],
                   dependencies=[Depends(require_permission("events:read"))])


class EventBrief(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    description: Optional[str] = None
    country_id: Optional[int] = None
    location_id: Optional[int] = None
    category_id: Optional[int] = None
    start_at: datetime
    end_at: Optional[datetime] = None
    is_confirmed: bool
    confidence_score: float
    verification_status: str
    event_status: str
    ai_summary: Optional[str] = None
    article_count: int = 0
    social_post_count: int = 0
    source_count: int = 0


class EventListResponse(BaseModel):
    items: list[EventBrief]
    total: int
    page: int
    size: int


async def _counts(session, event_ids: list[int]):
    ac = {}
    pc = {}
    sc = {}
    if event_ids:
        for eid, n in (await session.execute(
                select(EventSource.event_id, func.count(EventSource.id))
                .where(EventSource.event_id.in_(event_ids), EventSource.review_status != "rejected")
                .group_by(EventSource.event_id))).all():
            ac[eid] = n
        for eid, n in (await session.execute(
                select(EventSocialSource.event_id, func.count(EventSocialSource.id))
                .where(EventSocialSource.event_id.in_(event_ids), EventSocialSource.review_status != "rejected")
                .group_by(EventSocialSource.event_id))).all():
            pc[eid] = n
        # distinct reporting news sources behind the linked articles
        rows = (await session.execute(
            select(EventSource.event_id, NewsArticle.source_id)
            .join(NewsArticle, NewsArticle.id == EventSource.news_article_id)
            .where(EventSource.event_id.in_(event_ids), EventSource.review_status != "rejected"))).all()
        per_event: dict[int, set] = {}
        for eid, sid in rows:
            per_event.setdefault(eid, set()).add(sid)
        sc = {eid: len(s) for eid, s in per_event.items()}
    return ac, pc, sc


def _brief(event: Event, ac, pc, sc) -> EventBrief:
    b = EventBrief.model_validate(event)
    b.article_count = int(ac.get(event.id, 0))
    b.social_post_count = int(pc.get(event.id, 0))
    b.source_count = int(sc.get(event.id, 0))
    return b


@router.get("", response_model=EventListResponse)
async def list_events(
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    q: Optional[str] = None,
    country_id: Optional[int] = None,
    category_id: Optional[int] = None,
    event_status: Optional[str] = None,
    verification_status: Optional[str] = None,
    date_from: Optional[datetime] = None,
    date_to: Optional[datetime] = None,
    sort: str = Query("date_desc", pattern="^(date_desc|date_asc|confidence)$"),
):
    stmt = select(Event)
    count_stmt = select(func.count()).select_from(Event)
    conditions = []
    if country_id is not None:
        conditions.append(Event.country_id == country_id)
    if category_id is not None:
        conditions.append(Event.category_id == category_id)
    if event_status:
        conditions.append(Event.event_status == event_status)
    if verification_status:
        conditions.append(Event.verification_status == verification_status)
    if date_from is not None:
        conditions.append(Event.start_at >= date_from)
    if date_to is not None:
        conditions.append(Event.start_at <= date_to)
    if q:
        like = f"%{q}%"
        conditions.append(or_(Event.title.ilike(like), Event.description.ilike(like)))
    for cond in conditions:
        stmt = stmt.where(cond)
        count_stmt = count_stmt.where(cond)
    order = {"date_desc": Event.start_at.desc(), "date_asc": Event.start_at.asc(),
             "confidence": Event.confidence_score.desc()}[sort]
    stmt = stmt.order_by(order).offset((page - 1) * size).limit(size)
    async with AsyncSessionLocal() as session:
        total = (await session.execute(count_stmt)).scalar_one()
        events = (await session.execute(stmt)).scalars().all()
        ac, pc, sc = await _counts(session, [e.id for e in events])
        return EventListResponse(items=[_brief(e, ac, pc, sc) for e in events],
                                 total=total, page=page, size=size)


@router.get("/{event_id}")
async def get_event_detail(event_id: int):
    async with AsyncSessionLocal() as session:
        event = (await session.execute(select(Event).where(
            Event.id == event_id))).scalar_one_or_none()
        if not event:
            raise HTTPException(404, "event not found")
        ac, pc, sc = await _counts(session, [event.id])

        country = None
        if event.country_id:
            c = (await session.execute(select(Country).where(
                Country.id == event.country_id))).scalar_one_or_none()
            if c:
                country = {"id": c.id, "code": c.code, "name_en": c.name_en, "name_ar": c.name_ar}
        location = None
        if event.location_id:
            loc = (await session.execute(select(Location).where(
                Location.id == event.location_id))).scalar_one_or_none()
            if loc:
                location = {"id": loc.id, "city": loc.city, "place_name": loc.place_name,
                            "latitude": loc.latitude, "longitude": loc.longitude}

        links = (await session.execute(select(EventSource, NewsArticle).join(
            NewsArticle, NewsArticle.id == EventSource.news_article_id)
            .where(EventSource.event_id == event_id)
            .order_by(NewsArticle.published_at))).all()
        social_links = (await session.execute(select(EventSocialSource, SocialPost).join(
            SocialPost, SocialPost.id == EventSocialSource.social_post_id)
            .where(EventSocialSource.event_id == event_id)
            .order_by(SocialPost.published_at))).all()

        return {
            "event": _brief(event, ac, pc, sc),
            "country": country,
            "location": location,
            "coordinates_note": ("from linked location record" if location and
                                 location["latitude"] is not None else
                                 "no verified coordinates stored for this event"),
            "start_at_note": "earliest linked source publication time (not an invented event time)",
            "articles": [{
                "id": a.id, "title": a.title, "url": a.url, "published_at": a.published_at,
                "relation": link.relation, "confidence": link.confidence,
                "reason": link.reason, "review_status": link.review_status,
            } for link, a in links],
            "social_posts": [{
                "id": p.id, "platform": p.platform, "account_name": p.account_name,
                "url": p.url, "published_at": p.published_at,
                "relation": link.relation, "confidence": link.confidence,
                "reason": link.reason, "review_status": link.review_status,
            } for link, p in social_links],
        }


@router.get("/{event_id}/articles")
async def get_event_articles(event_id: int,
                             page: int = Query(1, ge=1),
                             size: int = Query(20, ge=1, le=100)):
    async with AsyncSessionLocal() as session:
        event = (await session.execute(select(Event).where(
            Event.id == event_id))).scalar_one_or_none()
        if not event:
            raise HTTPException(404, "event not found")
        base = (select(NewsArticle).join(EventSource, EventSource.news_article_id == NewsArticle.id)
                .where(EventSource.event_id == event_id, EventSource.review_status != "rejected"))
        total = (await session.execute(select(func.count()).select_from(base.subquery()))).scalar_one()
        articles = (await session.execute(base.order_by(NewsArticle.published_at)
                                          .offset((page - 1) * size).limit(size))).scalars().all()
        return {"event_id": event_id, "total": total, "page": page, "size": size, "items": [{
            "id": a.id, "title": a.title, "url": a.url, "language": a.language,
            "published_at": a.published_at, "source_id": a.source_id,
        } for a in articles]}


@router.get("/{event_id}/entities")
async def get_event_entities(event_id: int):
    async with AsyncSessionLocal() as session:
        event = (await session.execute(select(Event).where(
            Event.id == event_id))).scalar_one_or_none()
        if not event:
            raise HTTPException(404, "event not found")
        article_ids = (await session.execute(select(EventSource.news_article_id).where(
            EventSource.event_id == event_id, EventSource.review_status != "rejected"))).scalars().all()
        entities = []
        if article_ids:
            rows = (await session.execute(
                select(Entity, func.count(NewsEntity.id))
                .join(NewsEntity, NewsEntity.entity_id == Entity.id)
                .where(NewsEntity.news_article_id.in_(article_ids))
                .group_by(Entity.id).order_by(func.count(NewsEntity.id).desc()).limit(50))).all()
            entities = [{"id": e.id, "type": e.entity_type, "value": e.value,
                         "language": e.language, "article_count": n} for e, n in rows]
        return {"event_id": event_id, "entities": entities}


class ReviewRequest(BaseModel):
    review_status: str  # confirmed | rejected | auto


class AttachArticleRequest(BaseModel):
    article_id: int
    relation: str = "related"


@router.patch("/{event_id}/sources/{article_id}")
async def review_event_source(event_id: int, article_id: int, payload: ReviewRequest,
                              request: Request, user: User = Depends(require_permission("events:review"))):
    """Manual correction of an automatic cluster assignment."""
    if payload.review_status not in ("confirmed", "rejected", "auto"):
        raise HTTPException(422, "review_status must be confirmed, rejected or auto")
    async with AsyncSessionLocal() as session:
        link = (await session.execute(select(EventSource).where(
            EventSource.event_id == event_id, EventSource.news_article_id == article_id))).scalar_one_or_none()
        if not link:
            raise HTTPException(404, "event-article link not found")
        link.review_status = payload.review_status
        await log_action(session, user_id=user.id, action="event_source.review",
                         resource_type="event", resource_id=event_id,
                         details={"article_id": article_id, "review_status": payload.review_status},
                         user_agent=request.headers.get("user-agent"))
        await session.commit()
        return {"event_id": event_id, "article_id": article_id,
                "review_status": link.review_status}


@router.post("/{event_id}/sources")
async def attach_article_to_event(event_id: int, payload: AttachArticleRequest,
                                  request: Request, user: User = Depends(require_permission("events:review"))):
    async with AsyncSessionLocal() as session:
        event = (await session.execute(select(Event).where(
            Event.id == event_id))).scalar_one_or_none()
        if not event:
            raise HTTPException(404, "event not found")
        article = (await session.execute(select(NewsArticle).where(
            NewsArticle.id == payload.article_id))).scalar_one_or_none()
        if not article:
            raise HTTPException(404, "article not found")
        link = (await session.execute(select(EventSource).where(
            EventSource.event_id == event_id, EventSource.news_article_id == payload.article_id))).scalar_one_or_none()
        if link:
            link.review_status = "confirmed"
            link.relation = payload.relation
        else:
            link = EventSource(event_id=event_id, news_article_id=payload.article_id,
                               relation=payload.relation, confidence=None,
                               reason="manually attached by an operator", review_status="confirmed")
            session.add(link)
        await log_action(session, user_id=user.id, action="event_source.attach",
                         resource_type="event", resource_id=event_id,
                         details={"article_id": payload.article_id},
                         user_agent=request.headers.get("user-agent"))
        await session.commit()
        return {"event_id": event_id, "article_id": payload.article_id,
                "review_status": "confirmed"}
