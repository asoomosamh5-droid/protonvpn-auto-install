"""Alert processing engine (Phase 6, Part 5).

Incremental evaluation integrated into the scheduler loop:
- Only records published/created after each rule's watermark
  (`last_evaluated_at`, falling back to a bounded lookback window) are
  evaluated — historical records are not re-scanned every cycle.
- A match creates exactly one AlertMatch (unique constraint on
  rule+record) and at most one Notification, honoring the user's
  in-app preference (default enabled when no preference row exists).
- Notifications are delivered over WebSocket to that user only.
- Email/browser channels are recorded in the match payload but never
  claimed as delivered (no email provider is configured).

Pure matching logic (`match_*`) is synchronous and unit-testable.
"""

from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy import exists, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.logging import get_logger
from app.core.ws import news_hub
from app.db.models import (AlertMatch, AlertRule, Entity, Event, NewsArticle,
                           NewsEntity, Notification, NotificationPreference,
                           SocialPost)

logger = get_logger(__name__)

DEFAULT_LOOKBACK_HOURS = 72
MAX_CANDIDATES_PER_RULE = 200


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _text_of(*parts) -> str:
    return " ".join(p for p in parts if p).lower()


def _effective_threat(article: NewsArticle) -> tuple[Optional[int], Optional[str]]:
    if getattr(article, "manual_threat_score", None) is not None:
        return article.manual_threat_score, article.manual_threat_level
    return getattr(article, "threat_score", None), getattr(article, "threat_level", None)


def _special_channel_tokens(rule: AlertRule) -> set:
    return {str(c) for c in (rule.channels or [])}


def match_article(rule: AlertRule, article: NewsArticle,
                  entity_names: list[str], country_name: Optional[str],
                  city_name: Optional[str]) -> list[str]:
    reasons: list[str] = []
    text = _text_of(article.title, article.summary, article.content)
    # Stage F deterministic triggers encoded as channel tokens (no schema change):
    # "threat_escalation" -> effective level HIGH/CRITICAL; "threat:CRITICAL" -> exact.
    tokens = _special_channel_tokens(rule)
    _, eff_level = _effective_threat(article)
    if eff_level:
        lvl = str(eff_level).upper()
        if "threat_escalation" in tokens and lvl in ("HIGH", "CRITICAL"):
            reasons.append(f"threat_level:{lvl}")
        if f"threat:{lvl}" in tokens:
            reasons.append(f"threat_level:{lvl}")
    text = _text_of(article.title, article.summary, article.content)
    for kw in (rule.keywords or []):
        if kw and kw.lower() in text:
            reasons.append(f"keyword:{kw}")
    if rule.breaking_only and article.is_breaking:
        reasons.append("breaking_news")
    if rule.country_ids and article.country_id in rule.country_ids:
        reasons.append(f"country:{country_name or article.country_id}")
    if rule.cities and city_name and city_name in rule.cities:
        reasons.append(f"city:{city_name}")
    if rule.category_ids and article.category_id in rule.category_ids:
        reasons.append(f"category:{article.category_id}")
    if rule.source_ids and article.source_id in rule.source_ids:
        reasons.append(f"source:{article.source_id}")
    lowered_entities = {e.lower() for e in entity_names}
    for name in (rule.entity_names or []):
        if name.lower() in lowered_entities:
            reasons.append(f"entity:{name}")
    return reasons


def match_social_post(rule: AlertRule, post: SocialPost,
                      entity_names: list[str], country_name: Optional[str]) -> list[str]:
    reasons: list[str] = []
    text = _text_of(post.post_text, post.account_name)
    for kw in (rule.keywords or []):
        if kw and kw.lower() in text:
            reasons.append(f"keyword:{kw}")
    tags = {str(h).lstrip("#").lower() for h in (post.hashtags or [])}
    for tag in (rule.hashtags or []):
        if tag.lstrip("#").lower() in tags:
            reasons.append(f"hashtag:{tag}")
    if rule.platforms and post.platform in rule.platforms:
        reasons.append(f"platform:{post.platform}")
    if rule.country_ids and post.country_id in rule.country_ids:
        reasons.append(f"country:{country_name or post.country_id}")
    lowered_entities = {e.lower() for e in entity_names}
    for name in (rule.entity_names or []):
        if name.lower() in lowered_entities:
            reasons.append(f"entity:{name}")
    return reasons


