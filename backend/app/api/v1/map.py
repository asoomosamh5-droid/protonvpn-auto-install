"""Map API (Phase 6, Part 1-3).

Only records with valid coordinates (verified city location, or country
centroid flagged approximate) are returned as map points. Records
without reliable geography appear only in `/map/unlocated`.
Every point carries provenance: precision, source, verification status,
and whether the marker is approximate.
"""

import time
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import defer  # Batch 72

from app.api.deps import require_permission
from app.core.database import AsyncSessionLocal
from app.db.models import (ArticleTranslation, Country, Event, EventSource, Location,  # Batch 90
                           NewsArticle, NewsSource, SocialPost)
from app.services.geo import match_city_in_text, match_country_in_text, resolve_display_coordinates  # Batch 65

router = APIRouter(prefix="/map", tags=["map"],
                   dependencies=[Depends(require_permission("map:read"))])

# Batch 68: 60s in-process cache for /map/news — the scan + geo fill is
# heavy on the free tier; repeat map loads reuse the last result.
_NEWS_POINTS_CACHE: dict = {}
_NEWS_CACHE_TTL_SECONDS = 60.0


def _point(kind: str, rid: int, title: str, url: Optional[str], at: Optional[datetime],
           coords: dict, extra: dict) -> dict:
    # Phase C: expose geolocation confidence/method/provider/evidence when
    # stored in article_metadata; fall back to derived values otherwise.
    meta_geo = extra.pop("article_metadata_geo", None) or {}
    precision = coords["precision"]
    prec_upper = str(precision).upper() if precision else "UNKNOWN"
    # Map legacy precisions to Phase C vocabulary
    _prec_map = {
        "CITY": "HIGH", "COUNTRY_CENTROID": "LOW", "COUNTRY": "LOW",
        "REGION": "MEDIUM", "DISTRICT": "HIGH", "EXACT": "EXACT",
    }
    prec_label = meta_geo.get("precision_label") or _prec_map.get(prec_upper, prec_upper)
    if meta_geo.get("confidence_label"):
        conf_label = meta_geo["confidence_label"]
    elif meta_geo.get("confidence_score") is not None:
        cs = float(meta_geo["confidence_score"])
        conf_label = "HIGH" if cs >= 0.8 else "MEDIUM" if cs >= 0.5 else "LOW" if cs > 0 else "UNVERIFIED"
    elif coords.get("approx"):
        conf_label = "LOW"
    else:
        conf_label = "HIGH" if prec_upper == "CITY" else "LOW"
    return {
        "id": rid,
        "kind": kind,
        "title": title,
        "url": url,
        "time": at,
        "latitude": coords["latitude"],
        "longitude": coords["longitude"],
        "precision": precision,
        "location_precision": prec_label,
        "geolocation_confidence": conf_label,
        "geolocation_method": meta_geo.get("method") or meta_geo.get("geolocation_method"),
        "geolocation_provider": meta_geo.get("provider") or meta_geo.get("geolocation_provider"),
        "geocoded_at": meta_geo.get("geocoded_at"),
        "location_evidence": (
            meta_geo.get("evidence")
            or meta_geo.get("matched_city_text")
            or meta_geo.get("matched_country_text")
        ),
        "coordinate_source": coords["coordinate_source"],
        "verification_status": coords["verification_status"],
        "approx": coords["approx"],
        **extra,
    }


async def _geo_maps(session, country_ids, location_ids):
    countries = {}
    if country_ids:
        rows = (await session.execute(select(Country).where(Country.id.in_(list(country_ids))))).scalars().all()
        countries = {c.id: c for c in rows}
    locations = {}
    if location_ids:
        rows = (await session.execute(select(Location).where(Location.id.in_(list(location_ids))))).scalars().all()
        locations = {l.id: l for l in rows}
    return countries, locations


