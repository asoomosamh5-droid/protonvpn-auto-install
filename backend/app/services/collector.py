"""Collect items from connectors and persist them (articles, social posts, media).

Deduplication is by canonical URL (unique columns). Every run writes a
CollectionJob row. Shared by source-based collection, monitoring rules and
one-off social collection.
"""

import asyncio  # Batch 91: was missing (B88 gather/Semaphore) — same silent crash as settings
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import select

from app.connectors import ConnectorConfig, ConnectorRegistry
from app.core.config import settings  # Batch 91: was missing — NameError killed scheduled collection since B88 (caught by tests now)
from app.core.database import AsyncSessionLocal
from app.core.logging import get_logger
from app.core.ws import news_hub
from app.db.models import (
    Camera,
    CameraSource,
    Category,
    CollectionJob,
    Country,
    MediaAsset,
    MonitoringRule,
    NewsArticle,
    NewsSource,
    SatelliteScene,
    SocialPost,
)
from app.services.audit import log_action
from app.services.media import persist_media_asset
from app.services.normalize import dedup_fingerprint, title_fingerprint
from app.services.threat import assess as assess_threat

logger = get_logger(__name__)


def build_connector(source: NewsSource):
    cls = ConnectorRegistry.get(source.type)
    if cls is None:
        raise ValueError(f"No connector registered for source type '{source.type}'. "
                         f"Available: {ConnectorRegistry.list_available()}")
    return cls(ConnectorConfig(
        name=source.name,
        type=source.type,
        enabled=source.is_active,
        config=source.config or {},
        credentials=None,
    ))


def build_platform_connector(platform: str, config: dict, name: str = ""):
    cls = ConnectorRegistry.get(platform)
    if cls is None:
        raise ValueError(f"No connector registered for platform '{platform}'. "
                         f"Available: {ConnectorRegistry.list_available()}")
    return cls(ConnectorConfig(
        name=name or platform,
        type=platform,
        enabled=True,
        config=config or {},
        credentials=None,
    ))


async def _resolve_country(session, code: str | None):
    if not code:
        return None
    return (await session.execute(select(Country).where(
        Country.code == code.upper()))).scalar_one_or_none()


async def _resolve_category(session, slug: str | None):
    if not slug:
        return None
    return (await session.execute(select(Category).where(
        Category.slug == slug))).scalar_one_or_none()


