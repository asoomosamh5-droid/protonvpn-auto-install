from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import load_only, selectinload  # Batch 88

from app.api.deps import get_current_user, require_permission
from app.core.database import AsyncSessionLocal
from app.db.models import (ArticleTranslation, Bookmark, Category, Country,
                           NewsArticle, NewsSource, User)
from app.schemas.news import (
    CategoryRead,
    CountryRead,
    LocationRead,
    NewsArticleDetailResponse,
    NewsArticleListResponse,
    NewsArticleRead,
    SourceBrief,
)
from app.services.audit import log_action
from app.services.threat import effective_threat, threat_level

router = APIRouter(prefix="/news", tags=["news"])

_EAGER = [
    selectinload(NewsArticle.source),
    selectinload(NewsArticle.country),
    selectinload(NewsArticle.category),
    selectinload(NewsArticle.location),
    selectinload(NewsArticle.media_assets),
]
# Batch 88: list payloads carried every article's FULL content (20/page)
# although cards never render it — defer the column on list endpoints
# (detail still loads it). _map_article(include_content=False) keeps the
# deferred attribute untouched (no lazy-load trap).
_LIST_EAGER = [*_EAGER, load_only(
    NewsArticle.id, NewsArticle.title, NewsArticle.summary, NewsArticle.url,
    NewsArticle.author, NewsArticle.language, NewsArticle.published_at,
    NewsArticle.published_at_source, NewsArticle.source_updated_at,
    NewsArticle.first_seen_at, NewsArticle.fetched_at, NewsArticle.last_checked_at,
    NewsArticle.is_breaking, NewsArticle.verification_status,
    NewsArticle.threat_score, NewsArticle.threat_level, NewsArticle.importance_score,
    NewsArticle.region_class, NewsArticle.threat_factors, NewsArticle.dedup_group_id,
    NewsArticle.article_metadata, NewsArticle.manual_threat_score,
    NewsArticle.manual_threat_level, NewsArticle.source_id, NewsArticle.country_id,
    NewsArticle.category_id, NewsArticle.location_id)]

_VALID_THREAT_LEVELS = {"CRITICAL", "HIGH", "MEDIUM", "LOW", "INFORMATIONAL"}
_VALID_VERIFICATION = {"verified", "unverified", "disputed"}


def _thumbnail_url(article: NewsArticle) -> Optional[str]:
    assets = getattr(article, "media_assets", None) or []
    for asset in assets:
        if (asset.type or "").lower() in ("image", "photo", "thumbnail"):
            return asset.url
    return assets[0].url if assets else None


def _collection_delay(article: NewsArticle) -> Optional[int]:
    """Seconds between source publication and our first fetch (derived
    only — never substituted when either timestamp is missing)."""
    pub, seen = article.published_at, article.first_seen_at or article.fetched_at
    if pub is None or seen is None:
        return None
    return max(0, int((seen - pub).total_seconds()))


def _map_article(article: NewsArticle, dedup_count: int = 1,
                 bookmarked: bool = False,
                 translation_ar: Optional[ArticleTranslation] = None,
                 include_content: bool = True) -> NewsArticleRead:  # Batch 88
    eff_score, eff_level, origin = effective_threat(article)
    return NewsArticleRead(
        id=article.id,
        title=article.title,
        summary=article.summary,
        content=article.content if include_content else None,  # Batch 88: lists defer content
        url=article.url,
        author=article.author,
        language=article.language,
        title_ar=translation_ar.translated_title if translation_ar else None,
        summary_ar=translation_ar.translated_summary if translation_ar else None,
        published_at=article.published_at,
        published_at_source=article.published_at_source,
        source_updated_at=article.source_updated_at,
        first_seen_at=article.first_seen_at,
        fetched_at=article.fetched_at,
        last_checked_at=article.last_checked_at,
        collection_delay_seconds=_collection_delay(article),
        is_breaking=article.is_breaking,
        verification_status=article.verification_status,
        threat_score=eff_score,
        threat_level=eff_level,
        importance_score=article.importance_score,
        region_class=article.region_class,
        threat_factors=article.threat_factors,
        threat_manual=(origin == "manual"),
        dedup_group_id=article.dedup_group_id,
        dedup_count=max(int(dedup_count or 1), 1),
        bookmarked=bookmarked,
        thumbnail_url=_thumbnail_url(article),
        source=SourceBrief.model_validate(article.source) if article.source else None,
        country=CountryRead.model_validate(article.country) if article.country else None,
        category=CategoryRead.model_validate(article.category) if article.category else None,
        location=LocationRead.model_validate(article.location) if article.location else None,
        geo_matched_country=((article.article_metadata or {}).get("geo") or {}).get("matched_country_text"),
    )


