"""Social monitoring router: feed, detail, platform status, stats, jobs, one-off collect."""

from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Text, func, or_, select
from sqlalchemy.orm import selectinload

from app.api.deps import get_current_user, require_permission
from app.connectors import ConnectorConfig, ConnectorRegistry
from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.db.models import CollectionJob, Country, MediaAsset, NewsSource, SocialPost, User
from app.services.collector import collect_with_connector
from app.services.monitoring import SOCIAL_PLATFORMS

router = APIRouter(prefix="/social", tags=["social"],
                   dependencies=[Depends(require_permission("social:read"))])

SOCIAL_SOURCE_TYPES = {"x", "twitter", "reddit", "youtube", "telegram", "meta", "facebook", "instagram", "tiktok"}


class SocialPostRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    platform: str
    platform_id: str
    account_name: str
    account_id: Optional[str] = None
    post_text: Optional[str] = None
    url: str
    published_at: datetime
    created_at: Optional[datetime] = None
    language: Optional[str] = None
    engagement: Optional[dict] = None
    hashtags: Optional[list] = None
    media_urls: Optional[list] = None
    country_id: Optional[int] = None


class SocialListResponse(BaseModel):
    items: list[SocialPostRead]
    total: int
    page: int
    size: int


def _platform_status():
    return [
        {"platform": "x", "configured": bool(settings.x_bearer_token),
         "env_var": "X_BEARER_TOKEN", "methods": ["search_recent"],
         "permission_required": False,
         "notes": "Official X API v2 recent search; access depends on the account subscription tier."},
        {"platform": "reddit", "configured": bool(settings.reddit_client_id and settings.reddit_client_secret),
         "env_var": "REDDIT_CLIENT_ID/REDDIT_CLIENT_SECRET", "methods": ["subreddit_new", "search"],
         "permission_required": False,
         "notes": "Official Reddit OAuth2 (app-only) API."},
        {"platform": "youtube", "configured": bool(settings.youtube_api_key),
         "env_var": "YOUTUBE_API_KEY", "methods": ["search"],
         "permission_required": False,
         "notes": "YouTube Data API v3 search; metadata and thumbnails only, videos are never downloaded."},
        {"platform": "telegram", "configured": bool(settings.telegram_bot_token),
         "env_var": "TELEGRAM_BOT_TOKEN", "methods": ["bot_updates"],
         "permission_required": True,
         "notes": "Bot API getUpdates only returns chats where the bot is present (e.g. public channels with the bot added by an admin). Private channels are never accessed."},
        {"platform": "meta", "configured": bool(settings.meta_access_token),
         "env_var": "META_ACCESS_TOKEN", "methods": [],
         "permission_required": True,
         "notes": "Requires a registered Meta app, approved permissions, app review and business verification. No scraping is performed."},
        {"platform": "tiktok", "configured": bool(settings.tiktok_access_token),
         "env_var": "TIKTOK_ACCESS_TOKEN", "methods": [],
         "permission_required": True,
         "notes": "TikTok official APIs require TikTok approval/vetting and may be region-restricted. No scraping is performed."},
    ]


@router.get("/platforms")
async def list_platforms(health: bool = False):
    platforms = _platform_status()
    if health:
        for entry in platforms:
            cls = ConnectorRegistry.get(entry["platform"])
            entry["healthy"] = None
            if cls is not None and entry["configured"] and entry["platform"] not in ("meta", "tiktok"):
                connector = cls(ConnectorConfig(name=entry["platform"], type=entry["platform"]))
                try:
                    entry["healthy"] = bool(await connector.health_check())
                except Exception:
                    entry["healthy"] = False
    return {"platforms": platforms}