async def _persist_article(session, source: NewsSource, item: dict) -> tuple[bool, int, Optional[int]]:
    """Returns (inserted, media_inserted).

    Part 22: dedup by canonical URL first (refresh last_checked), then by
    combined/title fingerprint into a same-story group (originals kept,
    group id = first article id). Honest timestamps: missing source
    dates stay NULL; first_seen/fetched are ingestion times.
    """
    now = datetime.now(timezone.utc)
    existing = (await session.execute(select(NewsArticle).where(
        NewsArticle.url == item["url"]))).scalar_one_or_none()
    if existing:
        existing.last_checked_at = now
        upd = item.get("source_updated_at")
        if upd and (existing.source_updated_at is None or upd > existing.source_updated_at):
            existing.source_updated_at = upd
        return False, 0, None
    fp = dedup_fingerprint(item["url"], item.get("title"))
    tfp = title_fingerprint(item.get("title"))
    group_id = None
    corroboration = 1
    twin = (await session.execute(
        select(NewsArticle.id, NewsArticle.dedup_group_id).where(
            (NewsArticle.dedup_fingerprint == fp)
            | (NewsArticle.title_fingerprint == tfp))
        .order_by(NewsArticle.id).limit(1))).first()
    if twin:
        group_id = twin[1] or twin[0]
        corroboration = 1 + (await session.execute(
            select(NewsArticle.id).where(
                NewsArticle.dedup_group_id == group_id))).scalars().all().__len__()
    country = await _resolve_country(session, item.get("country_code"))
    if country is None and source.country_id:  # Batch 88: source-country fallback (seeds now tag Yemen/region sources)
        country = (await session.execute(select(Country).where(
            Country.id == source.country_id))).scalar_one_or_none()
    category = await _resolve_category(session, item.get("category_slug"))
    article = NewsArticle(
        source_id=source.id,
        country_id=country.id if country else source.country_id,
        category_id=category.id if category else None,
        title=item["title"],
        summary=item.get("summary"),
        content=item.get("content"),
        url=item["url"],
        language=item.get("language"),
        author=item.get("author"),
        published_at=item.get("published_at"),
        published_at_source=item.get("published_at_source"),
        source_updated_at=item.get("source_updated_at"),
        first_seen_at=now,
        fetched_at=now,
        last_checked_at=now,
        dedup_fingerprint=fp,
        title_fingerprint=tfp,
        dedup_group_id=group_id,
        is_breaking=bool(item.get("is_breaking")),
        verification_status="unverified",
        is_processed=False,
        article_metadata={"raw": item.get("raw")},
    )
    session.add(article)
    await session.flush()
    if group_id is None:
        article.dedup_group_id = article.id
    # Part 22 §10 deterministic assessment (stored with full factors).
    result = assess_threat(
        title=article.title, summary=article.summary, content=article.content,
        category_slug=item.get("category_slug"),
        category_name=category.name if category else None,
        country_code=country.code if country else None,
        country_region=country.region if country else None,
        is_breaking=article.is_breaking,
        verification_status=article.verification_status,
        source_trust_tier=(source.config or {}).get("trust_tier") if source.config else None,
        corroboration=corroboration,
    )
    article.threat_score = result["threat_score"]
    article.threat_level = result["threat_level"]
    article.importance_score = result["importance_score"]
    article.region_class = result["region_class"]
    article.threat_factors = result["factors"]
    # Batch 5: localize at ingest so the live map shows each story at its
    # real city immediately (deterministic gazetteer match; provenance in
    # article_metadata["geo"]). Geo must never fail ingestion.
    try:
        from app.services.geo import apply_geo_to_article
        await apply_geo_to_article(session, article, [])
    except Exception as exc:  # noqa: BLE001 - logged, ingestion continues
        logger.warning("geo normalization skipped for article %s: %s", article.id, exc)
    media_inserted = 0
    for m in item.get("media") or []:
        if isinstance(m, dict):
            asset = await persist_media_asset(
                session, url=m.get("url"), mime_hint=m.get("mime_type"),
                platform=source.type, source_id=source.id,
                news_article_id=article.id, caption=item["title"][:500],
                metadata={"origin": "article_media"})
        else:
            asset = await persist_media_asset(
                session, url=m, platform=source.type, source_id=source.id,
                news_article_id=article.id, caption=item["title"][:500],
                metadata={"origin": "article_media"})
        if asset:
            media_inserted += 1
    return True, media_inserted, article.id


async def _persist_camera_item(session, camera_data: dict, source: NewsSource) -> bool:
    """Persist a single camera record from JSON source data."""

    # Required: source_id for linking to camera source
    provider_camera_id = camera_data.get("provider_camera_id") or camera_data.get("camera_id") or ""
    name = camera_data.get("name") or camera_data.get("title") or str(provider_camera_id)

    # Map country code
    country_code = camera_data.get("country_code")
    country = await _resolve_country(session, country_code) if country_code else None

    # Resolve (or create) the linked CameraSource row. Camera.source_id is a
    # FK to camera_sources.id, NOT news_sources.id — get-or-create by name.
    cam_source = (await session.execute(
        select(CameraSource).where(CameraSource.name == source.name)
    )).scalar_one_or_none()
    if cam_source is None:
        cam_source = CameraSource(
            name=source.name,
            provider="json",
            base_url=source.url,
            config=source.config,
            is_enabled=True,
        )
        session.add(cam_source)
        await session.flush()

    # Check if camera already exists
    exists = (await session.execute(select(Camera).where(
        Camera.source_id == cam_source.id,
        Camera.provider_camera_id == provider_camera_id
    ))).scalar_one_or_none()

    if exists:
        # Update last_seen_at
        now = datetime.now(timezone.utc)
        exists.last_seen_at = now
        exists.last_checked_at = now
        if camera_data.get("verification_status"):
            exists.verification_status = camera_data["verification_status"]
        if camera_data.get("status"):
            exists.status = camera_data["status"]
        return False  # skipped (updated)

    # Camera might already exist in DB from a different source - check if provider_camera_id exists
    # If we already have a CameraSource with similar name, we could reuse it.

    camera = Camera(
        source_id=cam_source.id,
        provider_camera_id=str(provider_camera_id),
        name=name,
        description=camera_data.get("description"),
        source_url=camera_data.get("source_url"),
        metadata_url=camera_data.get("metadata_url") or source.url,
        content_type=camera_data.get("content_type") or "metadata_only",
        camera_type=camera_data.get("camera_type") or "traffic",
        latitude=camera_data.get("latitude"),
        longitude=camera_data.get("longitude"),
        location_name=camera_data.get("location_name"),
        country_code=country_code,
        region=camera_data.get("region"),
        status=camera_data.get("status") or "unverified",
        verification_status=camera_data.get("verification_status"),
        last_checked_at=datetime.now(timezone.utc),
        last_seen_at=datetime.now(timezone.utc),
        is_enabled=True,
        cam_metadata={
            "source_name": source.name,
            "source_endpoint": source.url or "",
            "fetched_at": datetime.now(timezone.utc).isoformat(),
            "original_record_id": provider_camera_id,
        }
    )
    session.add(camera)
    return True