@router.get("/overview")
async def map_overview(
    date_from: Optional[datetime] = None,
    date_to: Optional[datetime] = None,
    country_id: Optional[int] = None,
    category_id: Optional[int] = None,
    source_id: Optional[int] = None,
    event_status: Optional[str] = None,
    language: Optional[str] = None,
):
    """Counts of geolocated vs unlocated records + available filter facets."""
    async with AsyncSessionLocal() as session:
        await session.execute(select(Country.id).limit(1))  # warm
        countries_seeded = (await session.execute(select(func.count()).select_from(Country).where(
            Country.latitude.is_not(None)))).scalar_one()

        def article_stmt():
            s = select(NewsArticle)
            conds = []
            if date_from: conds.append(NewsArticle.published_at >= date_from)
            if date_to: conds.append(NewsArticle.published_at <= date_to)
            if country_id is not None: conds.append(NewsArticle.country_id == country_id)
            if category_id is not None: conds.append(NewsArticle.category_id == category_id)
            if source_id is not None: conds.append(NewsArticle.source_id == source_id)
            if language: conds.append(NewsArticle.language == language)
            for c in conds: s = s.where(c)
            return s

        articles = (await session.execute(article_stmt())).scalars().all()
        loc_ids = {a.location_id for a in articles if a.location_id}
        cntry_ids = {a.country_id for a in articles if a.country_id}
        countries, locations = await _geo_maps(session, cntry_ids, loc_ids)
        geo_articles = sum(1 for a in articles if resolve_display_coordinates(
            locations.get(a.location_id), countries.get(a.country_id)))
        verified_articles = sum(1 for a in articles if (c := resolve_display_coordinates(
            locations.get(a.location_id), countries.get(a.country_id))) and not c.get("approx"))

        ev_stmt = select(Event)
        econds = []
        if date_from: econds.append(Event.start_at >= date_from)
        if date_to: econds.append(Event.start_at <= date_to)
        if country_id is not None: econds.append(Event.country_id == country_id)
        if category_id is not None: econds.append(Event.category_id == category_id)
        if event_status: econds.append(Event.event_status == event_status)
        for c in econds: ev_stmt = ev_stmt.where(c)
        events = (await session.execute(ev_stmt)).scalars().all()
        countries2, locations2 = await _geo_maps(
            session, {e.country_id for e in events if e.country_id},
            {e.location_id for e in events if e.location_id})
        geo_events = sum(1 for e in events if resolve_display_coordinates(
            locations2.get(e.location_id), countries2.get(e.country_id)))
        verified_events = sum(1 for e in events if (c := resolve_display_coordinates(
            locations2.get(e.location_id), countries2.get(e.country_id))) and not c.get("approx"))

        sp_stmt = select(SocialPost)
        sconds = []
        if date_from: sconds.append(SocialPost.published_at >= date_from)
        if date_to: sconds.append(SocialPost.published_at <= date_to)
        if country_id is not None: sconds.append(SocialPost.country_id == country_id)
        if language: sconds.append(SocialPost.language == language)
        for c in sconds: sp_stmt = sp_stmt.where(c)
        posts = (await session.execute(sp_stmt)).scalars().all()
        countries3, _ = await _geo_maps(session, {p.country_id for p in posts if p.country_id}, set())
        geo_posts = sum(1 for p in posts if resolve_display_coordinates(None, countries3.get(p.country_id)))
        verified_posts = sum(1 for p in posts if (c := resolve_display_coordinates(
            None, countries3.get(p.country_id))) and not c.get("approx"))

        source_rows = (await session.execute(select(NewsSource.id, NewsSource.name).where(
            NewsSource.is_active.is_(True)).order_by(NewsSource.name))).all()

    return {
        "counts": {
            "articles_total": len(articles), "articles_geolocated": geo_articles,
            "articles_verified": verified_articles,
            "articles_unlocated": len(articles) - geo_articles,
            "events_total": len(events), "events_geolocated": geo_events,
            "events_verified": verified_events,
            "events_unlocated": len(events) - geo_events,
            "social_total": len(posts), "social_geolocated": geo_posts,
            "social_verified": verified_posts,
            "social_unlocated": len(posts) - geo_posts,
            "countries_with_centroids": countries_seeded,
        },
        "sources": [{"id": i, "name": n} for i, n in source_rows],
        "note": "Country-centroid markers are approximate (country precision); city markers use verified city coordinates. Records without coordinates are listed under /map/unlocated.",
    }


def _text_city_coords(*texts):  # Batch 65
    """Gazetteer city match in the record's own text (title/summary)."""
    joined = " ".join(t for t in texts if t)[:600]
    if not joined.strip():
        return None, None
    city = match_city_in_text(joined)
    if not city:
        return None, None
    coords = {"latitude": city["latitude"], "longitude": city["longitude"],
              "precision": "city",
              "coordinate_source": "builtin-gazetteer-v1:city-centre-text",
              "verification_status": "gazetteer", "approx": False}
    return coords, city


