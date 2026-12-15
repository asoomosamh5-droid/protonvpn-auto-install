"""Conservative entity resolution and intelligence profiles.

Rules (deliberately cautious):
- COUNTRY entities are linked to the seeded Country rows by normalized
  Arabic/English names; the other-language name becomes an alias.
- Exact normalized match across languages (same type + normalized value)
  marks a canonical entity via metadata.canonical_entity_id. Rows are NOT
  deleted or merged automatically.
- Fuzzy candidates (very similar spellings) are recorded as AMBIGUOUS
  resolution candidates for human review — never auto-merged, because two
  different people/organizations can have similar names.
- Manual merge (authenticated API) repoints links and removes the alias row.

Profiles are computed from real associations only: no invented biographies,
no inferred personal/sensitive attributes.
"""

import difflib
from typing import Optional

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.extraction import normalize_entity_name
from app.core.logging import get_logger
from app.db.models import Country, Entity, Event, EventSource, NewsArticle, NewsEntity, SocialEntity

logger = get_logger(__name__)

FUZZY_THRESHOLD = 0.92


async def resolve_country_entity(session: AsyncSession, entity: Entity) -> bool:
    """Link a COUNTRY entity to a seeded country; add cross-language alias."""
    if entity.entity_type != "COUNTRY":
        return False
    countries = (await session.execute(select(Country))).scalars().all()
    for country in countries:
        names = [n for n in (country.name_ar, country.name_en) if n]
        if any(normalize_entity_name(n) == entity.normalized_value for n in names):
            meta = dict(entity.entity_metadata or {})
            meta["country_id"] = country.id
            entity.entity_metadata = meta
            aliases = list(entity.aliases or [])
            for n in names:
                if n != entity.value and n not in aliases:
                    aliases.append(n)
            entity.aliases = aliases
            return True
    return False


async def resolve_entity(session: AsyncSession, entity: Entity) -> dict:
    """Run deterministic resolution for one entity. Returns a summary."""
    summary = {"entity_id": entity.id, "country_linked": False,
               "canonical_entity_id": None, "ambiguous_candidates": []}
    if entity.entity_type == "COUNTRY":
        summary["country_linked"] = await resolve_country_entity(session, entity)

    # Exact normalized match across languages -> canonical (lowest id wins).
    same_norm = (await session.execute(select(Entity).where(
        Entity.entity_type == entity.entity_type,
        Entity.normalized_value == entity.normalized_value,
    ).order_by(Entity.id))).scalars().all()
    if len(same_norm) > 1:
        canonical = same_norm[0]
        summary["canonical_entity_id"] = canonical.id
        if entity.id != canonical.id:
            meta = dict(entity.entity_metadata or {})
            meta["canonical_entity_id"] = canonical.id
            meta["resolution"] = "exact-normalized"
            entity.entity_metadata = meta

    # Fuzzy candidates: recorded, never auto-merged.
    others = (await session.execute(select(Entity).where(
        Entity.entity_type == entity.entity_type, Entity.id != entity.id,
        Entity.normalized_value != entity.normalized_value,
    ))).scalars().all()
    candidates = []
    for other in others:
        ratio = difflib.SequenceMatcher(None, entity.normalized_value, other.normalized_value).ratio()
        containment = (entity.normalized_value in other.normalized_value
                       or other.normalized_value in entity.normalized_value)
        if ratio >= FUZZY_THRESHOLD or (containment and min(len(entity.normalized_value),
                                                            len(other.normalized_value)) >= 6):
            candidates.append({"entity_id": other.id, "value": other.value,
                               "ratio": round(ratio, 3), "status": "AMBIGUOUS"})
    candidates.sort(key=lambda c: -c["ratio"])
    candidates = candidates[:5]
    if candidates:
        meta = dict(entity.entity_metadata or {})
        meta["resolution_candidates"] = candidates
        entity.entity_metadata = meta
        summary["ambiguous_candidates"] = candidates
    await session.flush()
    return summary


async def resolve_all_entities(session: AsyncSession, limit: int = 500) -> dict:
    entities = (await session.execute(select(Entity).order_by(Entity.id).limit(limit))).scalars().all()
    linked = canonical = ambiguous = 0
    for entity in entities:
        summary = await resolve_entity(session, entity)
        linked += 1 if summary["country_linked"] else 0
        canonical += 1 if summary["canonical_entity_id"] else 0
        ambiguous += 1 if summary["ambiguous_candidates"] else 0
    return {"entities_processed": len(entities), "country_linked": linked,
            "exact_canonical_matches": canonical, "ambiguous_entities": ambiguous}