async def _dedup_counts(session, articles: list[NewsArticle]) -> dict[int, int]:
    """Articles per same-story group (group key = dedup_group_id or own id)."""
    keys = {(a.dedup_group_id or a.id) for a in articles}
    if not keys:
        return {}
    group_key = func.coalesce(NewsArticle.dedup_group_id, NewsArticle.id)
    rows = (await session.execute(
        select(group_key, func.count()).where(group_key.in_(keys)).group_by(group_key)
    )).all()
    return {int(k): int(c) for k, c in rows}


async def _bookmarked_ids(session, user_id: int | None,
                          articles: list[NewsArticle]) -> set[int]:
    if user_id is None or not articles:
        return set()
    ids = [a.id for a in articles]
    rows = (await session.execute(select(Bookmark.news_article_id).where(
        Bookmark.user_id == user_id, Bookmark.news_article_id.in_(ids)))).scalars().all()
    return set(rows)


async def _arabic_translations(session, articles) -> dict[int, ArticleTranslation]:
    """Batch 5: Arabic machine translations for these articles (one
    query per page/list — no per-row N+1)."""
    ids = [a.id for a in articles]
    if not ids:
        return {}
    rows = (await session.execute(
        select(ArticleTranslation).where(
            ArticleTranslation.news_article_id.in_(ids),
            ArticleTranslation.target_language == "ar"))).scalars().all()
    return {r.news_article_id: r for r in rows}


async def _optional_user(request: Request) -> User | None:
    """Resolve the caller if a valid active-account token is present.
    (The auth gate already enforces auth for /api/v1; this only personalizes
    responses such as the bookmarked flag.)"""
    auth = request.headers.get("authorization") or ""
    if not auth.lower().startswith("bearer "):
        return None
    from app.core.security import decode_token
    payload = decode_token(auth[7:].strip())
    if payload is None or payload.get("type") != "access":
        return None
    try:
        user_id = int(payload.get("sub"))
    except (TypeError, ValueError):
        return None
    async with AsyncSessionLocal() as session:
        user = (await session.execute(select(User).where(
            User.id == user_id))).scalar_one_or_none()
    if user is None or not user.is_active or (
            getattr(user, "account_status", None) or "active") != "active":
        return None
    return user