async def _persist_satellite_item(session, satellite_data: dict, source: NewsSource) -> bool:
    """Persist a single satellite scene record from JSON source data."""

    scene_id = satellite_data.get("provider_scene_id") or satellite_data.get("scene_id") or satellite_data.get("id") or ""
    provider_id = satellite_data.get("provider_id") or source.name

    # Check if scene already exists
    exists = (await session.execute(select(SatelliteScene).where(
        SatelliteScene.provider_id == provider_id,
        SatelliteScene.provider_scene_id == scene_id
    ))).scalar_one_or_none()

    if exists:
        # Update status
        now = datetime.now(timezone.utc)
        exists.source_status = satellite_data.get("source_status")
        exists.availability_status = satellite_data.get("availability_status")
        exists.last_checked_at = now
        if satellite_data.get("cloud_cover_percentage"):
            exists.cloud_cover_percentage = satellite_data["cloud_cover_percentage"]
        return False  # skipped (updated)

    # Try to find or create a camera source for metadata
    satellite = SatelliteScene(
        provider_id=provider_id,
        provider_scene_id=str(scene_id),
        product_id=satellite_data.get("product_id"),
        collection_id=satellite_data.get("collection_id"),
        satellite_name=satellite_data.get("satellite_name"),
        sensor_name=satellite_data.get("sensor_name"),
        product_type=satellite_data.get("product_type"),
        source_url=satellite_data.get("source_url"),
        metadata_url=satellite_data.get("metadata_url") or source.url or "",
        bounding_box=satellite_data.get("bounding_box"),
        geometry=satellite_data.get("geometry"),
        coordinate_reference_system=satellite_data.get("coordinate_reference_system"),
        spatial_resolution_meters=satellite_data.get("spatial_resolution_meters"),
        acquisition_time=satellite_data.get("acquisition_time"),
        published_time=satellite_data.get("published_time"),
        cloud_cover_percentage=satellite_data.get("cloud_cover_percentage"),
        availability_status=satellite_data.get("availability_status"),
        acquisition_type=satellite_data.get("acquisition_type"),
        acquisition_evidence=satellite_data.get("acquisition_evidence"),
        verification_status=satellite_data.get("verification_status"),
        last_checked_at=datetime.now(timezone.utc),
        source_status=satellite_data.get("source_status"),
        extra={
            "source_name": source.name,
            "source_endpoint": source.url or "",
            "fetched_at": datetime.now(timezone.utc).isoformat(),
            "original_record_id": scene_id,
        }
    )
    session.add(satellite)
    return True


