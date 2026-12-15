"""Multilingual (Arabic/English) entity extraction.

Two honest passes, both traceable:
1. DB gazetteer lexicon — COUNTRY/CITY names from the seeded countries /
   locations tables matched against the text. Always available, no AI.
   Provenance model = "db-lexicon-v1".
2. AI NER — provider JSON extraction (only when a provider is configured).
   Provenance model = the provider's model name.

Original spellings are preserved in `value`/`mention_text`; matching uses a
search-normalized form (diacritics/tatweel removed, alef/ya/ta-marbuta
unified) so Arabic spelling variants dedupe without altering source text.
"""

import re
import unicodedata
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.providers import AIProvider, ProviderNotConfiguredError
from app.core.logging import get_logger
from app.db.models import Country, Entity, Location, NewsArticle, NewsEntity, SocialEntity, SocialPost

logger = get_logger(__name__)

ENTITY_TYPES = {
    "PERSON", "ORGANIZATION", "COUNTRY", "CITY", "LOCATION", "GOVERNMENT",
    "MILITARY_ORGANIZATION", "POLITICAL_PARTY", "COMPANY", "MEDIA_ORGANIZATION",
    "EVENT", "OTHER",
}

LEXICON_MODEL = "db-lexicon-v1"

_ARABIC_NORMALIZE = str.maketrans({
    "إ": "ا", "أ": "ا", "آ": "ا", "ٱ": "ا",
    "ة": "ه", "ى": "ي", "ؤ": "و", "ئ": "ي",
})
_DIACRITICS = re.compile(r"[\u064b-\u0652\u0670\u0640]")


def normalize_entity_name(name: str) -> str:
    """Search-normalized form for matching/dedup only (originals preserved)."""
    text = unicodedata.normalize("NFC", name or "")
    text = _DIACRITICS.sub("", text)
    text = text.translate(_ARABIC_NORMALIZE)
    text = text.lower()
    text = re.sub(r"[^\w\s-]", " ", text, flags=re.UNICODE)
    return re.sub(r"\s+", " ", text).strip()


def _now() -> datetime:
    return datetime.now(timezone.utc)


# ---------------- lexicon (deterministic, DB-backed) ----------------

def lexicon_mentions(text: str, countries: list[Country], locations: list[Location]) -> list[dict]:
    """Find gazetteer country/city names occurring in `text`."""
    mentions: dict[tuple[str, str], dict] = {}
    lowered = text.lower()
    for country in countries:
        for name in (country.name_ar, country.name_en):
            if not name or len(name.strip()) < 3:
                continue
            key_name = name.strip()
            if key_name.isascii():
                found = re.search(rf"(?<![\w]){re.escape(key_name)}(?![\w])", text, flags=re.IGNORECASE)
            else:
                found = key_name in text
            if found:
                norm = normalize_entity_name(key_name)
                mentions[("COUNTRY", norm)] = {
                    "type": "COUNTRY", "name": key_name, "normalized": norm,
                    "confidence": 0.9, "country_id": country.id, "model": LEXICON_MODEL,
                }
                break
    for loc in locations:
        name = (loc.city or loc.place_name or "").strip()
        if len(name) < 3 or name in lowered:
            if name and len(name) >= 3 and (name in text or name.lower() in lowered):
                norm = normalize_entity_name(name)
                mentions.setdefault(("CITY", norm), {
                    "type": "CITY", "name": name, "normalized": norm,
                    "confidence": 0.85, "country_id": loc.country_id, "model": LEXICON_MODEL,
                })
    return list(mentions.values())


# ---------------- AI NER ----------------

EXTRACTION_SYSTEM = (
    "You are a multilingual named-entity recognizer for Arabic and English news. "
    "Extract entities explicitly mentioned in the text. Never invent entities. "
    "Return ONLY a JSON object: {\"entities\": [{\"name\": \"...\", \"type\": \"...\", "
    "\"confidence\": 0.0-1.0}]}. Allowed types: " + ", ".join(sorted(ENTITY_TYPES)) + ". "
    "Preserve the exact spelling from the text in \"name\"."
)


async def ai_mentions(provider: AIProvider, text: str) -> list[dict]:
    data = await provider.chat_json(EXTRACTION_SYSTEM, text[:8000])
    raw_items = data.get("entities") if isinstance(data, dict) else None
    if not isinstance(raw_items, list):
        return []
    mentions: dict[tuple[str, str], dict] = {}
    for item in raw_items:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "").strip()[:255]
        etype = str(item.get("type") or "OTHER").strip().upper()
        if not name or etype not in ENTITY_TYPES:
            continue
        try:
            confidence = float(item.get("confidence", 0.6))
        except (TypeError, ValueError):
            confidence = 0.6
        confidence = max(0.0, min(1.0, confidence))
        norm = normalize_entity_name(name)
        if not norm:
            continue
        key = (etype, norm)
        if key not in mentions or confidence > mentions[key]["confidence"]:
            mentions[key] = {
                "type": etype, "name": name, "normalized": norm,
                "confidence": confidence, "country_id": None, "model": provider.model,
            }
    return list(mentions.values())


