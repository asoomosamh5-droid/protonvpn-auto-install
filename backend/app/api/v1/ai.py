"""AI router: provider status, stats, jobs, processing endpoints, chat, search.

Processing endpoints only ENQUEUE background jobs (no heavy inference in
request handlers). Status exposes provider/model/health only — never keys.
"""

import asyncio
from datetime import datetime, timezone  # Batch 85: +timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, or_, select
from sqlalchemy import text as sql_text

from app.ai.chat import chat as rag_chat, detect_intent, retrieve_evidence  # Batch 85: +detect_intent
from app.ai.jobs import JOB_TYPES, enqueue_ai_job
from app.ai.providers import KeylessMTProvider, ProviderNotConfiguredError, get_provider, get_providers  # Batch 81
from app.api.deps import get_current_user, require_permission
from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.db.models import (AIJob, ArticleSummary, ArticleTranslation, Camera,
                           Claim, Country, Entity, Event, EventSource, Location,
                           NewsArticle, NewsEntity, SatelliteScene, SocialEntity,
                           SocialPost, User)
from app.services.audit import log_action

router = APIRouter(prefix="/ai", tags=["ai"],
                   dependencies=[Depends(require_permission("ai:read"))])


# ---------------- status & stats ----------------

@router.get("/status")
async def ai_status(health: bool = False):
    providers = []
    active = get_provider()
    for p in get_providers():
        entry = {
            "name": p.name, "configured": p.configured, "model": p.model,
            "active": bool(active and active.name == p.name),
            "healthy": None,
        }
        if health and p.configured:
            try:
                entry["healthy"] = bool(await p.health_check())
            except Exception:
                entry["healthy"] = False
        providers.append(entry)

    # Batch 81: on the free tier the ACTIVE translation provider is the
    # keyless MT — report it honestly instead of "NOT CONFIGURED".
    active_name = active.name if active else None
    if active_name is None and settings.auto_translate_keyless:
        keyless = KeylessMTProvider()
        keyless_entry = {"name": keyless.name, "configured": True, "model": keyless.model,
                         "active": True, "healthy": None}
        if health:
            try:
                keyless_entry["healthy"] = bool(await keyless.health_check())
            except Exception:
                keyless_entry["healthy"] = False
        providers.append(keyless_entry)
        active_name = keyless.name

    semantic_available = False
    semantic_reason = "pgvector extension is not installed in this PostgreSQL database"
    async with AsyncSessionLocal() as session:
        try:
            rows = (await session.execute(sql_text(
                "select name from pg_extension where name='vector'"))).fetchall()
            if rows:
                semantic_available = True
                semantic_reason = "pgvector available"
        except Exception:
            pass

    return {
        "selection": settings.ai_provider,
        "active_provider": active_name,  # Batch 81
        "active_model": active.model if active else ("mymemory+google-gtx" if active_name == "keyless-mt" else None),  # Batch 81
        "configured": active_name is not None,  # Batch 81
        "status": "configured" if active_name else "NOT CONFIGURED",  # Batch 81
        "providers": providers,
        "timeout_seconds": settings.ai_timeout_seconds,
        "max_tokens": settings.ai_max_tokens,
        "job_batch_size": settings.ai_job_batch_size,
        "worker_concurrency": settings.ai_worker_concurrency,
        "max_attempts": settings.ai_max_attempts,
        "semantic_search": {"available": semantic_available, "reason": semantic_reason,
                            "mode": "vector" if semantic_available else "keyword-entity"},
    }


