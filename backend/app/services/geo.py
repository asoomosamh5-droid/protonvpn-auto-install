"""Geographic normalization with full provenance.

Rules enforced here:
- Coordinates are stored ONLY when a gazetteer country/city name is
  actually matched in the record's own text or extracted entities.
- A country match yields country-level identification (approximate
  centroid in map payloads, clearly flagged) — never a city coordinate.
- A city match yields that city's verified reference coordinate.
- The reporting source's own country is never used as the event/article
  location (collector may set country hints; geo provenance records how
  any assignment was derived).
- Original matched text is preserved in `original_text` / metadata.
No external geocoding provider is configured by default, so no network
geocoding occurs; the built-in gazetteer is the sole coordinate source.
"""

import re
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.extraction import normalize_entity_name
from app.db.models import Country, Location
from app.services.geo_seed import (CITY_GAZETTEER, CITY_VERIFICATION,
                                   COORDINATE_SOURCE, COUNTRY_CENTROIDS,
                                   COUNTRY_VERIFICATION, EXTRA_COUNTRIES)

CITY_BY_COUNTRY: dict[str, list[tuple[str, str, float, float]]] = {}
for _ar, _en, _code, _lat, _lng in CITY_GAZETTEER:
    CITY_BY_COUNTRY.setdefault(_code, []).append((_ar, _en, _lat, _lng))

# Precomputed normalized index for fast matching at ingest scale:
# (normalized_name, matched_text, city_dict). Names are normalized once
# at import instead of on every article.
_CITY_INDEX: list[tuple[str, str, dict]] = []
for _ar, _en, _code, _lat, _lng in CITY_GAZETTEER:
    _city = {"name_ar": _ar, "name_en": _en, "country_code": _code,
             "latitude": _lat, "longitude": _lng}
    for _name in (_ar, _en):
        _CITY_INDEX.append((normalize_entity_name(_name), _name, _city))


def _city_name_hit(normalized: str, norm_name: str) -> bool:
    if not norm_name:
        return False
    if len(norm_name) >= 4 and not norm_name.isascii():
        return norm_name in normalized  # Arabic names: substring (و/ب/ال prefixes attach)
    # Batch 90: short names and ALL latin-script names require clean
    # boundaries — raw substring matched city names hiding inside
    # unrelated foreign words, plotting overseas stories inside Yemen.
    # Short names (<=3 normalized chars) require clean boundaries so e.g.
    # "اب" (Ibb) cannot match inside unrelated words.
    start = 0
    while True:
        idx = normalized.find(norm_name, start)
        if idx < 0:
            return False
        before_ok = idx == 0 or not normalized[idx - 1].isalpha()
        end = idx + len(norm_name)
        after_ok = end >= len(normalized) or not normalized[end].isalpha()
        if before_ok and after_ok:
            return True
        start = idx + 1


def validate_coordinates(lat: Optional[float], lng: Optional[float]) -> bool:
    return lat is not None and lng is not None and -90 <= lat <= 90 and -180 <= lng <= 180


def _contains_name(normalized_text: str, name: str) -> bool:
    """Bounded name hit (Batch 18 root-cause fix).

    Previously this was a raw substring test over (name_ar, name_en,
    code): the 2-letter country CODE matched inside unrelated words —
    "ye" inside "yesterday/years", "in" inside half of English — so
    any article mentioning no full country name inherited an arbitrary
    country (in production: "YE" for world/sports news). Short names
    now require clean boundaries via _city_name_hit; full names keep
    substring semantics.
    """
    if not name:
        return False
    return _city_name_hit(normalized_text, normalize_entity_name(name))


