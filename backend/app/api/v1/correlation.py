"""Correlation API: event-news matching results with persistence and review."""

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, require_permission
from app.core.database import AsyncSessionLocal
from app.db.models import Event, EventSource, User
from app.services.audit import log_action
from app.services.correlation.service import EventCorrelationService

router = APIRouter(prefix="/correlation", tags=["correlation"])


class PersistRequest(BaseModel):
    event_id: int
    article_id: int
    relation: str = "related"
    spatial_threshold_km: float = 500.0
    temporal_window_hours: float = 168.0


class ReviewRequest(BaseModel):
    review_status: str  # confirmed | rejected | auto


@router.get("/news-to-events")
async def news_to_events(
    spatial_threshold_km: float = Query(500.0, gt=0),
    temporal_window_hours: float = Query(168.0, gt=0),
    user: User = Depends(require_permission("events:review")),
):
    """Match news articles to events using spatial + temporal confidence (RBAC-protected)."""
    async with AsyncSessionLocal() as session:
        svc = EventCorrelationService(session)
        matches = await svc.match_news_to_events(
            spatial_threshold_km=spatial_threshold_km,
            temporal_window_hours=temporal_window_hours,
        )
        return {"matches": matches}


@router.get("/sources-to-events")
async def sources_to_events(
    spatial_threshold_km: float = Query(500.0, gt=0),
    temporal_window_hours: float = Query(168.0, gt=0),
    user: User = Depends(require_permission("events:review")),
):
    """Match news sources to events via their articles (RBAC-protected)."""
    async with AsyncSessionLocal() as session:
        svc = EventCorrelationService(session)
        matches = await svc.match_sources_to_events(
            spatial_threshold_km=spatial_threshold_km,
            temporal_window_hours=temporal_window_hours,
        )
        return {"matches": matches}


@router.post("/persist")
async def persist_correlation(
    payload: PersistRequest,
    request: Request,
    user: User = Depends(require_permission("events:review")),
):
    """Persist a computed correlation as an EventSource with evidence."""
    async with AsyncSessionLocal() as session:
        svc = EventCorrelationService(session)
        conf = await svc.compute_confidence(
            article_id=payload.article_id,
            event_id=payload.event_id,
            spatial_threshold_km=payload.spatial_threshold_km,
            temporal_window_hours=payload.temporal_window_hours,
        )
        if conf is None:
            raise HTTPException(404, "article or event not found")

        link = (await session.execute(select(EventSource).where(
            EventSource.event_id == payload.event_id,
            EventSource.news_article_id == payload.article_id))).scalar_one_or_none()

        from app.services.correlation.matcher import match_reason
        reason = match_reason(conf["spatial"], conf["temporal"])
        overall = conf["overall"]
        # Map overall tier to float confidence for existing EventSource.confidence column
        float_conf = {"VERY_HIGH": 0.95, "HIGH": 0.85, "MEDIUM": 0.65, "LOW": 0.4,
                      "INSUFFICIENT": 0.0, "REJECTED": 0.0}.get(overall, 0.0)

        if link:
            link.confidence = float_conf
            link.reason = reason
            link.relation = payload.relation
            link.review_status = "auto"
        else:
            link = EventSource(
                event_id=payload.event_id,
                news_article_id=payload.article_id,
                relation=payload.relation,
                confidence=float_conf,
                reason=reason,
                review_status="auto",
            )
            session.add(link)

        await log_action(session, user_id=user.id, action="correlation.persist",
                         resource_type="event", resource_id=payload.event_id,
                         details={"article_id": payload.article_id,
                                  "spatial": conf["spatial"], "temporal": conf["temporal"],
                                  "overall": overall, "reason": reason},
                         user_agent=request.headers.get("user-agent"))
        await session.commit()
        return {"event_id": payload.event_id, "article_id": payload.article_id,
                "confidence": overall, "confidence_float": float_conf,
                "spatial": conf["spatial"], "temporal": conf["temporal"],
                "reason": reason, "review_status": "auto"}


@router.patch("/{event_id}/sources/{article_id}/review")
async def review_correlation(
    event_id: int,
    article_id: int,
    payload: ReviewRequest,
    request: Request,
    user: User = Depends(require_permission("events:review")),
):
    """Human review of a persisted correlation (confirmed/rejected/auto)."""
    if payload.review_status not in ("confirmed", "rejected", "auto"):
        raise HTTPException(422, "review_status must be confirmed, rejected or auto")
    async with AsyncSessionLocal() as session:
        link = (await session.execute(select(EventSource).where(
            EventSource.event_id == event_id,
            EventSource.news_article_id == article_id))).scalar_one_or_none()
        if not link:
            raise HTTPException(404, "correlation link not found")
        link.review_status = payload.review_status
        await log_action(session, user_id=user.id, action="correlation.review",
                         resource_type="event", resource_id=event_id,
                         details={"article_id": article_id, "review_status": payload.review_status},
                         user_agent=request.headers.get("user-agent"))
        await session.commit()
        return {"event_id": event_id, "article_id": article_id,
                "review_status": link.review_status}


@router.get("/events/{event_id}/correlations")
async def list_event_correlations(
    event_id: int,
    user: User = Depends(require_permission("events:review")),
):
    """List persisted correlations for an event with evidence."""
    async with AsyncSessionLocal() as session:
        event = (await session.execute(select(Event).where(
            Event.id == event_id))).scalar_one_or_none()
        if not event:
            raise HTTPException(404, "event not found")
        links = (await session.execute(select(EventSource).where(
            EventSource.event_id == event_id).order_by(EventSource.id.desc()))).scalars().all()
        return {
            "event_id": event_id,
            "items": [{
                "id": link.id,
                "news_article_id": link.news_article_id,
                "relation": link.relation,
                "confidence": link.confidence,
                "reason": link.reason,
                "review_status": link.review_status,
            } for link in links],
        }