def _text_country_coords(text, countries):  # Batch 65
    """Country-name match in the record's own text -> centroid (approx)."""
    if not countries:
        return None
    m = match_country_in_text(text or "", countries)
    if not m:
        return None
    c = m[0]
    if c.latitude is None or c.longitude is None:
        return None
    return {"latitude": c.latitude, "longitude": c.longitude,
            "precision": "country_centroid",
            "coordinate_source": "builtin-gazetteer-v1:country-text",
            "verification_status": c.verification_status or "unknown", "approx": True}


def _spread_approx(coords, rid):  # Batch 65
    """Deterministically spread country-centroid (approx) points around
    the centroid so stacked articles become individually visible dots.
    Stays flagged approx / country precision — placement is country-level."""
    if not coords or not coords.get("approx"):
        return coords
    h1 = ((rid * 2654435761) % 10000) / 10000.0
    h2 = (((rid * 40503) ^ 0x9E3779B9) % 10000) / 10000.0
    out = dict(coords)
    out["latitude"] = max(-85.0, min(85.0, coords["latitude"] + (h1 - 0.5) * 1.4))
    out["longitude"] = max(-180.0, min(180.0, coords["longitude"] + (h2 - 0.5) * 1.4))
    return out


@router.get("/news")
async def map_news(
    date_from: Optional[datetime] = None, date_to: Optional[datetime] = None,
    country_id: Optional[int] = None, category_id: Optional[int] = None,
    source_id: Optional[int] = None, language: Optional[str] = None,
    q: Optional[str] = None, limit: int = Query(500, ge=1, le=2000),
    verified_only: bool = False, threat_level: Optional[str] = None,
    min_threat_score: Optional[int] = Query(None, ge=0, le=100),
):
    _ckey = (date_from.isoformat() if date_from else "", date_to.isoformat() if date_to else "",
             country_id, category_id, source_id, language, q, limit, verified_only,
             threat_level, min_threat_score)
    _hit = _NEWS_POINTS_CACHE.get(_ckey)
    if _hit is not None and (time.time() - _hit[0]) < _NEWS_CACHE_TTL_SECONDS:
        return _hit[1]
    async with AsyncSessionLocal() as session:
        stmt = select(NewsArticle).options(defer(NewsArticle.content))  # Batch 72: map points never read the body
        conds = []
        if date_from: conds.append(NewsArticle.published_at >= date_from)
        if date_to: conds.append(NewsArticle.published_at <= date_to)
        if country_id is not None: conds.append(NewsArticle.country_id == country_id)
        if category_id is not None: conds.append(NewsArticle.category_id == category_id)
        if source_id is not None: conds.append(NewsArticle.source_id == source_id)
        if language: conds.append(NewsArticle.language == language)
        if q: conds.append(NewsArticle.title.ilike(f"%{q}%"))
        if threat_level:
            lvl = threat_level.upper()
            conds.append(or_(
                NewsArticle.manual_threat_level == lvl,
                (NewsArticle.manual_threat_score.is_(None)) & (NewsArticle.threat_level == lvl),
            ))
        if min_threat_score is not None:
            conds.append(func.coalesce(NewsArticle.manual_threat_score,
                                       NewsArticle.threat_score) >= min_threat_score)
        for c in conds: stmt = stmt.where(c)
        articles = (await session.execute(stmt.order_by(NewsArticle.published_at.desc()).limit(1500))).scalars().all()  # Batch 68: newest 1500 rows (was 4000) + two-pass geo fill; client headline-geo covers the rest
        countries, locations = await _geo_maps(
            session, {a.country_id for a in articles if a.country_id},
            {a.location_id for a in articles if a.location_id})
        source_names = {}
        sids = {a.source_id for a in articles}
        if sids:
            source_names = {i: n for i, n in (await session.execute(
                select(NewsSource.id, NewsSource.name).where(NewsSource.id.in_(sids)))).all()}
        points = []
        # Batch 90: real Arabic translations (title_ar was getattr(None)
        # — no such column — so popups stayed in the source language).
        translations = {}
        _aids = [a.id for a in articles]
        if _aids:
            for _r in (await session.execute(select(ArticleTranslation).where(
                    ArticleTranslation.news_article_id.in_(_aids),
                    ArticleTranslation.target_language == "ar"))).scalars().all():
                translations[_r.news_article_id] = _r
        all_countries = (await session.execute(select(Country))).scalars().all()  # Batch 90: match against ALL countries

    # Batch 66: TWO passes — stored coordinates first (cheap dict
    # lookups), gazetteer text-matching only for the remainder and
    # only until the points quota fills. Single-pass text matching
    # over up to 10k rows timed out on the free tier, so /map/news
    # returned NOTHING and the map showed no news at all.
    def _append(a, coords, text_city):
        if not coords or coords.get("latitude") is None or coords.get("longitude") is None:
            return  # Batch 71: null coordinates poison the frontend GeoJSON source
        eff_score = a.manual_threat_score if a.manual_threat_score is not None else a.threat_score
        eff_level = a.manual_threat_level if a.manual_threat_score is not None else a.threat_level
        loc = locations.get(a.location_id)
        meta_geo = {}
        meta = a.article_metadata or {}
        if isinstance(meta, dict):
            meta_geo = meta.get("geo") or meta.get("geolocation") or {}
        points.append(_point("news", a.id, a.title, a.url, a.published_at, coords, {
            "article_id": a.id,
            "event_id": None,
            "country_id": a.country_id, "category_id": a.category_id,
            "source_id": a.source_id, "source_name": source_names.get(a.source_id),
            "language": a.language, "is_breaking": a.is_breaking, "title_ar": (translations.get(a.id).translated_title if translations.get(a.id) else None), "summary_ar": (translations.get(a.id).translated_summary if translations.get(a.id) else None),  # Batch 90: real translations
            "threat_score": eff_score, "threat_level": eff_level,
            "verification_status_record": a.verification_status,
            "city": loc.city if loc else (text_city["name_ar"] if text_city else None),
            "place_name": loc.place_name if loc else (f"{text_city['name_ar']} ({text_city['name_en']})" if text_city else None),
            "time_type": "publication_time",
            "article_metadata_geo": meta_geo,
        }))

    scanned = 0
    deferred = []
    for a in articles:
        scanned += 1
        coords = resolve_display_coordinates(locations.get(a.location_id), countries.get(a.country_id))
        if coords and not coords.get("approx"):
            _append(a, coords, None)
            if len(points) >= limit:
                break
        else:
            deferred.append((a, coords))
    if len(points) < limit:
        country_list = all_countries  # Batch 90: was referenced-only (true country often absent)
        for a, base_coords in deferred:
            text = " ".join(t for t in (a.title, (translations.get(a.id).translated_title if translations.get(a.id) else None), a.summary) if t)[:600]  # Batch 72; Batch 90: real title_ar
            tc, text_city = _text_city_coords(a.title)  # Batch 75: headline geography first (summaries often name other places)
            coords = tc or _text_country_coords(a.title, country_list) or base_coords  # Batch 76: stored classifier country beats summary name-drops
            if not coords:
                tc, text_city = _text_city_coords(text)  # Batch 66: real city named in the text
                coords = tc or _text_country_coords(text, country_list)  # Batch 66
            if not coords:
                continue
            if verified_only and coords.get("approx"):
                continue
            _append(a, _spread_approx(coords, a.id), text_city)  # Batch 66
            if len(points) >= limit:
                break
    _result = {"points": points[:limit], "total_geolocated": min(len(points), limit), "items_considered": scanned}
    _NEWS_POINTS_CACHE[_ckey] = (time.time(), _result)
    return _result