async def seed_geo(session: AsyncSession) -> dict:
    """Idempotently seed country centroids + city Locations. Returns counts."""
    countries_seeded = 0
    cities_seeded = 0
    by_code = {c.code: c for c in (await session.execute(select(Country))).scalars().all()}
    for code, (name_en, name_ar) in EXTRA_COUNTRIES.items():
        if code not in by_code:
            country = Country(code=code, name_en=name_en, name_ar=name_ar, is_monitored=True)
            session.add(country)
            await session.flush()
            by_code[code] = country
            countries_seeded += 1
    for code, (lat, lng) in COUNTRY_CENTROIDS.items():
        country = by_code.get(code)
        if country and country.latitude is None:
            country.latitude = lat
            country.longitude = lng
            country.coordinate_source = COORDINATE_SOURCE + ":country-centroid"
            country.verification_status = COUNTRY_VERIFICATION
            countries_seeded += 1
    skipped_cities: list[str] = []  # Batch 88
    existing = {(l.city or "", l.place_name or "") for l in (await session.execute(select(Location))).scalars().all()}
    for name_ar, name_en, code, lat, lng in CITY_GAZETTEER:
        city_value = name_ar
        place_value = f"{name_ar} ({name_en})"
        if (city_value, place_value) in existing:
            continue
        if code not in by_code:
            # Batch 88: gazetteer cities whose country code has no Country
            # row used to insert country_id=NULL -> NotNullViolation aborted
            # the WHOLE seed_geo flush, so the scheduled geo sweep crashed
            # every cycle on a fresh DB. Skip orphans instead.
            skipped_cities.append(code)
            continue
        session.add(Location(
            country_id=by_code[code].id,
            city=city_value, place_name=place_value,
            latitude=lat, longitude=lng,
            coordinate_source=COORDINATE_SOURCE + ":city-centre",
            verification_status=CITY_VERIFICATION,
            precision="city",
            original_text=f"{name_ar}|{name_en}",
        ))
        cities_seeded += 1
    await session.flush()
    return {"countries_seeded": countries_seeded, "cities_seeded": cities_seeded,
            "skipped_city_codes": sorted(set(skipped_cities))}  # Batch 88


def match_country_in_text(text: str, countries: list[Country]) -> Optional[tuple[Country, str]]:
    """Longest normalized country-name match (AR or EN) in text."""
    normalized = normalize_entity_name(text)
    best: Optional[tuple[Country, str, int]] = None
    for country in countries:
        # Batch 18: country CODES are not matched in free text at all —
        # even word-bounded they collide with English function words
        # ("in", "us", "am"...). Names (AR/EN) carry the signal.
        for name in (country.name_ar, country.name_en):
            if not name or len(name.strip()) < 2:
                continue
            if _contains_name(normalized, name):
                score = len(name)
                if best is None or score > best[2]:
                    best = (country, name, score)
    if best:
        return best[0], best[1]
    return None


def match_city_in_text(text: str) -> Optional[dict]:
    """Longest gazetteer city match (AR or EN) in text."""
    normalized = normalize_entity_name(text)
    best: Optional[dict] = None
    for norm_name, matched, city in _CITY_INDEX:
        if _city_name_hit(normalized, norm_name):
            if best is None or len(matched) > len(best["matched_text"]):
                best = {**city, "matched_text": matched}
    return best


async def get_or_create_city_location(session: AsyncSession, city: dict) -> Location:
    stmt = select(Location).where(Location.city == city["name_ar"],
                                  Location.latitude == city["latitude"])
    loc = (await session.execute(stmt)).scalar_one_or_none()
    if loc:
        return loc
    country = (await session.execute(select(Country).where(
        Country.code == city["country_code"]))).scalar_one_or_none()
    if country is None:  # Batch 88: never insert Location(country_id=NULL)
        _names = EXTRA_COUNTRIES.get(city["country_code"])
        country = Country(code=city["country_code"],
                          name_en=_names[0] if _names else city["country_code"],
                          name_ar=_names[1] if _names else city["country_code"],
                          is_monitored=True)
        session.add(country)
        await session.flush()
    loc = Location(
        country_id=country.id if country else None,
        city=city["name_ar"], place_name=f"{city['name_ar']} ({city['name_en']})",
        latitude=city["latitude"], longitude=city["longitude"],
        coordinate_source=COORDINATE_SOURCE + ":city-centre",
        verification_status=CITY_VERIFICATION, precision="city",
        original_text=f"{city['name_ar']}|{city['name_en']}",
    )
    session.add(loc)
    await session.flush()
    return loc