def match_event(rule: AlertRule, event: Event, entity_names: list[str],
                country_name: Optional[str], city_name: Optional[str]) -> list[str]:
    reasons: list[str] = []
    text = _text_of(event.title, event.description, event.ai_summary)
    for kw in (rule.keywords or []):
        if kw and kw.lower() in text:
            reasons.append(f"keyword:{kw}")
    if rule.country_ids and event.country_id in rule.country_ids:
        reasons.append(f"country:{country_name or event.country_id}")
    if rule.cities and city_name and city_name in rule.cities:
        reasons.append(f"city:{city_name}")
    if rule.category_ids and event.category_id in rule.category_ids:
        reasons.append(f"category:{event.category_id}")
    if rule.event_statuses and event.event_status in rule.event_statuses:
        reasons.append(f"event_status:{event.event_status}")
    if rule.min_confidence is not None and (event.confidence_score or 0) >= rule.min_confidence:
        reasons.append(f"min_confidence:{rule.min_confidence}")
    lowered_entities = {e.lower() for e in entity_names}
    for name in (rule.entity_names or []):
        if name.lower() in lowered_entities:
            reasons.append(f"entity:{name}")
    return reasons


def _has_criteria(rule: AlertRule) -> bool:
    tokens = _special_channel_tokens(rule)
    special = any(t == "threat_escalation" or t.startswith("threat:") or t == "source_failure"
                  for t in tokens)
    return bool(special or rule.keywords or rule.hashtags or rule.country_ids or rule.cities
                or rule.category_ids or rule.entity_names or rule.source_ids
                or rule.platforms or rule.event_statuses
                or rule.min_confidence is not None or rule.breaking_only)


async def _user_in_app_enabled(session: AsyncSession, user_id: int) -> bool:
    pref = (await session.execute(select(NotificationPreference).where(
        NotificationPreference.user_id == user_id))).scalar_one_or_none()
    return True if pref is None else bool(pref.in_app_enabled)


async def _create_match(session: AsyncSession, rule: AlertRule, record_type: str,
                        record_id: int, reasons: list[str], title: str,
                        episode: int = 1) -> bool:
    """Create AlertMatch + Notification exactly once. Returns True if new."""
    notification = None
    if await _user_in_app_enabled(session, rule.owner_id):
        notification = Notification(
            user_id=rule.owner_id, type="alert",
            title=f"Alert: {rule.name}", message=title[:500],
            related_id=record_id, related_type=record_type,
            payload={"rule_id": rule.id, "match_reasons": reasons,
                     "channels": [c for c in (rule.channels or ["in_app"])
                                  if not (str(c) == "threat_escalation" or str(c).startswith("threat:")
                                          or str(c) == "source_failure")] or ["in_app"],
                     "email_status": "not_configured",
                     "browser_status": "client_permission_required"},
        )
        session.add(notification)
        await session.flush()
    match = AlertMatch(
        rule_id=rule.id, user_id=rule.owner_id, record_type=record_type,
        record_id=record_id, episode=episode, match_reason="; ".join(reasons),
        notification_id=notification.id if notification else None,
    )
    session.add(match)
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        return False
    await session.refresh(match)
    if notification:
        await news_hub.send_to_user(rule.owner_id, {
            "type": "notification_created",
            "notification": {"id": notification.id, "rule_id": rule.id,
                             "record_type": record_type, "record_id": record_id,
                             "match_reasons": reasons, "title": notification.title},
        })
    return True