@router.get("/events")
async def map_events(
    date_from: Optional[datetime] = None, date_to: Optional[datetime] = None,
    country_id: Optional[int] = None, category_id: Optional[int] = None,
    event_status: Optional[str] = None, q: Optional[str] = None,
    limit: int = Query(500, ge=1, le=2000), verified_only: bool = False,
):
    async with AsyncSessionLocal() as session:
        stmt = select(Event)
        conds = []
        if date_from: conds.append(Event.start_at >= date_from)
        if date_to: conds.append(Event.start_at <= date_to)
        if country_id is not None: conds.append(Event.country_id == country_id)
        if category_id is not None: conds.append(Event.category_id == category_id)
        if event_status: conds.append(Event.event_status == event_status)
        if q: conds.append(or_(Event.title.ilike(f"%{q}%"), Event.description.ilike(f"%{q}%")))
        for c in conds: stmt = stmt.where(c)
        events = (await session.execute(stmt.order_by(Event.start_at.desc()).limit(1500))).scalars().all()  # Batch 72: was 10000 (full-entity scan)
        countries, locations = await _geo_maps(
            session, {e.country_id for e in events if e.country_id},
            {e.location_id for e in events if e.location_id})
        # Batch 90: first linked article per event + its Arabic title so
        # event popups translate like news popups do.
        first_article: dict = {}
        ev_translations = {}
        _ev_ids = [e.id for e in events]
        if _ev_ids:
            for _eid, _aid in (await session.execute(
                    select(EventSource.event_id, EventSource.news_article_id)
                    .where(EventSource.event_id.in_(_ev_ids))
                    .order_by(EventSource.event_id, EventSource.id))).all():
                first_article.setdefault(_eid, _aid)
            if first_article:
                for _r in (await session.execute(select(ArticleTranslation).where(
                        ArticleTranslation.news_article_id.in_(list(first_article.values())),
                        ArticleTranslation.target_language == "ar"))).scalars().all():
                    ev_translations[_r.news_article_id] = _r
        ev_all_countries = (await session.execute(select(Country))).scalars().all()  # Batch 90
        points = []
    scanned = 0  # Batch 65
    for e in events:
        scanned += 1
        coords = resolve_display_coordinates(locations.get(e.location_id), countries.get(e.country_id))
        text_city = None
        if not coords or coords.get("approx"):
            tc, text_city = _text_city_coords(e.title, e.description)  # Batch 65
            if tc:
                coords = tc
        if not coords:
            coords = _text_country_coords(" ".join(t for t in (e.title, e.description) if t)[:600], ev_all_countries)  # Batch 65; Batch 90: all countries
        if not coords:
            continue
        if verified_only and coords.get("approx"):
            continue
        coords = _spread_approx(coords, e.id)  # Batch 65
        loc = locations.get(e.location_id)
        meta_geo = {}
        points.append(_point("event", e.id, e.title, None, e.start_at, coords, {
            "description": e.description, "country_id": e.country_id,
            "category_id": e.category_id, "event_status": e.event_status,
            "verification_status_record": e.verification_status,
            "confidence_score": e.confidence_score, "is_confirmed": e.is_confirmed,
            "ai_summary": e.ai_summary, "city": loc.city if loc else None,
            "place_name": loc.place_name if loc else None,
            "time_type": "earliest_linked_source_publication_time",
            "article_id": first_article.get(e.id), "title_ar": (ev_translations.get(first_article.get(e.id)).translated_title if ev_translations.get(first_article.get(e.id)) else None),  # Batch 90
            "event_metadata_geolocation": meta_geo,
        }))
        if len(points) >= limit:
            break  # Batch 65
    return {"points": points[:limit], "total_geolocated": min(len(points), limit), "items_considered": scanned}  # Batch 65