async def normalize_geo_for_text(session: AsyncSession, text: str,
                                 entity_names: list[str] | None = None) -> dict:
    """Derive country/city ids + provenance for a piece of text.

    Entity names (already extracted from this record) take precedence,
    then gazetteer text matching. Returns a dict; ids may be None when
    nothing reliable matched — callers must leave coords unset then.
    """
    countries = (await session.execute(select(Country))).scalars().all()
    by_norm_name: dict[str, Country] = {}
    for c in countries:
        # Batch 18: country CODES are excluded from the entity index —
        # a bare extracted entity "YE"/"IN" is noise, never a country.
        for name in (c.name_ar, c.name_en):
            if name:
                by_norm_name[normalize_entity_name(name)] = c

    result: dict = {"country_id": None, "location_id": None,
                    "matched_country_text": None, "matched_city_text": None,
                    "country_source": None, "city_source": None}
    combined = text or ""
    # 1) entities first (they came from this record's own text)
    for entity_name in (entity_names or []):
        country = by_norm_name.get(normalize_entity_name(entity_name))
        if country and not result["country_id"]:
            result["country_id"] = country.id
            result["matched_country_text"] = entity_name
            result["country_source"] = "extracted_entity"
        city = match_city_in_text(entity_name)
        if city and not result["location_id"]:
            loc = await get_or_create_city_location(session, city)
            result["location_id"] = loc.id
            result["matched_city_text"] = city["matched_text"]
            result["city_source"] = "extracted_entity"
            if not result["country_id"] and loc.country_id:
                result["country_id"] = loc.country_id
    # 2) gazetteer text match (title/summary/content combined by caller)
    if not result["country_id"]:
        m = match_country_in_text(combined, countries)
        if m:
            result["country_id"] = m[0].id
            result["matched_country_text"] = m[1]
            result["country_source"] = "gazetteer_text"
    if not result["location_id"]:
        city = match_city_in_text(combined)
        if city:
            # A bare country name that is also a capital (e.g. الجزائر)
            # matches a city entry; keep it, but provenance stays honest.
            loc = await get_or_create_city_location(session, city)
            result["location_id"] = loc.id
            result["matched_city_text"] = city["matched_text"]
            result["city_source"] = "gazetteer_text"
            if not result["country_id"] and loc.country_id:
                result["country_id"] = loc.country_id
                result["country_source"] = "city_country"
    return result


def resolve_display_coordinates(location: Optional[Location],
                                country: Optional[Country]) -> Optional[dict]:
    """Coordinates for map display with provenance, or None.

    City location (verified reference) wins; otherwise the country
    centroid is returned flagged as approximate country precision.
    """
    if location and validate_coordinates(location.latitude, location.longitude):
        return {"latitude": location.latitude, "longitude": location.longitude,
                "precision": location.precision or "city",
                "coordinate_source": location.coordinate_source or COORDINATE_SOURCE,
                "verification_status": location.verification_status or "unknown",
                "approx": (location.precision not in (None, "city"))}
    if country and validate_coordinates(country.latitude, country.longitude):
        return {"latitude": country.latitude, "longitude": country.longitude,
                "precision": "country_centroid",
                "coordinate_source": country.coordinate_source or (COORDINATE_SOURCE + ":country-centroid"),
                "verification_status": country.verification_status or "unknown",
                "approx": True}
    return None