@router.get("/stats")
async def social_stats():
    now = datetime.now(timezone.utc)
    day_ago = now - timedelta(hours=24)
    async with AsyncSessionLocal() as session:
        total = (await session.execute(select(func.count()).select_from(SocialPost))).scalar_one()
        today = (await session.execute(select(func.count()).select_from(SocialPost).where(
            SocialPost.created_at >= day_ago))).scalar_one()
        by_platform = (await session.execute(
            select(SocialPost.platform, func.count(SocialPost.id)).group_by(SocialPost.platform)
            .order_by(func.count(SocialPost.id).desc()))).all()
        by_language = (await session.execute(
            select(SocialPost.language, func.count(SocialPost.id))
            .where(SocialPost.language.is_not(None)).group_by(SocialPost.language)
            .order_by(func.count(SocialPost.id).desc()).limit(15))).all()
        accounts = (await session.execute(
            select(func.count(func.distinct(SocialPost.account_name))))).scalar_one()
        latest = (await session.execute(select(func.max(SocialPost.published_at)))).scalar_one()
    return {
        "total_posts": total,
        "collected_24h": today,
        "distinct_accounts": accounts,
        "latest_published_at": latest,
        "by_platform": [{"platform": p, "count": n} for p, n in by_platform],
        "by_language": [{"language": lang, "count": n} for lang, n in by_language],
        "platforms": _platform_status(),
    }


@router.get("/jobs")
async def social_jobs(limit: int = Query(20, ge=1, le=100)):
    async with AsyncSessionLocal() as session:
        stmt = (
            select(CollectionJob, NewsSource.name, NewsSource.type)
            .outerjoin(NewsSource, CollectionJob.source_id == NewsSource.id)
            .where(or_(
                CollectionJob.monitoring_rule_id.is_not(None),
                NewsSource.type.in_(SOCIAL_SOURCE_TYPES),
            ))
            .where(or_(  # Batch 83: hide historical not-configured failure spam
                CollectionJob.error_message.is_(None),
                ~CollectionJob.error_message.ilike("%ConnectorNotConfiguredError%"),
            ))
            .order_by(CollectionJob.created_at.desc())
            .limit(limit)
        )
        rows = (await session.execute(stmt)).all()
    return {"jobs": [{
        "id": j.id, "source_id": j.source_id, "source_name": name, "source_type": stype,
        "monitoring_rule_id": j.monitoring_rule_id, "job_type": j.job_type,
        "status": j.status, "started_at": j.started_at, "finished_at": j.finished_at,
        "items_collected": j.items_collected, "error_message": j.error_message,
    } for j, name, stype in rows]}


@router.get("", response_model=SocialListResponse)
async def list_social(
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    platform: Optional[str] = None,
    q: Optional[str] = None,
    hashtag: Optional[str] = None,
    language: Optional[str] = None,
    account: Optional[str] = None,
    date_from: Optional[datetime] = None,
    date_to: Optional[datetime] = None,
    sort: str = Query("date_desc", pattern="^(date_desc|date_asc)$"),
):
    stmt = select(SocialPost)
    count_stmt = select(func.count()).select_from(SocialPost)
    conditions = []
    if platform:
        conditions.append(SocialPost.platform == platform)
    if language:
        conditions.append(SocialPost.language == language)
    if account:
        conditions.append(SocialPost.account_name.ilike(f"%{account}%"))
    if date_from is not None:
        conditions.append(SocialPost.published_at >= date_from)
    if date_to is not None:
        conditions.append(SocialPost.published_at <= date_to)
    if q:
        like = f"%{q}%"
        conditions.append(or_(SocialPost.post_text.ilike(like), SocialPost.account_name.ilike(like)))
    if hashtag:
        tag = hashtag.lstrip("#").lower()
        conditions.append(func.cast(SocialPost.hashtags, Text).ilike(f"%{tag}%"))
    for cond in conditions:
        stmt = stmt.where(cond)
        count_stmt = count_stmt.where(cond)
    order = (SocialPost.published_at.desc() if sort == "date_desc" else SocialPost.published_at.asc())
    stmt = stmt.order_by(order).offset((page - 1) * size).limit(size)
    async with AsyncSessionLocal() as session:
        total = (await session.execute(count_stmt)).scalar_one()
        items = (await session.execute(stmt)).scalars().all()
        return SocialListResponse(
            items=[SocialPostRead.model_validate(p) for p in items],
            total=total, page=page, size=size)