async def evaluate_rule(session: AsyncSession, rule: AlertRule) -> dict:
    """Evaluate one rule against records newer than its watermark."""
    watermark = rule.last_evaluated_at or (_now() - timedelta(hours=DEFAULT_LOOKBACK_HOURS))
    stats = {"articles": 0, "social_posts": 0, "events": 0, "matches": 0}
    if not _has_criteria(rule):
        rule.last_evaluated_at = _now()
        await session.commit()
        return stats

    from app.db.models import Country, Location
    country_names = {}
    if rule.country_ids:
        rows = (await session.execute(select(Country).where(
            Country.id.in_(rule.country_ids)))).scalars().all()
        country_names = {c.id: (c.name_ar or c.name_en) for c in rows}
    # Watermark advancement guard: once a candidate query hits the LIMIT,
    # later records in the window were NOT evaluated. Advancing the
    # watermark to _now() (old behavior) permanently skipped them — on the
    # live DB (351 articles/72h > 200 cap) the newest articles never
    # matched any rule. When truncated, advance only to the newest
    # candidate actually processed; the next run continues from there.
    processed_max = None
    truncated = False

    def _note_processed(created_at) -> None:
        nonlocal processed_max, truncated
        if created_at is not None and (processed_max is None or created_at > processed_max):
            processed_max = created_at

    # --- articles ---
    already = exists().where(AlertMatch.rule_id == rule.id,
                             AlertMatch.record_type == "article",
                             AlertMatch.record_id == NewsArticle.id)
    stmt = (select(NewsArticle).where(NewsArticle.created_at >= watermark, ~already)
            .order_by(NewsArticle.created_at).limit(MAX_CANDIDATES_PER_RULE))
    articles = (await session.execute(stmt)).scalars().all()
    truncated = truncated or len(articles) >= MAX_CANDIDATES_PER_RULE
    for article in articles:
        stats["articles"] += 1
        _note_processed(article.created_at)
        entity_names = list((await session.execute(
            select(Entity.value).join(NewsEntity, NewsEntity.entity_id == Entity.id)
            .where(NewsEntity.news_article_id == article.id))).scalars().all())
        city_name = None
        if article.location_id:
            loc = await session.get(Location, article.location_id)
            city_name = loc.city if loc else None
        reasons = match_article(rule, article, entity_names,
                                country_names.get(article.country_id), city_name)
        if reasons:
            if await _create_match(session, rule, "article", article.id, reasons, article.title):
                stats["matches"] += 1

    # --- social posts ---
    already_s = exists().where(AlertMatch.rule_id == rule.id,
                               AlertMatch.record_type == "social_post",
                               AlertMatch.record_id == SocialPost.id)
    stmt = (select(SocialPost).where(SocialPost.created_at >= watermark, ~already_s)
            .order_by(SocialPost.created_at).limit(MAX_CANDIDATES_PER_RULE))
    posts = (await session.execute(stmt)).scalars().all()
    truncated = truncated or len(posts) >= MAX_CANDIDATES_PER_RULE
    for post in posts:
        stats["social_posts"] += 1
        _note_processed(post.created_at)
        reasons = match_social_post(rule, post, [], country_names.get(post.country_id))
        if reasons:
            title = (post.post_text or post.account_name or "social post")[:200]
            if await _create_match(session, rule, "social_post", post.id, reasons, title):
                stats["matches"] += 1

    # --- events ---
    already_e = exists().where(AlertMatch.rule_id == rule.id,
                               AlertMatch.record_type == "event",
                               AlertMatch.record_id == Event.id)
    stmt = (select(Event).where(Event.created_at >= watermark, ~already_e)
            .order_by(Event.created_at).limit(MAX_CANDIDATES_PER_RULE))
    events = (await session.execute(stmt)).scalars().all()
    truncated = truncated or len(events) >= MAX_CANDIDATES_PER_RULE
    for event in events:
        stats["events"] += 1
        _note_processed(event.created_at)
        city_name = None
        if event.location_id:
            loc = await session.get(Location, event.location_id)
            city_name = loc.city if loc else None
        reasons = match_event(rule, event, [], country_names.get(event.country_id), city_name)
        if reasons:
            if await _create_match(session, rule, "event", event.id, reasons, event.title):
                stats["matches"] += 1
                await news_hub.broadcast({
                    "type": "new_matching_alert", "record_type": "event",
                    "record_id": event.id, "rule_id": rule.id,
                })

    if truncated and processed_max is not None:
        # Guarantee forward progress even if every processed row shares the
        # watermark timestamp exactly.
        rule.last_evaluated_at = processed_max if processed_max > watermark else watermark + timedelta(microseconds=1)
    else:
        rule.last_evaluated_at = _now()
    await session.commit()
    return stats