def merge_mentions(*groups: list[dict]) -> list[dict]:
    merged: dict[tuple[str, str], dict] = {}
    for group in groups:
        for m in group:
            key = (m["type"], m["normalized"])
            if key not in merged or m["confidence"] > merged[key]["confidence"]:
                merged[key] = m
            # keep country link if any pass found it
            if merged[key].get("country_id") is None and m.get("country_id") is not None:
                merged[key]["country_id"] = m["country_id"]
    return list(merged.values())


# ---------------- persistence ----------------

async def _get_or_create_entity(session: AsyncSession, mention: dict, language: Optional[str]) -> Entity:
    stmt = select(Entity).where(
        Entity.entity_type == mention["type"],
        Entity.normalized_value == mention["normalized"],
        Entity.language == language,
    )
    entity = (await session.execute(stmt)).scalar_one_or_none()
    if entity is None:
        entity = Entity(
            entity_type=mention["type"], value=mention["name"],
            normalized_value=mention["normalized"], language=language, aliases=[],
            entity_metadata={"country_id": mention.get("country_id")} if mention.get("country_id") else {},
        )
        session.add(entity)
        await session.flush()
    else:
        aliases = list(entity.aliases or [])
        if mention["name"] != entity.value and mention["name"] not in aliases:
            aliases.append(mention["name"])
            entity.aliases = aliases
        meta = dict(entity.entity_metadata or {})
        if mention.get("country_id") and not meta.get("country_id"):
            meta["country_id"] = mention["country_id"]
            entity.entity_metadata = meta
    return entity


async def _link_article_entity(session, article_id, entity, mention, language) -> bool:
    existing = (await session.execute(select(NewsEntity).where(
        NewsEntity.news_article_id == article_id, NewsEntity.entity_id == entity.id))).scalar_one_or_none()
    if existing:
        if mention["confidence"] > (existing.confidence or 0):
            existing.confidence = mention["confidence"]
            existing.mention_text = mention["name"]
            existing.model = mention["model"]
            existing.extracted_at = _now()
        return False
    session.add(NewsEntity(
        news_article_id=article_id, entity_id=entity.id,
        relevance_score=mention["confidence"], confidence=mention["confidence"],
        mention_text=mention["name"], language=language, model=mention["model"],
        extracted_at=_now(),
    ))
    return True


async def _link_social_entity(session, post_id, entity, mention, language) -> bool:
    existing = (await session.execute(select(SocialEntity).where(
        SocialEntity.social_post_id == post_id, SocialEntity.entity_id == entity.id))).scalar_one_or_none()
    if existing:
        if mention["confidence"] > (existing.confidence or 0):
            existing.confidence = mention["confidence"]
            existing.mention_text = mention["name"]
            existing.model = mention["model"]
            existing.extracted_at = _now()
        return False
    session.add(SocialEntity(
        social_post_id=post_id, entity_id=entity.id,
        relevance_score=mention["confidence"], confidence=mention["confidence"],
        mention_text=mention["name"], language=language, model=mention["model"],
        extracted_at=_now(),
    ))
    return True


async def _gazetteer(session: AsyncSession):
    countries = (await session.execute(select(Country))).scalars().all()
    locations = (await session.execute(select(Location).limit(500))).scalars().all()
    return countries, locations


async def extract_article_entities(session: AsyncSession, article: NewsArticle,
                                   provider: Optional[AIProvider] = None) -> dict:
    text = "\n".join(filter(None, [article.title, article.summary, article.content]))
    countries, locations = await _gazetteer(session)
    lexicon = lexicon_mentions(text, countries, locations)
    ai_status, ai = "not_configured", []
    if provider is not None:
        ai = await ai_mentions(provider, text)
        ai_status = "ok"
    mentions = merge_mentions(lexicon, ai)
    created_links = 0
    for mention in mentions:
        entity = await _get_or_create_entity(session, mention, article.language)
        if await _link_article_entity(session, article.id, entity, mention, article.language):
            created_links += 1
    await session.flush()
    return {
        "article_id": article.id, "mentions": len(mentions), "links_created": created_links,
        "lexicon_mentions": len(lexicon), "ai_mentions": len(ai), "ai_status": ai_status,
        "provider": provider.name if provider else None,
        "model": provider.model if provider else LEXICON_MODEL,
    }


async def extract_social_entities(session: AsyncSession, post: SocialPost,
                                  provider: Optional[AIProvider] = None) -> dict:
    text = post.post_text or ""
    countries, locations = await _gazetteer(session)
    lexicon = lexicon_mentions(text, countries, locations)
    ai_status, ai = "not_configured", []
    if provider is not None:
        ai = await ai_mentions(provider, text)
        ai_status = "ok"
    mentions = merge_mentions(lexicon, ai)
    created_links = 0
    for mention in mentions:
        entity = await _get_or_create_entity(session, mention, post.language)
        if await _link_social_entity(session, post.id, entity, mention, post.language):
            created_links += 1
    await session.flush()
    return {
        "social_post_id": post.id, "mentions": len(mentions), "links_created": created_links,
        "lexicon_mentions": len(lexicon), "ai_mentions": len(ai), "ai_status": ai_status,
        "provider": provider.name if provider else None,
        "model": provider.model if provider else LEXICON_MODEL,
    }