@router.get("/{post_id}")
async def get_social_detail(post_id: int):
    async with AsyncSessionLocal() as session:
        post = (await session.execute(select(SocialPost).where(
            SocialPost.id == post_id))).scalar_one_or_none()
        if not post:
            raise HTTPException(404, "social post not found")
        media = (await session.execute(select(MediaAsset).where(
            MediaAsset.social_post_id == post_id).order_by(MediaAsset.created_at))).scalars().all()
        same_account = (await session.execute(
            select(SocialPost).where(
                SocialPost.account_name == post.account_name, SocialPost.id != post_id)
            .order_by(SocialPost.published_at.desc()).limit(5))).scalars().all()
        country = None
        if post.country_id:
            c = (await session.execute(select(Country).where(
                Country.id == post.country_id))).scalar_one_or_none()
            if c:
                country = {"id": c.id, "code": c.code, "name_en": c.name_en, "name_ar": c.name_ar}
        return {
            "post": SocialPostRead.model_validate(post),
            "country": country,
            "media_assets": [{
                "id": m.id, "type": m.type, "url": m.url, "thumbnail_url": m.thumbnail_url,
                "platform": m.platform,
            } for m in media],
            "same_account_recent": [SocialPostRead.model_validate(p) for p in same_account],
        }


class SocialCollectRequest(BaseModel):
    platform: str = Field(..., description="x | reddit | youtube | telegram | meta | tiktok")
    query: Optional[str] = None
    subreddit: Optional[str] = None
    hashtags: list[str] = []
    channel_id: Optional[str] = None
    language: Optional[str] = None
    country: Optional[str] = None
    limit: int = Field(25, ge=1, le=100)


@router.post("/collect")
async def collect_social(payload: SocialCollectRequest, user: User = Depends(require_permission("collect:trigger"))):
    if payload.platform not in SOCIAL_PLATFORMS and payload.platform != "twitter":
        raise HTTPException(422, f"Unsupported platform '{payload.platform}'. "
                                 f"Supported: {SOCIAL_PLATFORMS}")
    cfg: dict = {}
    if payload.language:
        cfg["language"] = payload.language
    if payload.country:
        cfg["country"] = payload.country
    if payload.platform in ("x", "twitter"):
        parts = ([payload.query] if payload.query else []) + [f"#{h.lstrip('#')}" for h in payload.hashtags]
        cfg["query"] = " OR ".join(parts)
        cfg["max_results"] = payload.limit
    elif payload.platform == "reddit":
        if payload.subreddit:
            cfg["subreddit"] = payload.subreddit
        elif payload.query:
            cfg["query"] = payload.query
        cfg["limit"] = payload.limit
    elif payload.platform == "youtube":
        cfg["query"] = payload.query or ""
        if payload.channel_id:
            cfg["channel_id"] = payload.channel_id
        cfg["max_results"] = payload.limit
    elif payload.platform == "telegram":
        cfg["limit"] = payload.limit

    # Batch 82: credentialed platforms without keys return an honest
    # not_configured summary instead of a failed collection job
    # (no job row, no repeated error spam). Keyless source paths
    # (telegram_web / youtube_rss sources) are unaffected.
    _status = {e["platform"]: e["configured"] for e in _platform_status()}
    _need = {"x": "x", "twitter": "x", "reddit": "reddit", "youtube": "youtube",
             "telegram": "telegram", "meta": "meta", "tiktok": "tiktok"}.get(payload.platform)
    if _need and not _status.get(_need, False):
        return {"status": "not_configured", "platform": payload.platform,
                "inserted": 0, "skipped": 0, "media_inserted": 0,
                "error": ("منصة " + payload.platform + " تتطلب مفاتيح API رسمية غير مهيأة في الخادم حالياً "
                          "(تظهر configured=false أعلاه). قنوات تيليغرام/يوتيوب العامة تعمل كمصادر بلا مفتاح. "
                          "Platform '" + payload.platform + "' requires official API credentials "
                          "that are not configured on the server.")}
    cls = ConnectorRegistry.get(payload.platform)
    connector = cls(ConnectorConfig(name=payload.platform, type=payload.platform, config=cfg))
    return await collect_with_connector(
        connector, job_type="manual_social", actor_user_id=user.id, config=cfg)