def _apply_filters(stmt, count_stmt, *, country_id, category_id, source_id,
                   is_breaking, language, q, date_from, date_to,
                   verification_status=None, region_class=None,
                   threat_level_filter=None, min_threat_score=None,
                   has_geo=None):
    conditions = []
    if country_id is not None:
        conditions.append(NewsArticle.country_id == country_id)
    if category_id is not None:
        conditions.append(NewsArticle.category_id == category_id)
    if source_id is not None:
        conditions.append(NewsArticle.source_id == source_id)
    if is_breaking is not None:
        conditions.append(NewsArticle.is_breaking.is_(is_breaking))
    if language:
        conditions.append(NewsArticle.language == language)
    if date_from is not None:
        conditions.append(NewsArticle.published_at >= date_from)
    if date_to is not None:
        conditions.append(NewsArticle.published_at <= date_to)
    if verification_status:
        conditions.append(NewsArticle.verification_status == verification_status)
    if region_class:
        conditions.append(NewsArticle.region_class == region_class)
    if threat_level_filter:
        lvl = threat_level_filter.upper()
        # Effective level: manual override wins when present.
        conditions.append(or_(
            NewsArticle.manual_threat_level == lvl,
            (NewsArticle.manual_threat_score.is_(None)) &
            (NewsArticle.threat_level == lvl),
        ))
    if min_threat_score is not None:
        conditions.append(func.coalesce(NewsArticle.manual_threat_score,
                                        NewsArticle.threat_score) >= min_threat_score)
    if has_geo is not None:
        if has_geo:
            conditions.append(NewsArticle.location_id.is_not(None))
        else:
            conditions.append(NewsArticle.location_id.is_(None))
    if q:
        like = f"%{q}%"
        conditions.append(or_(NewsArticle.title.ilike(like), NewsArticle.summary.ilike(like)))
    for cond in conditions:
        stmt = stmt.where(cond)
        count_stmt = count_stmt.where(cond)
    return stmt, count_stmt


def _order(sort: str):
    eff_threat = func.coalesce(NewsArticle.manual_threat_score,
                                NewsArticle.threat_score)
    if sort == "date_asc":
        return NewsArticle.published_at.asc().nulls_last()
    if sort == "threat_desc":
        return eff_threat.desc().nulls_last()
    if sort == "importance_desc":
        return NewsArticle.importance_score.desc().nulls_last()
    if sort == "fetched_desc":
        return func.coalesce(NewsArticle.first_seen_at,
                             NewsArticle.fetched_at).desc().nulls_last()
    return NewsArticle.published_at.desc().nulls_last()


@router.get("/bookmarks", response_model=NewsArticleListResponse)
async def list_bookmarks(request: Request,
                         user: User = Depends(get_current_user),
                         page: int = Query(1, ge=1),
                         size: int = Query(20, ge=1, le=100)):
    async with AsyncSessionLocal() as session:
        count_stmt = (select(func.count()).select_from(Bookmark)
                      .where(Bookmark.user_id == user.id))
        total = (await session.execute(count_stmt)).scalar_one()
        stmt = (select(NewsArticle).join(Bookmark,
                                         Bookmark.news_article_id == NewsArticle.id)
                .where(Bookmark.user_id == user.id)
                .options(*_LIST_EAGER)  # Batch 88
                .order_by(Bookmark.created_at.desc())
                .offset((page - 1) * size).limit(size))
        articles = (await session.execute(stmt)).scalars().all()
        counts = await _dedup_counts(session, articles)
        translations = await _arabic_translations(session, articles)
        items = [_map_article(a, counts.get(a.dedup_group_id or a.id, 1), True,
                              translations.get(a.id), include_content=False)  # Batch 88
                 for a in articles]
    return NewsArticleListResponse(items=items, total=total, page=page, size=size)