SOURCE_FAILURE_THRESHOLD = 3


async def evaluate_source_failures(session: AsyncSession, rule: AlertRule) -> dict:
    """Notify once per failure episode per source. An episode ends when the
    source succeeds again (last_success_at after the latest match); a later
    run of >=threshold failures then creates a new episode match instead of
    being suppressed forever (Part 27 re-arm). History rows are kept."""
    from app.db.models import NewsSource

    stats = {"sources_checked": 0, "matches": 0}
    if "source_failure" not in _special_channel_tokens(rule):
        return stats
    stmt = (select(NewsSource).where(
        NewsSource.is_active.is_(True),
        NewsSource.consecutive_failures >= SOURCE_FAILURE_THRESHOLD,
    ).order_by(NewsSource.id).limit(MAX_CANDIDATES_PER_RULE))
    for source in (await session.execute(stmt)).scalars().all():
        existing = (await session.execute(select(AlertMatch).where(
            AlertMatch.rule_id == rule.id,
            AlertMatch.record_type == "source",
            AlertMatch.record_id == source.id,
        ))).scalars().all()
        episode = 1
        if existing:
            latest = max(m.created_at for m in existing)
            recovered = (source.last_success_at is not None
                         and source.last_success_at > latest)
            if not recovered:
                continue
            episode = max(getattr(m, "episode", 1) or 1 for m in existing) + 1
        stats["sources_checked"] += 1
        reasons = [f"source_failures:{source.consecutive_failures}",
                   f"episode:{episode}"]
        title = f"Source failing ({source.consecutive_failures}×): {source.name}"
        if source.last_error:
            title += f" — {source.last_error[:160]}"
        if await _create_match(session, rule, "source", source.id, reasons, title,
                               episode=episode):
            stats["matches"] += 1
    return stats


async def process_pending_alerts(limit_rules: int = 50) -> list[dict]:
    """Scheduler entry point: evaluate enabled rules (bounded)."""
    from app.core.database import AsyncSessionLocal
    results = []
    async with AsyncSessionLocal() as session:
        rules = (await session.execute(
            select(AlertRule).where(AlertRule.is_enabled.is_(True))
            .order_by(AlertRule.last_evaluated_at.asc().nullsfirst())
            .limit(limit_rules))).scalars().all()
        rule_ids = [r.id for r in rules]
    for rid in rule_ids:
        try:
            async with AsyncSessionLocal() as session:
                rule = await session.get(AlertRule, rid)
                if rule and rule.is_enabled:
                    stats = await evaluate_rule(session, rule)
                    if "source_failure" in _special_channel_tokens(rule):
                        sf = await evaluate_source_failures(session, rule)
                        stats["matches"] = stats.get("matches", 0) + sf["matches"]
                        stats["source_failures"] = sf["matches"]
                    if stats["matches"]:
                        logger.info("alert rule %s matched %s", rid, stats)
                    results.append({"rule_id": rid, **stats})
        except Exception as exc:  # one bad rule must not block others
            logger.warning("alert rule %s evaluation failed: %s", rid, exc)
    return results