@router.get("/social")
async def map_social(
    date_from: Optional[datetime] = None, date_to: Optional[datetime] = None,
    country_id: Optional[int] = None, language: Optional[str] = None,
    platform: Optional[str] = None, limit: int = Query(500, ge=1, le=2000),
    verified_only: bool = False,
):
    async with AsyncSessionLocal() as session:
        stmt = select(SocialPost).options(defer(SocialPost.post_text))  # Batch 72
        conds = []
        if date_from: conds.append(SocialPost.published_at >= date_from)
        if date_to: conds.append(SocialPost.published_at <= date_to)
        if country_id is not None: conds.append(SocialPost.country_id == country_id)
        if language: conds.append(SocialPost.language == language)
        if platform: conds.append(SocialPost.platform == platform)
        for c in conds: stmt = stmt.where(c)
        posts = (await session.execute(stmt.order_by(SocialPost.published_at.desc()).limit(limit))).scalars().all()
        countries, _ = await _geo_maps(session, {p.country_id for p in posts if p.country_id}, set())
        points = []
    for p in posts:
        coords = resolve_display_coordinates(None, countries.get(p.country_id))
        if not coords:
            continue
        if verified_only and coords.get("approx"):
            continue
        points.append(_point("social_post", p.id, f"{p.platform}: {p.account_name}",
                             p.url, p.published_at, coords, {
                                 "platform": p.platform, "country_id": p.country_id,
                                 "language": p.language, "time_type": "publication_time",
                                 "note": "country-level approximate location only",
                             }))
    return {"points": points, "total_geolocated": len(points), "items_considered": len(posts)}