@router.get("", response_model=NewsArticleListResponse)
async def list_news(
    request: Request,
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=200),  # Batch 70: was 100 (B69 panels at 120 got 422)
    country_id: Optional[int] = None,
    country_code: Optional[str] = None,
    category_id: Optional[int] = None,
    source_id: Optional[int] = None,
    is_breaking: Optional[bool] = None,
    language: Optional[str] = None,
    q: Optional[str] = None,
    date_from: Optional[datetime] = None,
    date_to: Optional[datetime] = None,
    verification_status: Optional[str] = None,
    region_class: Optional[str] = None,
    threat_level: Optional[str] = None,
    min_threat_score: Optional[int] = Query(None, ge=0, le=100),
    has_geo: Optional[bool] = None,
    sort: str = Query("date_desc", pattern="^(date_desc|date_asc|threat_desc|importance_desc|fetched_desc)$"),
):
    if threat_level is not None and threat_level.upper() not in _VALID_THREAT_LEVELS:
        raise HTTPException(422, f"Unknown threat_level: {threat_level}")
    caller = await _optional_user(request)
    async with AsyncSessionLocal() as session:
        stmt = select(NewsArticle).options(*_LIST_EAGER).order_by(_order(sort))  # Batch 88
        count_stmt = select(func.count()).select_from(NewsArticle)
        if country_code:
            code = country_code.strip().upper()
            stmt = stmt.join(Country, NewsArticle.country_id == Country.id)
            count_stmt = count_stmt.join(Country, NewsArticle.country_id == Country.id)
            stmt = stmt.where(Country.code == code)
            count_stmt = count_stmt.where(Country.code == code)
        stmt, count_stmt = _apply_filters(
            stmt, count_stmt, country_id=country_id, category_id=category_id,
            source_id=source_id, is_breaking=is_breaking, language=language,
            q=q, date_from=date_from, date_to=date_to,
            verification_status=verification_status, region_class=region_class,
            threat_level_filter=threat_level, min_threat_score=min_threat_score,
            has_geo=has_geo)
        total = (await session.execute(count_stmt)).scalar_one()
        stmt = stmt.offset((page - 1) * size).limit(size)
        result = await session.execute(stmt)
        articles = result.scalars().all()
        counts = await _dedup_counts(session, articles)
        bookmarked = await _bookmarked_ids(
            session, caller.id if caller else None, articles)
        translations = await _arabic_translations(session, articles)
        items = [_map_article(a, counts.get(a.dedup_group_id or a.id, 1),
                              a.id in bookmarked, translations.get(a.id),
                              include_content=False)  # Batch 88
                 for a in articles]

    return NewsArticleListResponse(items=items, total=total, page=page, size=size)


@router.get("/{article_id}", response_model=NewsArticleDetailResponse)
async def get_news_detail(article_id: int, request: Request):
    caller = await _optional_user(request)
    async with AsyncSessionLocal() as session:
        article = (await session.execute(
            select(NewsArticle).options(*_EAGER).where(NewsArticle.id == article_id)
        )).scalar_one_or_none()
        if not article:
            raise HTTPException(404, "article not found")

        related_stmt = select(NewsArticle).options(*_EAGER).where(NewsArticle.id != article_id)
        if article.category_id is not None:
            related_stmt = related_stmt.where(NewsArticle.category_id == article.category_id)
        elif article.country_id is not None:
            related_stmt = related_stmt.where(NewsArticle.country_id == article.country_id)
        related_stmt = related_stmt.order_by(NewsArticle.published_at.desc().nulls_last()).limit(5)
        related = (await session.execute(related_stmt)).scalars().all()

        counts = await _dedup_counts(session, [article, *related])
        bookmarked = await _bookmarked_ids(
            session, caller.id if caller else None, [article])
        translations = await _arabic_translations(session, [article, *related])
        return NewsArticleDetailResponse(
            article=_map_article(article, counts.get(article.dedup_group_id or article.id, 1),
                                 article.id in bookmarked, translations.get(article.id)),
            related=[_map_article(a, counts.get(a.dedup_group_id or a.id, 1),
                                  translation_ar=translations.get(a.id))
                     for a in related],
        )


@router.post("/{article_id}/bookmark")
async def add_bookmark(article_id: int, request: Request,
                       user: User = Depends(get_current_user)):
    async with AsyncSessionLocal() as session:
        article = (await session.execute(select(NewsArticle).where(
            NewsArticle.id == article_id))).scalar_one_or_none()
        if not article:
            raise HTTPException(404, "article not found")
        existing = (await session.execute(select(Bookmark).where(
            Bookmark.user_id == user.id,
            Bookmark.news_article_id == article_id))).scalar_one_or_none()
        if existing is None:
            session.add(Bookmark(user_id=user.id, news_article_id=article_id))
            try:
                await session.flush()
            except IntegrityError:  # concurrent duplicate -> idempotent
                await session.rollback()
                return {"article_id": article_id, "bookmarked": True}
            await log_action(session, user_id=user.id, action="news.bookmarked",
                             resource_type="news_article", resource_id=article_id,
                             user_agent=request.headers.get("user-agent"))
            await session.commit()
    return {"article_id": article_id, "bookmarked": True}