@router.get("/stats")
async def ai_stats():
    async with AsyncSessionLocal() as session:
        total_entities = (await session.execute(select(func.count()).select_from(Entity))).scalar_one()
        by_type = (await session.execute(select(Entity.entity_type, func.count(Entity.id))
                                         .group_by(Entity.entity_type)
                                         .order_by(func.count(Entity.id).desc()))).all()
        total_events = (await session.execute(select(func.count()).select_from(Event))).scalar_one()
        active_events = (await session.execute(select(func.count()).select_from(Event).where(
            Event.event_status == "detected"))).scalar_one()
        processed_articles = (await session.execute(select(func.count(func.distinct(NewsEntity.news_article_id))))).scalar_one()
        processed_posts = (await session.execute(select(func.count(func.distinct(SocialEntity.social_post_id))))).scalar_one()
        summaries = (await session.execute(select(func.count()).select_from(ArticleSummary))).scalar_one()
        translations = (await session.execute(select(func.count()).select_from(ArticleTranslation))).scalar_one()
        claims = (await session.execute(select(func.count()).select_from(Claim))).scalar_one()
        claims_by_status = (await session.execute(select(Claim.status, func.count(Claim.id))
                                                  .group_by(Claim.status))).all()
        pending = (await session.execute(select(func.count()).select_from(AIJob).where(
            AIJob.status == "pending"))).scalar_one()
        running = (await session.execute(select(func.count()).select_from(AIJob).where(
            AIJob.status == "running"))).scalar_one()
        failed = (await session.execute(select(func.count()).select_from(AIJob).where(
            AIJob.status == "failed"))).scalar_one()
        completed = (await session.execute(select(func.count()).select_from(AIJob).where(
            AIJob.status == "completed"))).scalar_one()
        recent_jobs = (await session.execute(select(AIJob).order_by(AIJob.created_at.desc()).limit(10))).scalars().all()
    return {
        "entities_total": total_entities,
        "entities_by_type": [{"type": t, "count": n} for t, n in by_type],
        "events_total": total_events,
        "events_active": active_events,
        "articles_processed": processed_articles,
        "social_posts_processed": processed_posts,
        "articles_total": (await _article_total()),
        "summaries_total": summaries,
        "translations_total": translations,
        "claims_total": claims,
        "claims_by_status": {s: n for s, n in claims_by_status},
        "ai_jobs": {"pending": pending, "running": running, "failed": failed, "completed": completed},
        "recent_jobs": [_job_brief(j) for j in recent_jobs],
    }


async def _article_total() -> int:
    async with AsyncSessionLocal() as session:
        return (await session.execute(select(func.count()).select_from(NewsArticle))).scalar_one()


def _job_brief(j: AIJob) -> dict:
    return {
        "id": j.id, "job_type": j.job_type, "status": j.status,
        "news_article_id": j.news_article_id, "social_post_id": j.social_post_id,
        "target_language": j.target_language, "provider": j.provider, "model": j.model,
        "attempts": j.attempts, "error_message": j.error_message,
        "created_at": j.created_at, "started_at": j.started_at, "finished_at": j.finished_at,
    }


@router.get("/jobs")
async def list_ai_jobs(limit: int = Query(25, ge=1, le=100),
                       status_filter: Optional[str] = Query(None, alias="status"),
                       user: User = Depends(get_current_user)):
    stmt = select(AIJob)
    if status_filter:
        stmt = stmt.where(AIJob.status == status_filter)
    async with AsyncSessionLocal() as session:
        jobs = (await session.execute(stmt.order_by(AIJob.created_at.desc()).limit(limit))).scalars().all()
        return {"jobs": [_job_brief(j) for j in jobs]}


# ---------------- enqueue processing ----------------

class ProcessRequest(BaseModel):
    job_type: str = Field(..., description="entity_extraction | entity_resolution | event_clustering | summarization | translation | claim_extraction | full_analysis")
    article_id: Optional[int] = None
    social_post_id: Optional[int] = None
    target_language: Optional[str] = Field(None, pattern="^[a-z]{2}$")
    limit: Optional[int] = Field(None, ge=1, le=100, description="batch hint (server batch size applies)")


@router.post("/process", status_code=202)
async def enqueue_processing(payload: ProcessRequest, request: Request,
                             user: User = Depends(require_permission("ai:use"))):
    if payload.job_type not in JOB_TYPES:
        raise HTTPException(422, f"Unknown job_type '{payload.job_type}'. Supported: {sorted(JOB_TYPES)}")
    if payload.job_type == "translation" and not payload.target_language:
        raise HTTPException(422, "translation requires target_language")

    async with AsyncSessionLocal() as session:
        if payload.article_id is not None:
            exists = (await session.execute(select(NewsArticle.id).where(
                NewsArticle.id == payload.article_id))).scalar_one_or_none()
            if exists is None:
                raise HTTPException(404, "article not found")
        if payload.social_post_id is not None:
            exists = (await session.execute(select(SocialPost.id).where(
                SocialPost.id == payload.social_post_id))).scalar_one_or_none()
            if exists is None:
                raise HTTPException(404, "social post not found")
        job, created = await enqueue_ai_job(
            session, payload.job_type, news_article_id=payload.article_id,
            social_post_id=payload.social_post_id, target_language=payload.target_language,
            requested_by=user.id)
        await session.commit()
        await session.refresh(job)
        brief = _job_brief(job)
    # Wake the worker immediately (background task, not in the request path).
    try:
        from app.ai.jobs import process_pending_ai_jobs
        asyncio.get_running_loop().create_task(process_pending_ai_jobs(max_jobs=1))
    except RuntimeError:
        pass
    return {**brief, "created": created,
            "note": "queued" if created else "an identical job is already pending or running"}


