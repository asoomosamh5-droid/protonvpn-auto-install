"""Event detection & clustering (Part 4/5).

Deterministic scoring over real signals only:
  score = 0.45*entity_jaccard + 0.35*title/summary_token_jaccard
        + 0.10*country_match + 0.10*time_proximity(±72h window)

Assignment requires score >= 0.55 AND (entity overlap > 0 OR token
jaccard >= 0.25) — sharing only a country/person mention can never merge
two unrelated reports. Every association stores confidence + a human-
readable reason (evidence trail) and supports manual review/correction
(review_status: auto|confirmed|rejected).

Event start_at = earliest source publication time (never invented);
latitude/longitude stay NULL unless a linked Location row provides them.
"""

import re
from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.extraction import normalize_entity_name
from app.ai.providers import AIProvider
from app.core.logging import get_logger
from app.db.models import (Event, EventSocialSource, EventSource, Location,
                           NewsArticle, NewsEntity, SocialEntity, SocialPost)

logger = get_logger(__name__)

ASSIGN_THRESHOLD = 0.55
TOKEN_THRESHOLD = 0.25
WINDOW = timedelta(hours=72)

_STOPWORDS = {
    "the", "a", "an", "of", "to", "in", "on", "for", "and", "or", "is", "are",
    "with", "after", "over", "amid", "says", "said",
    "في", "من", "إلى", "على", "أن", "إن", "ما", "لا", "هو", "هي", "كان", "مع",
    "بعد", "عند", "لدى", "بين", "هذا", "هذه", "ذلك", "التي", "الذي",
}


def tokenize(text: Optional[str]) -> set[str]:
    if not text:
        return set()
    norm = normalize_entity_name(text)
    return {t for t in re.split(r"\s+", norm) if len(t) >= 3 and t not in _STOPWORDS}


def jaccard(a: set, b: set) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def _score(entity_j: float, token_j: float, country_match: bool, time_score: float):
    return round(0.45 * entity_j + 0.35 * token_j + 0.10 * (1.0 if country_match else 0.0) + 0.10 * time_score, 4)


async def _article_entity_ids(session: AsyncSession, article_id: int) -> set[int]:
    rows = (await session.execute(select(NewsEntity.entity_id).where(
        NewsEntity.news_article_id == article_id))).scalars().all()
    return set(rows)


async def _social_entity_ids(session: AsyncSession, post_id: int) -> set[int]:
    rows = (await session.execute(select(SocialEntity.entity_id).where(
        SocialEntity.social_post_id == post_id))).scalars().all()
    return set(rows)


async def _event_profile(session: AsyncSession, event: Event):
    """Aggregate signals from an event's currently linked articles/posts."""
    article_ids = (await session.execute(select(EventSource.news_article_id).where(
        EventSource.event_id == event.id,
        EventSource.review_status != "rejected"))).scalars().all()
    post_ids = (await session.execute(select(EventSocialSource.social_post_id).where(
        EventSocialSource.event_id == event.id,
        EventSocialSource.review_status != "rejected"))).scalars().all()
    entity_ids: set[int] = set()
    tokens: set[str] = set()
    countries: set[int] = set()
    if event.country_id:
        countries.add(event.country_id)
    if article_ids:
        arts = (await session.execute(select(NewsArticle).where(
            NewsArticle.id.in_(article_ids)))).scalars().all()
        for a in arts:
            tokens |= tokenize(a.title) | tokenize(a.summary)
            if a.country_id:
                countries.add(a.country_id)
            entity_ids |= await _article_entity_ids(session, a.id)
    if post_ids:
        posts = (await session.execute(select(SocialPost).where(
            SocialPost.id.in_(post_ids)))).scalars().all()
        for p in posts:
            tokens |= tokenize(p.post_text)
            entity_ids |= await _social_entity_ids(session, p.id)
    return {"article_ids": article_ids, "post_ids": post_ids,
            "entity_ids": entity_ids, "tokens": tokens, "countries": countries}