@router.delete("/{article_id}/bookmark")
async def remove_bookmark(article_id: int, request: Request,
                          user: User = Depends(get_current_user)):
    async with AsyncSessionLocal() as session:
        existing = (await session.execute(select(Bookmark).where(
            Bookmark.user_id == user.id,
            Bookmark.news_article_id == article_id))).scalar_one_or_none()
        if existing is not None:
            await session.delete(existing)
            await log_action(session, user_id=user.id, action="news.bookmark_removed",
                             resource_type="news_article", resource_id=article_id,
                             user_agent=request.headers.get("user-agent"))
            await session.commit()
    return {"article_id": article_id, "bookmarked": False}


class VerificationUpdate(BaseModel):
    verification_status: Optional[str] = None
    manual_threat_score: Optional[int] = Field(None, ge=0, le=100)
    manual_threat_level: Optional[str] = None
    clear_manual_threat: bool = False


@router.patch("/{article_id}/verification", response_model=NewsArticleRead)
async def review_article(article_id: int, payload: VerificationUpdate,
                         request: Request,
                         user: User = Depends(require_permission("events:review"))):
    """Analyst review: verification status + optional manual threat
    override (Part 22 §10). Only verified|unverified|disputed are valid;
    the manual override always records reviewer + timestamp."""
    if payload.verification_status is not None and \
            payload.verification_status not in _VALID_VERIFICATION:
        raise HTTPException(422, "verification_status must be one of: "
                                 "verified, unverified, disputed")
    if payload.manual_threat_level is not None and \
            payload.manual_threat_level.upper() not in _VALID_THREAT_LEVELS:
        raise HTTPException(422, f"Unknown manual_threat_level: {payload.manual_threat_level}")
    if payload.verification_status is None and payload.manual_threat_score is None \
            and not payload.clear_manual_threat:
        raise HTTPException(422, "Nothing to update")

    async with AsyncSessionLocal() as session:
        article = (await session.execute(
            select(NewsArticle).options(*_EAGER).where(NewsArticle.id == article_id)
        )).scalar_one_or_none()
        if not article:
            raise HTTPException(404, "article not found")
        changes: dict = {}
        if payload.verification_status is not None:
            article.verification_status = payload.verification_status
            changes["verification_status"] = payload.verification_status
        if payload.clear_manual_threat:
            article.manual_threat_score = None
            article.manual_threat_level = None
            article.threat_reviewed_by = None
            article.threat_reviewed_at = None
            changes["manual_threat_cleared"] = True
        elif payload.manual_threat_score is not None:
            article.manual_threat_score = payload.manual_threat_score
            article.manual_threat_level = (
                payload.manual_threat_level.upper() if payload.manual_threat_level
                else threat_level(payload.manual_threat_score))
            article.threat_reviewed_by = user.id
            article.threat_reviewed_at = datetime.now(timezone.utc)
            changes["manual_threat_score"] = payload.manual_threat_score
            changes["manual_threat_level"] = article.manual_threat_level
        await log_action(session, user_id=user.id, action="news.verification_reviewed",
                         resource_type="news_article", resource_id=article_id,
                         details=changes,
                         user_agent=request.headers.get("user-agent"))
        await session.commit()
        await session.refresh(article)
        # Eager relationships survive refresh via _EAGER re-query:
        article = (await session.execute(
            select(NewsArticle).options(*_EAGER).where(NewsArticle.id == article_id)
        )).scalar_one()
        counts = await _dedup_counts(session, [article])
        translations = await _arabic_translations(session, [article])
        return _map_article(article, counts.get(article.dedup_group_id or article.id, 1),
                            translation_ar=translations.get(article.id))