async def _enqueue_for_article(article_id: int, job_type: str, user: User,
                               target_language: Optional[str] = None) -> dict:
    async with AsyncSessionLocal() as session:
        exists = (await session.execute(select(NewsArticle.id).where(
            NewsArticle.id == article_id))).scalar_one_or_none()
        if exists is None:
            raise HTTPException(404, "article not found")
        job, created = await enqueue_ai_job(session, job_type, news_article_id=article_id,
                                            target_language=target_language, requested_by=user.id)
        await session.commit()
        await session.refresh(job)
        brief = _job_brief(job)
    try:
        from app.ai.jobs import process_pending_ai_jobs
        asyncio.get_running_loop().create_task(process_pending_ai_jobs(max_jobs=1))
    except RuntimeError:
        pass
    return {**brief, "created": created}


@router.post("/summarize/{article_id}", status_code=202)
async def summarize(article_id: int, user: User = Depends(require_permission("ai:use"))):
    return await _enqueue_for_article(article_id, "summarization", user)


class TranslateRequest(BaseModel):
    target_language: str = Field(..., pattern="^[a-z]{2}$")


@router.post("/translate/{article_id}", status_code=202)
async def translate(article_id: int, payload: TranslateRequest, user: User = Depends(require_permission("ai:use"))):
    async with AsyncSessionLocal() as session:
        article = (await session.execute(select(NewsArticle).where(
            NewsArticle.id == article_id))).scalar_one_or_none()
        if not article:
            raise HTTPException(404, "article not found")
        if (article.language or "ar") == payload.target_language:
            raise HTTPException(422, "target_language equals the article language")
    return await _enqueue_for_article(article_id, "translation", user,
                                      target_language=payload.target_language)


@router.get("/translation/{article_id}")
async def get_translation(
    article_id: int,
    target_language: str = Query(..., pattern="^[a-z]{2}$"),
):
    async with AsyncSessionLocal() as session:
        article = (await session.execute(select(NewsArticle).where(
            NewsArticle.id == article_id))).scalar_one_or_none()
        if not article:
            raise HTTPException(404, "article not found")
        row = (await session.execute(select(ArticleTranslation).where(
            ArticleTranslation.news_article_id == article_id,
            ArticleTranslation.source_language == (article.language or "ar"),
            ArticleTranslation.target_language == target_language))).scalar_one_or_none()
        if not row:
            return {"available": False}
        return {
            "available": True,
            "article_id": row.news_article_id,
            "source_language": row.source_language,
            "target_language": row.target_language,
            "translated_title": row.translated_title,
            "translated_summary": row.translated_summary,
            "translated_content": row.translated_content,
            "provider": row.provider,
            "model": row.model,
            "created_at": row.created_at,
        }


@router.post("/analyze/{article_id}", status_code=202)
async def analyze(article_id: int, user: User = Depends(require_permission("ai:use"))):
    """Full pipeline for one article: extraction → clustering → summary → claims."""
    return await _enqueue_for_article(article_id, "full_analysis", user)


# ---------------- summaries / claims reads ----------------

class SummaryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    news_article_id: int
    short_summary: Optional[str] = None
    detailed_summary: Optional[str] = None
    key_points: list = Field(default_factory=list)
    main_entities: list = Field(default_factory=list)
    important_dates: list = Field(default_factory=list)
    important_locations: list = Field(default_factory=list)
    related_developments: list = Field(default_factory=list)
    language: Optional[str] = None
    input_scope: str
    provider: Optional[str] = None
    model: Optional[str] = None
    generated_at: Optional[datetime] = None