async def _persist_social(session, item: dict, default_country_id: int | None = None) -> tuple[bool, int]:
    """Persist one social_post item (dedup by URL) + its media assets.

    This body was orphaned after _persist_satellite_item's `return True`
    (unreachable code referencing `item`), leaving four call sites with a
    NameError/ImportError — persist_social_items, collect_with_connector,
    and json_ingest. Restored as its own function.
    """
    exists = (await session.execute(select(SocialPost.id).where(
        SocialPost.url == item["url"]))).scalar_one_or_none()
    if exists:
        return False, 0
    country = await _resolve_country(session, item.get("country_code"))
    now = datetime.now(timezone.utc)
    post = SocialPost(
        platform=item["platform"],
        platform_id=item["platform_id"],
        account_name=item["account_name"],
        account_id=item.get("account_id"),
        post_text=item.get("post_text"),
        url=item["url"],
        published_at=item.get("published_at"),
        published_at_source=item.get("published_at_source"),
        first_seen_at=now,
        fetched_at=now,
        language=item.get("language"),
        country_id=country.id if country else default_country_id,
        engagement=item.get("engagement") or {},
        hashtags=item.get("hashtags") or [],
        media_urls=item.get("media_urls") or [],
    )
    session.add(post)
    await session.flush()
    media_inserted = 0
    platform = item["platform"]
    if platform == "youtube":
        # The watch page is the video asset; the API thumbnail is its preview.
        asset = await persist_media_asset(
            session, url=item["url"], type_hint="video",
            thumbnail_url=(item.get("media_urls") or [None])[0],
            platform=platform, social_post_id=post.id,
            caption=(item.get("post_text") or "")[:500] or None,
            metadata={"origin": "youtube_video", "account_id": item.get("account_id")})
        if asset:
            media_inserted += 1
    else:
        for media_url in item.get("media_urls") or []:
            asset = await persist_media_asset(
                session, url=media_url, platform=platform,
                social_post_id=post.id,
                caption=(item.get("post_text") or "")[:500] or None,
                metadata={"origin": "social_media"})
            if asset:
                media_inserted += 1
    return True, media_inserted


async def persist_social_items(session, items: list[dict], default_country_id: int | None = None) -> tuple[int, int, int]:
    inserted = skipped = media_inserted = 0
    for item in items:
        if item.get("kind") != "social":
            continue
        ok, media_n = await _persist_social(session, item, default_country_id)
        if ok:
            inserted += 1
            media_inserted += media_n
        else:
            skipped += 1
    return inserted, skipped, media_inserted