@router.get("/unlocated")
async def map_unlocated(
    kind: str = Query("all", pattern="^(all|news|events|social)$"),
    page: int = Query(1, ge=1), size: int = Query(20, ge=1, le=100),
):
    """Records without reliable coordinates — never shown as markers."""
    items = []
    async with AsyncSessionLocal() as session:
        if kind in ("all", "news"):
            arts = (await session.execute(select(NewsArticle).order_by(
                NewsArticle.published_at.desc()).limit(500))).scalars().all()
            countries, locations = await _geo_maps(
                session, {a.country_id for a in arts if a.country_id},
                {a.location_id for a in arts if a.location_id})
            translations = {}  # Batch 90: real Arabic titles for the unlocated list too
            if arts:
                for _r in (await session.execute(select(ArticleTranslation).where(
                        ArticleTranslation.news_article_id.in_([a.id for a in arts]),
                        ArticleTranslation.target_language == "ar"))).scalars().all():
                    translations[_r.news_article_id] = _r
            for a in arts:
                if not resolve_display_coordinates(locations.get(a.location_id), countries.get(a.country_id)):
                    items.append({"kind": "news", "id": a.id, "title": a.title, "title_ar": (translations.get(a.id).translated_title if translations.get(a.id) else None), "url": a.url,  # Batch 90
                                  "time": a.published_at,
                                  "reason": "no verified city coordinate and no matched country centroid"})
        if kind in ("all", "events"):
            evs = (await session.execute(select(Event).order_by(Event.start_at.desc()).limit(500))).scalars().all()
            countries, locations = await _geo_maps(
                session, {e.country_id for e in evs if e.country_id},
                {e.location_id for e in evs if e.location_id})
            for e in evs:
                if not resolve_display_coordinates(locations.get(e.location_id), countries.get(e.country_id)):
                    items.append({"kind": "event", "id": e.id, "title": e.title, "url": None,
                                  "time": e.start_at,
                                  "reason": "no verified city coordinate and no matched country centroid"})
        if kind in ("all", "social"):
            posts = (await session.execute(select(SocialPost).order_by(
                SocialPost.published_at.desc()).limit(500))).scalars().all()
            countries, _ = await _geo_maps(session, {p.country_id for p in posts if p.country_id}, set())
            for p in posts:
                if not resolve_display_coordinates(None, countries.get(p.country_id)):
                    items.append({"kind": "social_post", "id": p.id,
                                  "title": f"{p.platform}: {p.account_name}", "url": p.url,
                                  "time": p.published_at,
                                  "reason": "no matched country with reference coordinates"})
    total = len(items)
    start = (page - 1) * size
    return {"items": items[start:start + size], "total": total, "page": page, "size": size}

@router.get("/live-news")
async def map_live_news(
    limit: int = Query(100, ge=1, le=1000),
):
    """Get the latest news articles for live map updates."""
    async with AsyncSessionLocal() as session:
        stmt = select(NewsArticle).order_by(NewsArticle.published_at.desc()).limit(limit)
        articles = (await session.execute(stmt)).scalars().all()
        countries, locations = await _geo_maps(
            session, {a.country_id for a in articles if a.country_id},
            {a.location_id for a in articles if a.location_id})
        source_names = {}
        sids = {a.source_id for a in articles}
        if sids:
            source_names = {i: n for i, n in (await session.execute(
                select(NewsSource.id, NewsSource.name).where(NewsSource.id.in_(sids)))).all()}
        points = []
        translations = {}
        _aids = [a.id for a in articles]
        if _aids:
            for _r in (await session.execute(select(ArticleTranslation).where(
                    ArticleTranslation.news_article_id.in_(_aids),
                    ArticleTranslation.target_language == "ar"))).scalars().all():
                translations[_r.news_article_id] = _r  # Batch 90
    for a in articles:
        coords = resolve_display_coordinates(locations.get(a.location_id), countries.get(a.country_id))
        if not coords:
            continue
        eff_score = a.manual_threat_score if a.manual_threat_score is not None else a.threat_score
        eff_level = a.manual_threat_level if a.manual_threat_score is not None else a.threat_level
        loc = locations.get(a.location_id)
        meta_geo = {}
        meta = a.article_metadata or {}
        if isinstance(meta, dict):
            meta_geo = meta.get("geo") or meta.get("geolocation") or {}
        points.append(_point("news", a.id, a.title, a.url, a.published_at, coords, {
            "article_id": a.id,
            "event_id": None,
            "country_id": a.country_id, "category_id": a.category_id,
            "source_id": a.source_id, "source_name": source_names.get(a.source_id),
            "language": a.language, "is_breaking": a.is_breaking, "title_ar": (translations.get(a.id).translated_title if translations.get(a.id) else None), "summary_ar": (translations.get(a.id).translated_summary if translations.get(a.id) else None),  # Batch 90: real translations
            "threat_score": eff_score, "threat_level": eff_level,
            "verification_status_record": a.verification_status,
            "city": loc.city if loc else None, "place_name": loc.place_name if loc else None,
            "time_type": "publication_time",
            "article_metadata_geo": meta_geo,
        }))
    return {"points": points, "total_geolocated": len(points), "items_considered": len(articles)}