@router.get("/summaries")
async def list_summaries(page: int = Query(1, ge=1), size: int = Query(20, ge=1, le=100)):
    async with AsyncSessionLocal() as session:
        total = (await session.execute(select(func.count()).select_from(ArticleSummary))).scalar_one()
        rows = (await session.execute(select(ArticleSummary, NewsArticle.title, NewsArticle.url)
                                      .join(NewsArticle, NewsArticle.id == ArticleSummary.news_article_id)
                                      .order_by(ArticleSummary.generated_at.desc())
                                      .offset((page - 1) * size).limit(size))).all()
        return {"total": total, "page": page, "size": size, "items": [{
            "summary": SummaryRead.model_validate(s),
            "article_title": title, "article_url": url,
        } for s, title, url in rows]}


class ClaimRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    news_article_id: Optional[int] = None
    social_post_id: Optional[int] = None
    claim_text: str
    language: Optional[str] = None
    status: str
    provider: Optional[str] = None
    model: Optional[str] = None
    extracted_at: datetime
    evidence: Optional[dict] = None


@router.get("/claims")
async def list_claims(page: int = Query(1, ge=1), size: int = Query(20, ge=1, le=100),
                      status: Optional[str] = None):
    stmt = select(Claim)
    if status:
        stmt = stmt.where(Claim.status == status)
    async with AsyncSessionLocal() as session:
        total = (await session.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
        rows = (await session.execute(stmt.order_by(Claim.extracted_at.desc())
                                      .offset((page - 1) * size).limit(size))).scalars().all()
        return {"total": total, "page": page, "size": size,
                "items": [ClaimRead.model_validate(c) for c in rows]}


# ---------------- chat ----------------

@router.get("/chat/sources")
async def chat_sources(q: str = Query(..., min_length=2)):
    async with AsyncSessionLocal() as session:
        evidence = await retrieve_evidence(session, q)
    return {"query": q, "evidence": evidence, "evidence_found": bool(evidence)}


class ChatTurn(BaseModel):
    role: str = Field(..., pattern="^(user|assistant)$")
    content: str = Field(..., min_length=1, max_length=1000)


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=2, max_length=1000)
    history: list[ChatTurn] = Field(default_factory=list, max_length=20)