async def collect_with_connector(
    connector,
    *,
    source: NewsSource | None = None,
    rule: MonitoringRule | None = None,
    job_type: str = "manual",
    actor_user_id: int | None = None,
    config: dict | None = None,
) -> dict:
    """Run one collection cycle for any connector; never raises."""
    summary: dict = {
        "status": "failed", "inserted": 0, "skipped": 0, "media_inserted": 0, "error": None,
    }
    if source is not None:
        summary["source_id"] = source.id
    if rule is not None:
        summary["monitoring_rule_id"] = rule.id
    summary["platform"] = connector.config.type

    async with AsyncSessionLocal() as session:
        job = CollectionJob(
            source_id=source.id if source else None,
            monitoring_rule_id=rule.id if rule else None,
            job_type=job_type,
            status="running",
            started_at=datetime.now(timezone.utc),
            config=config or (source.config if source else {}) or {},
        )
        session.add(job)
        await session.commit()
        await session.refresh(job)
        job_id = job.id
        summary["job_id"] = job_id

        try:
            items = await connector.collect()
            logger.info("collect fetched platform=%s items=%s", connector.config.type, len(items))
            inserted = skipped = media_inserted = 0
            inserted_article_ids: list[int] = []
            camera_count = satellite_count = 0
            for item in items:
                if item["kind"] == "article":
                    if source is None:
                        skipped += 1
                        continue
                    ok, media_n, new_id = await _persist_article(session, source, item)
                    if ok:
                        inserted += 1
                        media_inserted += media_n
                        if new_id:
                            inserted_article_ids.append(new_id)
                    else:
                        skipped += 1
                elif item["kind"] == "camera":
                    if source is None:
                        skipped += 1
                        continue
                    ok = await _persist_camera_item(session, item, source)
                    if ok:
                        inserted += 1
                        camera_count += 1
                        media_inserted += 1  # cam_metadata counts
                    else:
                        skipped += 1
                elif item["kind"] == "satellite":
                    if source is None:
                        skipped += 1
                        continue
                    ok = await _persist_satellite_item(session, item, source)
                    if ok:
                        inserted += 1
                        satellite_count += 1
                        media_inserted += 1  # cam_metadata counts
                    else:
                        skipped += 1
                else:
                    # article, social_post, etc.
                    ok, media_n = await _persist_social(
                        session, item, source.country_id if source else None)
                    if ok:
                        inserted += 1
                        media_inserted += media_n
                    else:
                        skipped += 1

            # Source health update
            if source is not None:
                src = (await session.execute(select(NewsSource).where(
                    NewsSource.id == source.id))).scalar_one()
                src.last_sync_at = datetime.now(timezone.utc)
                src.sync_status = "ok"
                src.error_count = 0
                src.last_success_at = src.last_sync_at
                src.last_checked_at = src.last_sync_at
                src.consecutive_failures = 0
                src.last_error = None
            job.status = "completed"
            job.finished_at = datetime.now(timezone.utc)
            job.items_collected = inserted
            # Camera/satellite counts stored in job config (no schema change)
            job.config_camera_sat_counts = {"camera": camera_count, "satellite": satellite_count}
            if actor_user_id:
                await log_action(session, user_id=actor_user_id, action=f"collection.{job_type}",
                                 resource_type="collection_job", resource_id=job.id,
                                 details={"inserted": inserted, "skipped": skipped,
                                          "media_inserted": media_inserted,
                                          "camera_count": camera_count,
                                          "satellite_count": satellite_count,
                                          "platform": connector.config.type})
            await session.commit()
            # Batch 5: auto-translate newly inserted non-Arabic articles
            # into Arabic (provider-guarded inside the helper; never
            # blocks or fails collection).
            if inserted_article_ids:
                try:
                    from app.ai.jobs import enqueue_auto_translation
                    async with AsyncSessionLocal() as job_session:
                        enqueued = 0
                        for aid in inserted_article_ids:
                            art = (await job_session.execute(
                                select(NewsArticle).where(NewsArticle.id == aid))).scalar_one_or_none()
                            if art and await enqueue_auto_translation(job_session, art):
                                enqueued += 1
                        await job_session.commit()
                    if enqueued:
                        logger.info("auto-translation enqueued for %s articles (job %s)", enqueued, job_id)
                except Exception as exc:  # noqa: BLE001
                    logger.warning("auto-translation enqueue skipped (job %s): %s", job_id, exc)
            summary.update(status="completed", inserted=inserted, skipped=skipped,
                           media_inserted=media_inserted)
            logger.info("collect ok platform=%s inserted=%s skipped=%s media=%s camera=%s satellite=%s",
                        connector.config.type, inserted, skipped, media_inserted,
                        camera_count, satellite_count)
            await news_hub.broadcast({
                "type": "collection_completed", "job_id": job_id,
                "source_id": source.id if source else None,
                "monitoring_rule_id": rule.id if rule else None,
                "platform": connector.config.type,
                "inserted": inserted, "skipped": skipped, "media_inserted": media_inserted,
                "camera_count": camera_count, "satellite_count": satellite_count,
            })
        except Exception as exc:
            await session.rollback()
            job = (await session.execute(select(CollectionJob).where(
                CollectionJob.id == job_id))).scalar_one()
            job.status = "failed"
            job.finished_at = datetime.now(timezone.utc)
            job.error_message = f"{type(exc).__name__}: {exc}"[:2000]
            if source is not None:
                src = (await session.execute(select(NewsSource).where(
                    NewsSource.id == source.id))).scalar_one()
                src.sync_status = "error"
                src.error_count = (src.error_count or 0) + 1
                src.last_sync_at = datetime.now(timezone.utc)
                # Part 22 §4/§6 source health (error text kept for status
                # derivation: auth-required vs rate-limited vs failed).
                src.last_checked_at = src.last_sync_at
                src.last_error = job.error_message
                src.consecutive_failures = (src.consecutive_failures or 0) + 1
                if _auto_disable_reached(src.consecutive_failures, settings.auto_disable_after_failures):
                    src.is_active = False  # Batch 89: stop burning slots on a dead feed
                    logger.warning("source auto-disabled after %s consecutive failures: %s",
                                   src.consecutive_failures, src.name)
            if actor_user_id:
                await log_action(session, user_id=actor_user_id, action=f"collection.{job_type}.failed",
                                 resource_type="collection_job", resource_id=job.id,
                                 details={"error": job.error_message})
            await session.commit()
            summary.update(status="failed", error=job.error_message)
            logger.warning("collect failed platform=%s: %s", connector.config.type, exc)
            await news_hub.broadcast({
                "type": "collection_failed", "job_id": job_id,
                "source_id": source.id if source else None,
                "monitoring_rule_id": rule.id if rule else None,
                "platform": connector.config.type, "error": job.error_message,
            })
    return summary