async def _candidate_events(session: AsyncSession, when: datetime) -> list[Event]:
    stmt = select(Event).where(
        Event.start_at >= when - WINDOW - timedelta(days=7),
        Event.start_at <= when + timedelta(days=1),
    ).order_by(Event.start_at.desc()).limit(50)
    return (await session.execute(stmt)).scalars().all()


def _time_score(published: datetime, event: Event) -> float:
    ref_end = event.end_at or event.start_at
    if event.start_at <= published <= ref_end:
        return 1.0
    diff = min(abs((published - event.start_at).total_seconds()),
               abs((published - ref_end).total_seconds()))
    return max(0.0, 1.0 - (diff / WINDOW.total_seconds()))


async def _create_event(session: AsyncSession, *, title: str, description: Optional[str],
                        country_id, location_id, category_id, published_at: datetime,
                        confidence: float) -> Event:
    event = Event(
        title=title[:500], description=description, country_id=country_id,
        location_id=location_id, category_id=category_id,
        start_at=published_at, end_at=published_at,
        is_confirmed=False, confidence_score=confidence,
        verification_status="unverified", event_status="detected",
    )
    session.add(event)
    await session.flush()
    return event


async def cluster_article(session: AsyncSession, article: NewsArticle) -> dict:
    """Assign an article to the best matching event or create a new detected
    event. Idempotent: an already-linked article returns its current event."""
    existing = (await session.execute(select(EventSource).where(
        EventSource.news_article_id == article.id,
        EventSource.review_status != "rejected"))).scalars().first()
    if existing:
        return {"action": "already_assigned", "event_id": existing.event_id,
                "score": existing.confidence, "reason": existing.reason}

    # Part 22 §5: undated articles cluster by ingestion time internally
    # (never written back as published_at).
    article_ts = (article.published_at or article.first_seen_at
                  or article.fetched_at or article.created_at)
    my_entities = await _article_entity_ids(session, article.id)
    my_tokens = tokenize(article.title) | tokenize(article.summary)
    best = None
    for event in await _candidate_events(session, article_ts):
        profile = await _event_profile(session, event)
        if article.id in profile["article_ids"]:
            continue
        entity_j = jaccard(my_entities, profile["entity_ids"])
        token_j = jaccard(my_tokens, profile["tokens"])
        country_match = bool(article.country_id and article.country_id in profile["countries"])
        t_score = _time_score(article_ts, event)
        score = _score(entity_j, token_j, country_match, t_score)
        eligible = score >= ASSIGN_THRESHOLD and (entity_j > 0 or token_j >= TOKEN_THRESHOLD)
        if eligible and (best is None or score > best[0]):
            reason = (f"entity_overlap={entity_j:.2f} token_overlap={token_j:.2f} "
                      f"country_match={country_match} time_score={t_score:.2f} score={score:.2f}")
            best = (score, event, reason)

    if best:
        score, event, reason = best
        session.add(EventSource(event_id=event.id, news_article_id=article.id,
                                relation="related", confidence=score, reason=reason,
                                review_status="auto"))
        if article_ts < event.start_at:
            event.start_at = article_ts
        if event.end_at is None or article_ts > event.end_at:
            event.end_at = article_ts
        n = len((await session.execute(select(EventSource.id).where(
            EventSource.event_id == event.id))).scalars().all())
        if n > 1:
            event.confidence_score = round(((event.confidence_score or 0) * (n - 1) + score) / n, 4)
        await session.flush()
        return {"action": "assigned", "event_id": event.id, "score": score, "reason": reason}

    event = await _create_event(
        session, title=article.title, description=(article.summary or "")[:1000] or None,
        country_id=article.country_id, location_id=article.location_id,
        category_id=article.category_id, published_at=article_ts, confidence=0.4,
    )
    session.add(EventSource(event_id=event.id, news_article_id=article.id, relation="primary",
                            confidence=0.4,
                            reason="new event created: no existing event met the clustering threshold",
                            review_status="auto"))
    await session.flush()
    return {"action": "created", "event_id": event.id, "score": 0.4,
            "reason": "no candidate event reached the assignment threshold"}