@router.post("/chat")
# Batch 84: chat is READ-ONLY Q&A over platform data — gated by
# ai:read (every approved account) instead of ai:use, whose
# absence on VIEWER accounts 403-broke the dashboard assistant
# while the rest of the platform worked. Owner directive:
# the assistant must always answer. Write/costly AI actions
# (summarize/translate/analyze) keep the ai:use gate.
async def ai_chat(payload: ChatRequest, request: Request, user: User = Depends(require_permission("ai:read"))):
    try:  # Batch 84: provider resolution must never break chat
        provider = get_provider()
    except Exception:
        provider = None
    async with AsyncSessionLocal() as session:
        # Batch 85: platform intents answer FIRST from cheap indexed
        # count queries (sub-second even on a huge production DB).
        # The pre-B85 order ran full evidence retrieval first — up to
        # a dozen tokenised LIKE scans across news/social/entities —
        # which on the production database blew past the client's 45s
        # timeout on EVERY message, surfacing as a generic connection
        # error while the rest of the platform worked (verified by a
        # live local-Postgres diagnosis). Retrieval now runs only for
        # free-form questions, under a hard 12s budget, and the
        # deterministic platform assistant still backstops failures.
        _intent = None
        try:
            _intent = detect_intent(payload.message)
        except Exception:
            pass
        _pa_text, _pa_cites, _pa_handled = None, [], False
        if _intent not in ("threat", "summary"):
            try:
                from app.ai.platform_assistant import answer as _pa_answer
                _pa_text, _pa_cites, _pa_handled = await _pa_answer(
                    session, payload.message, [],
                    llm_configured=provider is not None)
            except Exception:
                _pa_text, _pa_cites, _pa_handled = None, [], False
        if _pa_handled and _pa_text:
            result = {"status": "ok", "answer": _pa_text,
                      "citations": list(_pa_cites),
                      "evidence_found": bool(_pa_cites),
                      "ai_generated": False,
                      "provider": provider.name if provider else None,
                      "model": provider.model if provider else None,
                      "platform_assistant": True, "intent": _intent,
                      "window_hours": None, "window_label": None,
                      "window_yemen": None,
                      "generated_at": datetime.now(timezone.utc).isoformat(),
                      "note": "platform_assistant_fastpath"}
        else:
            try:
                result = await asyncio.wait_for(
                    rag_chat(session, payload.message, provider,
                             history=[t.model_dump() for t in payload.history]),
                    timeout=12)
            except Exception:
                try:
                    await session.rollback()
                except Exception:
                    pass
                result = {"status": "insufficient_information", "answer": None,
                          "citations": [], "evidence_found": False,
                          "ai_generated": False, "provider": None, "model": None,
                          "note": "retrieval_error_fallback"}
            try:
                from app.ai.platform_assistant import answer as _pa_answer
                _pa2_text, _pa2_cites, _pa2_handled = await _pa_answer(
                    session, payload.message, result.get("citations") or [],
                    llm_configured=provider is not None)
            except Exception:
                _pa2_text, _pa2_cites, _pa2_handled = None, [], False
            if _pa2_text and (result.get("answer") is None
                             or (_pa2_handled and result.get("ai_generated"))):
                _merged = list(result.get("citations") or [])
                _seen = {(c.get("kind"), c.get("title")) for c in _merged if isinstance(c, dict)}
                for _c in _pa2_cites:
                    _k = (_c.get("kind"), _c.get("title"))
                    if _k not in _seen:
                        _merged.append(_c)
                        _seen.add(_k)
                result = {**result, "status": "ok", "answer": _pa2_text,
                          "citations": _merged, "ai_generated": False,
                          "platform_assistant": True,
                          "provider": provider.name if provider else result.get("provider"),
                          "model": provider.model if provider else result.get("model"),
                          "note": "platform_assistant_db_grounded"}
        try:  # Batch 84: audit failure must never break the chat answer
            await log_action(session, user_id=user.id, action="ai_chat.ask",
                             resource_type="ai_chat", resource_id=None,
                             details={"status": result.get("status"),
                                      "evidence": len(result.get("citations", []))},
                             user_agent=request.headers.get("user-agent"))
            await session.commit()
        except Exception:
            await session.rollback()
    return result


# ---------------- intelligent search (keyword/entity; semantic only if pgvector) ----------------