async def apply_geo_to_article(session: AsyncSession, article, entity_names: list[str]) -> dict:
    text = " ".join(p for p in (article.title, article.summary, article.content) if p)
    geo = await normalize_geo_for_text(session, text, entity_names)
    if geo["country_id"] and not article.country_id:
        article.country_id = geo["country_id"]
    if geo["location_id"] and not article.location_id:
        article.location_id = geo["location_id"]
    meta = dict(article.article_metadata or {})
    meta["geo"] = {k: geo[k] for k in ("matched_country_text", "matched_city_text",
                                       "country_source", "city_source")}
    article.article_metadata = meta
    await session.flush()
    return geo


async def normalize_unlocated_articles(limit: int = 20) -> dict:
    """Scheduler entry point: geo-normalize recent articles lacking geo.

    Bounded and idempotent: only articles with neither country nor
    location are considered, and provenance is stored in metadata.
    """
    from app.ai.extraction import normalize_entity_name as _norm  # noqa: F401
    from app.db.models import Country, Entity, NewsArticle, NewsEntity, NewsSource  # Batch 88
    from app.core.database import AsyncSessionLocal

    stats = {"considered": 0, "country_set": 0, "location_set": 0, "source_country_set": 0}  # Batch 88
    async with AsyncSessionLocal() as session:
        await seed_geo(session)
        await session.commit()
        # Batch 88: source-country inheritance (bulk, bounded). Articles
        # whose source carries a country adopt it at once — before this,
        # country-less seeds meant Yemeni/regional articles sat with
        # country_id NULL (Yemen/ME tabs starved) until the slow
        # per-article geo pass happened to guess a country. Region is
        # then recomputed for country-bearing rows still carrying the
        # ingest-time 'international' default.
        from sqlalchemy import or_, update

        _src_country = (select(NewsSource.country_id)
                        .where(NewsSource.id == NewsArticle.source_id).scalar_subquery())
        _ids = (select(NewsArticle.id)
                .where(NewsArticle.country_id.is_(None),
                       NewsArticle.source_id.in_(
                           select(NewsSource.id).where(NewsSource.country_id.is_not(None))))
                .order_by(NewsArticle.published_at.desc().nulls_last())
                .limit(2000))
        _res = await session.execute(
            update(NewsArticle).where(NewsArticle.id.in_(_ids))
            .values(country_id=_src_country))
        stats["source_country_set"] = _res.rowcount or 0
        from app.services.threat import classify_region

        for _cid, _code, _region in (await session.execute(
                select(Country.id, Country.code, Country.region))).all():
            _rc = classify_region(_code, _region)
            if _rc == "international":
                continue
            await session.execute(
                update(NewsArticle)
                .where(NewsArticle.country_id == _cid,
                       or_(NewsArticle.region_class.is_(None),
                           NewsArticle.region_class == "international"))
                .values(region_class=_rc))
        # Batch 88: commit the bulk inheritance BEFORE the per-article
        # pass, and isolate per-article failures with savepoints — one
        # poisoned row (bad encoding, DB hiccup) previously aborted the
        # whole sweep and rolled the inheritance back with it.
        await session.commit()
        stmt = (select(NewsArticle).where(NewsArticle.location_id.is_(None))
                .order_by(NewsArticle.published_at.desc()).limit(limit))
        articles = (await session.execute(stmt)).scalars().all()
        for article in articles:
            stats["considered"] += 1
            try:
                async with session.begin_nested():
                    entity_names = list((await session.execute(
                        select(Entity.value).join(NewsEntity, NewsEntity.entity_id == Entity.id)
                        .where(NewsEntity.news_article_id == article.id))).scalars().all())
                    before_c, before_l = article.country_id, article.location_id
                    await apply_geo_to_article(session, article, entity_names)
                if article.country_id and not before_c:
                    stats["country_set"] += 1
                if article.location_id and not before_l:
                    stats["location_set"] += 1
            except Exception:
                stats["errors"] = stats.get("errors", 0) + 1
                await session.rollback()
        await session.commit()
    return stats