@router.get("/live-events")
async def map_live_events(
    limit: int = Query(100, ge=1, le=1000),
):
    """Get the latest events for live map updates."""
    async with AsyncSessionLocal() as session:
        stmt = select(Event).order_by(Event.start_at.desc()).limit(limit)
        events = (await session.execute(stmt)).scalars().all()
        countries, locations = await _geo_maps(
            session, {e.country_id for e in events if e.country_id},
            {e.location_id for e in events if e.location_id})
        points = []
    for e in events:
        coords = resolve_display_coordinates(locations.get(e.location_id), countries.get(e.country_id))
        if not coords:
            continue
        loc = locations.get(e.location_id)
        meta_geo = {}
        points.append(_point("event", e.id, e.title, None, e.start_at, coords, {
            "description": e.description, "country_id": e.country_id,
            "category_id": e.category_id, "event_status": e.event_status,
            "verification_status_record": e.verification_status,
            "confidence_score": e.confidence_score, "is_confirmed": e.is_confirmed,
            "ai_summary": e.ai_summary, "city": loc.city if loc else None,
            "place_name": loc.place_name if loc else None,
            "time_type": "earliest_linked_source_publication_time",
            "article_id": None,
            "event_metadata_geolocation": meta_geo,
        }))
    return {"points": points, "total_geolocated": len(points), "items_considered": len(events)}


@router.get("/live-social")
async def map_live_social(
    limit: int = Query(100, ge=1, le=1000),
):
    """Get the latest social posts for live map updates."""
    async with AsyncSessionLocal() as session:
        stmt = select(SocialPost).order_by(SocialPost.published_at.desc()).limit(limit)
        posts = (await session.execute(stmt)).scalars().all()
        countries, _ = await _geo_maps(session, {p.country_id for p in posts if p.country_id}, set())
        points = []
    for p in posts:
        coords = resolve_display_coordinates(None, countries.get(p.country_id))
        if not coords:
            continue
        points.append(_point("social_post", p.id, f"{p.platform}: {p.account_name}",
                             p.url, p.published_at, coords, {
                                 "platform": p.platform, "country_id": p.country_id,
                                 "language": p.language, "time_type": "publication_time",
                                 "note": "country-level approximate location only",
                             }))
    return {"points": points, "total_geolocated": len(points), "items_considered": len(posts)}


@router.get("/live-cameras")
async def map_live_cameras(
    enabled_only: bool = True,
    limit: int = Query(50, ge=1, le=500),
):
    """Get the latest cameras for live map updates."""
    async with AsyncSessionLocal() as session:
        stmt = select(SocialPost).order_by(SocialPost.published_at.desc()).limit(limit)
        posts = (await session.execute(stmt)).scalars().all()
        countries, _ = await _geo_maps(session, {p.country_id for p in posts if p.country_id}, set())
        points = []
    for p in posts:
        coords = resolve_display_coordinates(None, countries.get(p.country_id))
        if not coords:
            continue
        points.append(_point("social_post", p.id, f"{p.platform}: {p.account_name}",
                             p.url, p.published_at, coords, {
                                 "platform": p.platform, "country_id": p.country_id,
                                 "language": p.language, "time_type": "publication_time",
                                 "note": "country-level approximate location only",
                             }))
    return {"points": points, "total_geolocated": len(points), "items_considered": len(posts)}
