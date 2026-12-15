"""Event Correlation Service — orchestrates matcher with async DB queries and persistence."""

from datetime import datetime, timezone, timedelta
from typing import Optional

from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import AsyncSessionLocal
from app.db.models import Event, NewsArticle, NewsSource, Location, Country
from app.services.correlation.matcher import (
    compute_match_confidence,
    match_reason,
    bbox_intersection,
)


class EventCorrelationService:
    """Compute event correlations using spatial + temporal matching."""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def _load_article_coords(self, article_ids: list[int]) -> dict[int, tuple[Optional[float], Optional[float]]]:
        """Pre-load article locations: article_id -> (lat, lon) or (None, None)."""
        if not article_ids:
            return {}
        stmt = (
            select(NewsArticle.id, Location.latitude, Location.longitude)
            .join(Location, Location.id == NewsArticle.location_id)
            .where(NewsArticle.id.in_(article_ids))
        )
        result = await self.session.execute(stmt)
        coords = {row[0]: (float(row[1]), float(row[2])) for row in result if row[1] is not None and row[2] is not None}
        # Fill missing with (None, None)
        return {aid: coords.get(aid, (None, None)) for aid in article_ids}

    async def _load_event_coords(self, event_ids: list[int]) -> dict[int, tuple[Optional[float], Optional[float]]]:
        """Pre-load event locations: event_id -> (lat, lon) or (None, None)."""
        if not event_ids:
            return {}
        stmt = (
            select(Event.id, Location.latitude, Location.longitude)
            .join(Location, Location.id == Event.location_id)
            .where(Event.id.in_(event_ids))
        )
        result = await self.session.execute(stmt)
        coords = {row[0]: (float(row[1]), float(row[2])) for row in result if row[1] is not None and row[2] is not None}
        return {eid: coords.get(eid, (None, None)) for eid in event_ids}

    async def match_news_to_events(
        self,
        spatial_threshold_km: float = 500.0,
        temporal_window_hours: float = 168.0,
        article_limit: int = 500,
        event_limit: int = 50,
    ) -> list[dict]:
        """Match news articles to events with confidence breakdown + persistence.

        Persists top matches as EventSource records with evidence breakdown,
        enabling human review and audit history.
        """
        # Load events
        events = (
            await self.session.execute(
                select(Event).where(Event.is_confirmed.is_not(False))
                .order_by(Event.start_at.desc())
                .limit(event_limit)
            )
        ).scalars().all()

        if not events:
            return []

        # Load articles with locations
        articles = (
            await self.session.execute(
                select(NewsArticle).where(NewsArticle.published_at.is_not(None))
                .order_by(NewsArticle.published_at.desc())
                .limit(article_limit)
            )
        ).scalars().all()

        if not articles:
            return []

        article_ids = [a.id for a in articles]
        event_ids = [e.id for e in events]

        article_coords = await self._load_article_coords(article_ids)
        event_coords = await self._load_event_coords(event_ids)

        results = []
        persisted = 0

        for article in articles:
            a_coords = article_coords.get(article.id, (None, None))
            a_pub = article.published_at

            for event in events:
                e_coords = event_coords.get(event.id, (None, None))
                e_start = event.start_at

                conf = compute_match_confidence(
                    article_lat=a_coords[0], article_lon=a_coords[1],
                    event_lat=e_coords[0], event_lon=e_coords[1],
                    article_published=a_pub, event_start=e_start,
                    max_km=spatial_threshold_km,
                    window_hours=temporal_window_hours,
                )

                # Skip if overall INSUFFICIENT or worse (no match)
                if conf["overall"] in ("INSUFFICIENT", "REJECTED"):
                    continue

                # Build result entry
                results.append({
                    "news_article_id": article.id,
                    "news_article_title": article.title[:80] if article.title else "",
                    "event_id": event.id,
                    "event_title": event.title[:80] if event.title else "",
                    "confidence": conf,
                    "match_reason": match_reason(conf["spatial"], conf["temporal"]),
                })

                # Persist as EventSource with evidence breakdown
                float_conf = {"VERY_HIGH": 0.95, "HIGH": 0.85, "MEDIUM": 0.65, "LOW": 0.4}.get(conf["overall"], 0.0)
                reason = f"spatial={conf['spatial']};temporal={conf['temporal']}"
                link = (await session.execute(select(EventSource).where(
                    EventSource.event_id == event.id,
                    EventSource.news_article_id == article.id))).scalar_one_or_none()
                if not link:
                    link = EventSource(
                        event_id=event.id,
                        news_article_id=article.id,
                        relation="correlation",
                        confidence=float_conf,
                        reason=reason,
                        review_status="auto",
                    )
                    session.add(link)
                    persisted += 1

        if persisted > 0:
            await session.commit()

        # Sort by overall confidence descending, then by time proximity
        def sort_key(r):
            rank = {"VERY_HIGH": 4, "HIGH": 3, "MEDIUM": 2, "LOW": 1, "INSUFFICIENT": 0, "REJECTED": -1}
            return (-rank.get(r["confidence"]["overall"], 0), r["confidence"]["time_diff_hours"] or float("inf"))

        results.sort(key=sort_key)
        return results

    async def match_sources_to_events(
        self,
        spatial_threshold_km: float = 500.0,
        temporal_window_hours: float = 168.0,
        source_limit: int = 50,
        article_limit_per_source: int = 100,
    ) -> list[dict]:
        """Match news sources to events via their articles."""
        sources = (
            await self.session.execute(
                select(NewsSource).where(NewsSource.is_active.is_(True))
                .limit(source_limit)
            )
        ).scalars().all()

        if not sources:
            return []

        results = []
        for source in sources:
            articles = (
                await self.session.execute(
                    select(NewsArticle).where(
                        NewsArticle.source_id == source.id,
                        NewsArticle.published_at.is_not(None),
                    )
                    .order_by(NewsArticle.published_at.desc())
                    .limit(article_limit_per_source)
                )
            ).scalars().all()

            if not articles:
                continue

            # Use the same matching logic
            article_ids = [a.id for a in articles]
            article_coords = await self._load_article_coords(article_ids)

            # Get all events
            events = (
                await self.session.execute(
                    select(Event).where(Event.is_confirmed.is_not(False))
                )
            ).scalars().all()
            event_ids = [e.id for e in events]
            event_coords = await self._load_event_coords(event_ids)

            for article in articles:
                a_coords = article_coords.get(article.id, (None, None))
                a_pub = article.published_at

                for event in events:
                    e_coords = event_coords.get(event.id, (None, None))
                    e_start = event.start_at

                    conf = compute_match_confidence(
                        article_lat=a_coords[0], article_lon=a_coords[1],
                        event_lat=e_coords[0], event_lon=e_coords[1],
                        article_published=a_pub, event_start=e_start,
                        max_km=spatial_threshold_km,
                        window_hours=temporal_window_hours,
                    )

                    if conf["overall"] in ("INSUFFICIENT", "REJECTED"):
                        continue

                    results.append({
                        "source_id": source.id,
                        "source_name": source.name,
                        "news_article_id": article.id,
                        "news_article_title": article.title[:80] if article.title else "",
                        "event_id": event.id,
                        "event_title": event.title[:80] if event.title else "",
                        "confidence": conf,
                        "match_reason": match_reason(conf["spatial"], conf["temporal"]),
                    })

        def sort_key(r):
            rank = {"VERY_HIGH": 4, "HIGH": 3, "MEDIUM": 2, "LOW": 1, "INSUFFICIENT": 0, "REJECTED": -1}
            return (-rank.get(r["confidence"]["overall"], 0), r["confidence"]["time_diff_hours"] or float("inf"))

        results.sort(key=sort_key)
        return results


async def get_correlation_service(session: AsyncSession) -> EventCorrelationService:
    """FastAPI dependency."""
    return EventCorrelationService(session)