@router.get("/search")
async def intelligent_search(
    q: Optional[str] = None,
    scope: str = Query("all", pattern="^(all|articles|social|entities|events|summaries|cameras|satellite|locations|correlations)$"),
    sort: str = Query("relevance", pattern="^(relevance|newest|oldest|title|title_desc)$"),
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    country_id: Optional[int] = None,
    category_id: Optional[int] = None,
    language: Optional[str] = None,
    source_id: Optional[int] = Query(None, description="news source id (articles)"),
    status: Optional[str] = Query(None, description="event verification_status | camera status"),
    min_confidence: Optional[float] = Query(None, ge=0, le=1),
    date_from: Optional[datetime] = None,
    date_to: Optional[datetime] = None,
):
    ai_status_result = await ai_status()
    semantic = ai_status_result["semantic_search"]
    results: dict = {"query": q, "scope": scope, "mode": semantic["mode"],
                     "semantic": semantic, "items": [], "total": 0}
    if not q and not any([country_id, category_id, language, status, min_confidence,
                          date_from, date_to]):
        return results

    # Parse scope: "all" or comma-separated list like "articles,events,cameras".
    if scope == "all":
        wanted = {"article", "social_post", "entity", "event", "summary",
                  "camera", "satellite", "location", "correlation"}
    else:
        wanted = {s for s in scope.split(",") if s}

    async with AsyncSessionLocal() as session:
        all_items: list = []

        # ---------------- articles ----------------
        if wanted & {"article"}:
            stmt = select(NewsArticle)
            conds = []
            if q:
                like = f"%{q}%"
                conds.append(or_(NewsArticle.title.ilike(like), NewsArticle.summary.ilike(like),
                                 NewsArticle.content.ilike(like)))
            if country_id is not None:
                conds.append(NewsArticle.country_id == country_id)
            if category_id is not None:
                conds.append(NewsArticle.category_id == category_id)
            if language:
                conds.append(NewsArticle.language == language)
            if source_id is not None:
                conds.append(NewsArticle.source_id == source_id)
            if status is not None:
                conds.append(NewsArticle.verification_status == status)
            if min_confidence is not None:
                conds.append(NewsArticle.importance_score >= min_confidence)
            if date_from is not None:
                conds.append(NewsArticle.published_at >= date_from)
            if date_to is not None:
                conds.append(NewsArticle.published_at <= date_to)
            for c in conds:
                stmt = stmt.where(c)
            stmt = stmt.order_by(NewsArticle.published_at.desc())
            arts = (await session.execute(stmt.offset((page - 1) * size).limit(size))).scalars().all()
            all_items += [{"kind": "article", "id": a.id, "title": a.title, "url": a.url,
                           "published_at": a.published_at, "language": a.language,
                           "entity_id": None} for a in arts]

        # ---------------- social posts ----------------
        if wanted & {"social_post"}:
            stmt = select(SocialPost)
            conds = []
            if q:
                conds.append(SocialPost.post_text.ilike(f"%{q}%"))
            if language:
                conds.append(SocialPost.language == language)
            if date_from is not None:
                conds.append(SocialPost.published_at >= date_from)
            if date_to is not None:
                conds.append(SocialPost.published_at <= date_to)
            for c in conds:
                stmt = stmt.where(c)
            stmt = stmt.order_by(SocialPost.published_at.desc())
            posts = (await session.execute(stmt.offset((page - 1) * size).limit(size))).scalars().all()
            all_items += [{"kind": "social_post", "id": p.id,
                           "title": f"{p.platform}: {p.account_name}", "url": p.url,
                           "published_at": p.published_at, "language": p.language,
                           "entity_id": None} for p in posts]

        # ---------------- entities ----------------
        if wanted & {"entity"}:
            stmt = select(Entity)
            if q:
                like = f"%{q}%"
                stmt = stmt.where(or_(Entity.value.ilike(like), Entity.normalized_value.ilike(like)))
            if language:
                stmt = stmt.where(Entity.language == language)
            stmt = stmt.order_by(Entity.id.desc())
            ents = (await session.execute(stmt.offset((page - 1) * size).limit(size))).scalars().all()
            all_items += [{"kind": "entity", "id": e.id,
                           "title": f"{e.value} ({e.entity_type})", "url": None,
                           "published_at": None, "language": e.language,
                           "entity_id": e.id} for e in ents]

        # ---------------- events ----------------
        if wanted & {"event"}:
            stmt = select(Event)
            conds = []
            if q:
                like = f"%{q}%"
                conds.append(or_(Event.title.ilike(like), Event.description.ilike(like),
                                 Event.ai_summary.ilike(like)))
            if country_id is not None:
                conds.append(Event.country_id == country_id)
            if category_id is not None:
                conds.append(Event.category_id == category_id)
            if status is not None:
                conds.append(Event.verification_status == status)
            if min_confidence is not None:
                conds.append(Event.confidence_score >= min_confidence)
            if date_from is not None:
                conds.append(Event.start_at >= date_from)
            if date_to is not None:
                conds.append(Event.start_at <= date_to)
            for c in conds:
                stmt = stmt.where(c)
            stmt = stmt.order_by(Event.start_at.desc())
            evs = (await session.execute(stmt.offset((page - 1) * size).limit(size))).scalars().all()
            all_items += [{"kind": "event", "id": e.id, "title": e.title, "url": None,
                           "published_at": e.start_at, "language": None,
                           "entity_id": e.id} for e in evs]

        # ---------------- summaries ----------------
        if wanted & {"summary"}:
            stmt = select(ArticleSummary)
            if q:
                stmt = stmt.where(or_(ArticleSummary.short_summary.ilike(f"%{q}%"),
                                      ArticleSummary.detailed_summary.ilike(f"%{q}%")))
            stmt = stmt.order_by(ArticleSummary.generated_at.desc())
            sums = (await session.execute(stmt.offset((page - 1) * size).limit(size))).scalars().all()
            all_items += [{"kind": "summary", "id": s.id,
                           "title": (s.short_summary or "")[:120], "url": None,
                           "published_at": s.generated_at, "language": s.language,
                           "entity_id": s.id} for s in sums]

        # ---------------- cameras ----------------
        if wanted & {"camera"}:
            stmt = select(Camera)
            conds = []
            if q:
                conds.append(or_(Camera.name.ilike(f"%{q}%"),
                                 Camera.description.ilike(f"%{q}%"),
                                 Camera.location_name.ilike(f"%{q}%")))
            if status is not None:
                conds.append(Camera.status == status)
            for c in conds:
                stmt = stmt.where(c)
            stmt = stmt.order_by(Camera.id.desc())
            cams = (await session.execute(stmt.offset((page - 1) * size).limit(size))).scalars().all()
            all_items += [{"kind": "camera", "id": c.id,
                           "title": c.name, "url": c.source_url or c.metadata_url,
                           "published_at": None, "language": None,
                           "entity_id": None} for c in cams]

        # ---------------- satellite scenes ----------------
        if wanted & {"satellite"}:
            stmt = select(SatelliteScene)
            conds = []
            if q:
                like = f"%{q}%"
                conds.append(or_(SatelliteScene.satellite_name.ilike(like),
                                 SatelliteScene.product_id.ilike(like),
                                 SatelliteScene.provider_id.ilike(like)))
            if status is not None:
                conds.append(SatelliteScene.availability_status == status)
            for c in conds:
                stmt = stmt.where(c)
            stmt = stmt.order_by(SatelliteScene.id.desc())
            scenes = (await session.execute(stmt.offset((page - 1) * size).limit(size))).scalars().all()
            all_items += [{"kind": "satellite", "id": s.id,
                           "title": f"{s.satellite_name or s.product_id or ''}",
                           "url": s.source_url or s.metadata_url,
                           "published_at": s.acquisition_time or s.published_time,
                           "language": None,
                           "entity_id": None} for s in scenes]

        # ---------------- locations ----------------
        if wanted & {"location"}:
            stmt = select(Location)
            conds = []
            if q:
                like = f"%{q}%"
                conds.append(or_(Location.city.ilike(like), Location.place_name.ilike(like)))
            if country_id is not None:
                conds.append(Location.country_id == country_id)
            for c in conds:
                stmt = stmt.where(c)
            stmt = stmt.order_by(Location.id.desc())
            locs = (await session.execute(stmt.offset((page - 1) * size).limit(size))).scalars().all()
            all_items += [{"kind": "location", "id": l.id,
                           "title": l.city or l.place_name or "", "url": None,
                           "published_at": None, "language": None,
                           "entity_id": None} for l in locs]

        # ---------------- correlations (event-source links) ----------------
        if wanted & {"correlation"}:
            stmt = select(EventSource)
            conds = []
            if q:
                like = f"%{q}%"
                conds.append(or_(EventSource.reason.ilike(like), EventSource.relation.ilike(like)))
            for c in conds:
                stmt = stmt.where(c)
            es = (await session.execute(stmt.offset((page - 1) * size).limit(size))).scalars().all()
            all_items += [{"kind": "correlation", "id": es.id,
                           "title": f"{es.event_id} -> {es.news_article_id} ({es.relation})",
                           "url": None, "published_at": None, "language": None,
                           "entity_id": None} for es in es]

    # Sorting: group by scope kind, then sort.
    def sort_key(item: dict):
        kind = item["kind"]
        if kind in ("article", "social_post", "satellite"):
            t = item.get("published_at")
        elif kind == "event":
            t = item.get("published_at")
        elif kind in ("summary",):
            t = item.get("published_at")
        else:
            t = None
        if sort == "relevance":
            return (1, 0)  # keep insertion order
        if sort in ("newest",):
            return (0, t.timestamp() if t else 0)
        if sort in ("oldest",):
            return (0, -(t.timestamp() if t else 0))
        if sort == "title":
            return (2, item.get("title") or "")
        if sort == "title_desc":
            return (2, -(len(item.get("title") or "")))
        return (1, 0)

    if sort != "relevance":
        all_items.sort(key=lambda i: sort_key(i), reverse=(sort == "title_desc"))

    # Paginate the combined result set.
    total = len(all_items)
    start = (page - 1) * size
    page_items = all_items[start:start + size]
    results["items"] = page_items
    results["total"] = total
    results["page"] = page
    results["size"] = size
    return results