async def cluster_social_post(session: AsyncSession, post: SocialPost) -> dict:
    existing = (await session.execute(select(EventSocialSource).where(
        EventSocialSource.social_post_id == post.id,
        EventSocialSource.review_status != "rejected"))).scalars().first()
    if existing:
        return {"action": "already_assigned", "event_id": existing.event_id,
                "score": existing.confidence, "reason": existing.reason}

    my_entities = await _social_entity_ids(session, post.id)
    my_tokens = tokenize(post.post_text)
    best = None
    for event in await _candidate_events(session, post.published_at):
        profile = await _event_profile(session, event)
        entity_j = jaccard(my_entities, profile["entity_ids"])
        token_j = jaccard(my_tokens, profile["tokens"])
        country_match = bool(post.country_id and post.country_id in profile["countries"])
        t_score = _time_score(post.published_at, event)
        score = _score(entity_j, token_j, country_match, t_score)
        eligible = score >= ASSIGN_THRESHOLD and (entity_j > 0 or token_j >= TOKEN_THRESHOLD)
        if eligible and (best is None or score > best[0]):
            reason = (f"entity_overlap={entity_j:.2f} token_overlap={token_j:.2f} "
                      f"country_match={country_match} time_score={t_score:.2f} score={score:.2f}")
            best = (score, event, reason)

    if best:
        score, event, reason = best
        session.add(EventSocialSource(event_id=event.id, social_post_id=post.id,
                                      relation="related", confidence=score, reason=reason,
                                      review_status="auto"))
        if post.published_at < event.start_at:
            event.start_at = post.published_at
        if event.end_at is None or post.published_at > event.end_at:
            event.end_at = post.published_at
        await session.flush()
        return {"action": "assigned", "event_id": event.id, "score": score, "reason": reason}

    title = (post.post_text or f"{post.platform} post by {post.account_name}")[:200]
    event = await _create_event(
        session, title=title, description=None, country_id=post.country_id,
        location_id=None, category_id=None, published_at=post.published_at, confidence=0.35,
    )
    session.add(EventSocialSource(event_id=event.id, social_post_id=post.id, relation="primary",
                                  confidence=0.35,
                                  reason="new event created from social post: no candidate met threshold",
                                  review_status="auto"))
    await session.flush()
    return {"action": "created", "event_id": event.id, "score": 0.35,
            "reason": "no candidate event reached the assignment threshold"}


async def maybe_ai_event_summary(session: AsyncSession, event: Event,
                                 provider: Optional[AIProvider]) -> bool:
    """Optional AI summary for an event, strictly from its linked sources."""
    if provider is None:
        return False
    profile = await _event_profile(session, event)
    sources_text = []
    if profile["article_ids"]:
        arts = (await session.execute(select(NewsArticle).where(
            NewsArticle.id.in_(profile["article_ids"][:10])))).scalars().all()
        for a in arts:
            sources_text.append(f"- [{a.published_at.date()}] {a.title}: {(a.summary or '')[:400]}")
    if not sources_text:
        return False
    system = (
        "Write a short neutral summary of the following reports about one news event. "
        "Use ONLY facts in the reports; do not add details not present. "
        "Return ONLY a JSON object {\"summary\": \"...\"}."
    )
    data = await provider.chat_json(system, "\n".join(sources_text))
    summary = str(data.get("summary") or "").strip()
    if not summary:
        return False
    event.ai_summary = summary[:4000]
    event.ai_model = provider.model
    event.summary_generated_at = datetime.now(timezone.utc)
    await session.flush()
    return True