async def merge_entities(session: AsyncSession, from_id: int, into_id: int) -> dict:
    """Manual, human-approved merge: repoint links to `into_id`, merge aliases,
    delete the alias row. Same entity type required."""
    source = (await session.execute(select(Entity).where(Entity.id == from_id))).scalar_one_or_none()
    target = (await session.execute(select(Entity).where(Entity.id == into_id))).scalar_one_or_none()
    if not source or not target:
        raise LookupError("entity not found")
    if source.entity_type != target.entity_type:
        raise ValueError("cannot merge entities of different types")

    moved_articles = dropped_articles = 0
    links = (await session.execute(select(NewsEntity).where(
        NewsEntity.entity_id == from_id))).scalars().all()
    for link in links:
        dupe = (await session.execute(select(NewsEntity).where(
            NewsEntity.news_article_id == link.news_article_id,
            NewsEntity.entity_id == into_id))).scalar_one_or_none()
        if dupe:
            await session.delete(link)
            dropped_articles += 1
        else:
            link.entity_id = into_id
            moved_articles += 1

    moved_posts = dropped_posts = 0
    slinks = (await session.execute(select(SocialEntity).where(
        SocialEntity.entity_id == from_id))).scalars().all()
    for link in slinks:
        dupe = (await session.execute(select(SocialEntity).where(
            SocialEntity.social_post_id == link.social_post_id,
            SocialEntity.entity_id == into_id))).scalars().all()
        if dupe:
            await session.delete(link)
            dropped_posts += 1
        else:
            link.entity_id = into_id
            moved_posts += 1

    aliases = list(target.aliases or [])
    for alias in [source.value] + list(source.aliases or []):
        if alias != target.value and alias not in aliases:
            aliases.append(alias)
    target.aliases = aliases
    meta = dict(target.entity_metadata or {})
    src_meta = source.entity_metadata or {}
    if src_meta.get("country_id") and not meta.get("country_id"):
        meta["country_id"] = src_meta["country_id"]
    target.entity_metadata = meta
    await session.delete(source)
    await session.flush()
    return {"merged_entity_id": from_id, "into_entity_id": into_id,
            "articles_moved": moved_articles, "articles_deduped": dropped_articles,
            "posts_moved": moved_posts, "posts_deduped": dropped_posts}


async def entity_profile(session: AsyncSession, entity: Entity) -> dict:
    """Profile from real associations (canonical group included, read-only)."""
    canonical_id = (entity.entity_metadata or {}).get("canonical_entity_id") or entity.id
    group_ids = [canonical_id]
    rows = (await session.execute(select(Entity).where(
        Entity.entity_type == entity.entity_type,
        Entity.normalized_value == entity.normalized_value))).scalars().all()
    group_ids = sorted({r.id for r in rows} | {canonical_id})

    article_links = (await session.execute(select(NewsEntity).where(
        NewsEntity.entity_id.in_(group_ids)))).scalars().all()
    post_links = (await session.execute(select(SocialEntity).where(
        SocialEntity.entity_id.in_(group_ids)))).scalars().all()

    article_ids = [l.news_article_id for l in article_links]
    articles = []
    countries_seen: dict[int, dict] = {}
    first_seen = last_seen = None
    if article_ids:
        arts = (await session.execute(select(NewsArticle).where(
            NewsArticle.id.in_(article_ids)).order_by(NewsArticle.published_at))).scalars().all()
        for a in arts:
            articles.append({"id": a.id, "title": a.title, "url": a.url,
                             "published_at": a.published_at, "language": a.language})
            first_seen = first_seen or a.published_at
            last_seen = a.published_at
            if a.country_id:
                countries_seen[a.country_id] = {"country_id": a.country_id}
    if countries_seen:
        cs = (await session.execute(select(Country).where(
            Country.id.in_(countries_seen)))).scalars().all()
        for c in cs:
            countries_seen[c.id] = {"country_id": c.id, "code": c.code,
                                    "name_en": c.name_en, "name_ar": c.name_ar}

    events = []
    if article_ids:
        ev_rows = (await session.execute(
            select(Event.id, Event.title, Event.event_status)
            .join(EventSource, EventSource.event_id == Event.id)
            .where(EventSource.news_article_id.in_(article_ids))
            .distinct())).all()
        events = [{"id": eid, "title": title, "status": status} for eid, title, status in ev_rows]

    aliases = set(entity.aliases or [])
    for r in rows:
        aliases.add(r.value)
        aliases.update(r.aliases or [])
    aliases.discard(entity.value)

    return {
        "id": entity.id,
        "canonical_entity_id": canonical_id,
        "group_entity_ids": group_ids,
        "type": entity.entity_type,
        "canonical_name": entity.value,
        "normalized_value": entity.normalized_value,
        "language": entity.language,
        "aliases": sorted(aliases),
        "metadata": entity.entity_metadata or {},
        "associated_countries": list(countries_seen.values()),
        "first_seen_at": first_seen,
        "last_seen_at": last_seen,
        "article_count": len({l.news_article_id for l in article_links}),
        "social_post_count": len({l.social_post_id for l in post_links}),
        "related_events": events,
        "recent_articles": articles[-10:][::-1],
        "source_article_ids": sorted({l.news_article_id for l in article_links})[:50],
    }