async def collect_source(source_id: int, job_type: str = "manual",
                         actor_user_id: int | None = None) -> dict:
    """Run one collection cycle for a NewsSource. Returns a summary; never raises."""
    async with AsyncSessionLocal() as session:
        source = (await session.execute(select(NewsSource).where(
            NewsSource.id == source_id))).scalar_one_or_none()
        if source is None:
            return {"source_id": source_id, "status": "failed", "inserted": 0,
                    "skipped": 0, "media_inserted": 0, "error": "source not found"}
        # Detach a plain copy of fields needed after session close.
        source_id_val, source_type = source.id, source.type
        source_name, source_config = source.name, source.config or {}
        source_country = source.country_id
        is_active = source.is_active
    fake = NewsSource(id=source_id_val, name=source_name, type=source_type,
                     url="", config=source_config, country_id=source_country,
                     is_active=is_active)
    # collect_with_connector reloads/updates the real source row by id on commit paths.
    connector = build_connector(fake)
    return await collect_with_connector(connector, source=fake, job_type=job_type,
                                        actor_user_id=actor_user_id)


def _auto_disable_reached(consecutive_failures, threshold) -> bool:
    """Batch 89: runaway-failure guard (pure, unit-tested)."""
    try:
        return int(consecutive_failures or 0) >= int(threshold)
    except (TypeError, ValueError):
        return False


# Batch 91: countries whose news must arrive within ~a minute.
PRIORITY_COUNTRY_CODES = {"YE", "SA", "IR", "AE", "QA", "KW", "BH", "OM",
                          "IQ", "SY", "LB", "PS", "EG", "JO"}


def _effective_interval(base_interval, consecutive_failures, *, cap, default, priority_cap=None) -> int:
    """Batch 88: healthy sources refresh at most every `cap` seconds
    regardless of a stored 900s/1800s seed interval; repeatedly failing
    sources back off ×2/×4/×8 (to 1800s) so dead feeds stop burning the
    cycle. Batch 91: priority (regional) sources use `priority_cap`
    instead of `cap`. Pure function — unit-tested in test_batch88/91."""
    eff_cap = int(priority_cap) if priority_cap else int(cap)
    eff = min(int(base_interval) if base_interval else int(default), eff_cap)
    fails = int(consecutive_failures or 0)
    if fails >= 3:
        eff = min(eff * (2 ** min(fails - 2, 3)), 1800)
    return eff


async def collect_all_active() -> list[dict]:
    """Scheduled collection honoring per-source intervals when set
    (Part 22 §6: sources.collect_interval_seconds overrides the global
    scheduler cadence for that source only).

    Batch 88: due sources now collect CONCURRENTLY (bounded semaphore)
    instead of strictly sequentially — previously one tick walked every
    due source one-by-one (dead feeds burning 30s timeouts in series)
    and the scheduler then slept a full interval, so fresh news took
    25-45 minutes to appear."""
    now = datetime.now(timezone.utc)
    async with AsyncSessionLocal() as session:
        rows = (await session.execute(select(
            NewsSource.id, NewsSource.last_success_at, NewsSource.last_sync_at,
            NewsSource.collect_interval_seconds, NewsSource.consecutive_failures,
            NewsSource.country_id).where(  # Batch 91: country_id for priority cadence
            NewsSource.is_active.is_(True)))).all()
        _codes = {cid: code for cid, code in (await session.execute(
            select(Country.id, Country.code))).all()}  # Batch 91
    ids = []
    for sid, last_success, last_sync, interval, failures, country_id in rows:
        eff = _effective_interval(
            interval, failures,
            cap=settings.collect_max_interval_seconds,
            default=settings.collect_interval_seconds,
            priority_cap=(settings.collect_priority_interval_seconds
                          if _codes.get(country_id) in PRIORITY_COUNTRY_CODES else None))  # Batch 91
        last = last_success or last_sync
        if last and (now - last).total_seconds() < eff:
            continue
        ids.append(sid)
    if not ids:
        return []
    sem = asyncio.Semaphore(max(1, int(settings.collector_concurrency)))

    async def _one(sid):
        async with sem:
            try:
                return await collect_source(sid, job_type="scheduled")
            except Exception as exc:  # collect_source should not raise; belt & braces
                return {"source_id": sid, "status": "failed", "inserted": 0,
                        "skipped": 0, "media_inserted": 0,
                        "error": f"{type(exc).__name__}: {exc}"}

    return list(await asyncio.gather(*[_one(sid) for sid in ids]))
