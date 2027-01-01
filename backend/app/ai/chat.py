"""Retrieval-augmented AI chat assistant over real database records.

Retrieval (keyword/entity matching) always runs against the actual DB and is
returned as citations. Generation runs only when a provider is configured;
otherwise the API reports NOT CONFIGURED with the retrieved evidence and no
invented answer. The model is instructed to say when evidence is insufficient
and to cite sources as [n]; citations are never invented by the system.
"""

from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.clustering import tokenize
from app.ai.extraction import normalize_entity_name
from app.ai.providers import AIProvider, ProviderNotConfiguredError
from app.core.logging import get_logger
from app.db.models import Country, Entity, Event, NewsArticle, SocialPost

logger = get_logger(__name__)

_AR_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")


def parse_temporal_window(message: str) -> dict:
    """Detect explicit time windows in EN/AR chat commands (Stage E).

    Returns {"hours": int|None, "yemen": bool, "label": str|None}.
    Recognized: "last 1h/3h/6h/12h/24h", "past 6 hours", "آخر ساعة",
    "آخر ٣ ساعات", "اليوم" (today, UTC), "today". Yemen: اليمن / Yemen.
    """
    import re

    text = (message or "").translate(_AR_DIGITS)
    low = text.lower()
    hours: Optional[int] = None
    label: Optional[str] = None
    m = re.search(r"(?:last|past|within)\s+(\d{1,3})\s*(?:h\b|hours?|hrs?)", low)
    if m:
        hours = int(m.group(1))
    if hours is None:
        m = re.search(r"(\d{1,3})\s*(?:hours?|hrs?)\b", low)
        if m:
            hours = int(m.group(1))
    if hours is None and ("آخر ساعة" in text or "اخر ساعة" in text):
        hours = 1
    if hours is None:
        m = re.search(r"آخر\s+(\d{1,3})\s*(?:ساعات|ساعة)", text) or re.search(r"اخر\s+(\d{1,3})\s*(?:ساعات|ساعة)", text)
        if m:
            hours = int(m.group(1))
    if hours is None and ("today" in low or "اليوم" in text):
        now = datetime.now(timezone.utc)
        start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        hours = max(1, int((now - start).total_seconds() // 3600) + 1)
        label = "today"
    if hours is not None and hours > 24 * 31:
        hours = 24 * 31
    yemen = ("اليمن" in text) or ("yemen" in low)
    if label is None and hours is not None:
        label = f"last_{hours}h"
    return {"hours": hours, "yemen": yemen, "label": label}

CHAT_SYSTEM = (
    "You are the ABBAD INTEL intelligence assistant. Answer ONLY from the numbered "
    "evidence passages provided. Cite sources inline like [1], [2] using the passage "
    "numbers. If the evidence does not answer the question, say so clearly "
    "(in Arabic: «المعلومات غير كافية في قاعدة البيانات الحالية»). Never invent sources, "
    "dates, names or numbers. Clearly separate reported facts from your conclusions. "
    "Answer in the user's language."
)

_TIME_STOPWORDS = {
    "آخر", "اخر", "ساعات", "ساعة", "أخبار", "اخبار", "الأخبار", "اليوم",
    "أبرز", "ابرز", "أحدث", "احدث", "الآن", "الان",
    "last", "past", "hour", "hours", "news", "today", "top", "latest", "the",
}
# tokenize() normalizes (ة→ه, hamza folding...), so «ساعة» arrives as
# «ساعه» and would miss the raw set above — leaving a bogus "meaningful"
# keyword that filters window-only queries («آخر ساعة») to zero results.
_TIME_STOPWORDS_NORM = _TIME_STOPWORDS | {
    normalize_entity_name(w) for w in _TIME_STOPWORDS if normalize_entity_name(w)
}

_THREAT_SUPERLATIVES_AR = ("أعلى", "اعلى", "الأعلى", "أخطر", "اخطر", "الأخطر", "أقوى", "اقوى", "الأقوى")


def _is_arabic(text: str) -> bool:
    return any("؀" <= ch <= "ۿ" for ch in (text or ""))


def _strip_ar_marks(text: str) -> str:
    """Remove Arabic diacritics/tatweel so ملخّص matches ملخص, etc."""
    return "".join(ch for ch in (text or "") if not ("ً" <= ch <= "ْ" or ch == "ـ"))


def detect_intent(message: str) -> Optional[str]:
    """Deterministic command intents answerable directly from the DB.

    Returns "threat" (highest-threat ranking), "summary" (recent-news
    digest), or None (free-form RAG question).
    """
    text = _strip_ar_marks(message or "")
    low = text.lower()
    threat_ar = "تهديد" in text and any(s in text for s in _THREAT_SUPERLATIVES_AR)
    threat_en = any(p in low for p in ("highest threat", "highest-threat", "top threat", "most threatening"))
    if threat_ar or threat_en:
        return "threat"
    if "ملخص" in text or "موجز" in text:
        return "summary"
    if "summarize" in low or "summary of" in low or "news summary" in low:
        return "summary"
    return None


def _eff_threat_score(article) -> Optional[int]:
    return article.manual_threat_score if article.manual_threat_score is not None else article.threat_score


def _eff_threat_level(article) -> Optional[str]:
    return article.manual_threat_level if article.manual_threat_score is not None else article.threat_level


async def retrieve_evidence(session: AsyncSession, message: str, limit: int = 8) -> list[dict]:
    tokens = [t for t in tokenize(message) if len(t) >= 3][:8]  # Batch 85: bounded fan-out (was 12)
    evidence: list[dict] = []
    window = parse_temporal_window(message)
    cutoff = None
    if window["hours"]:
        if window["label"] == "today":
            cutoff = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
        else:
            cutoff = datetime.now(timezone.utc) - timedelta(hours=window["hours"])
    intent = detect_intent(message)
    if intent == "summary" and cutoff is None:
        cutoff = datetime.now(timezone.utc) - timedelta(hours=24)
    if not tokens and cutoff is None and intent is None:
        return evidence

    eff_threat = func.coalesce(NewsArticle.manual_threat_score, NewsArticle.threat_score)
    date_expr = func.coalesce(NewsArticle.published_at, NewsArticle.fetched_at,
                               NewsArticle.first_seen_at)
    # Deterministic command intents rank by stored scores; free-form and
    # temporal queries keep keyword/date retrieval from the real DB.
    if intent == "threat":
        art_conds: list = []
        order = [eff_threat.desc().nulls_last(), date_expr.desc()]
    elif intent == "summary":
        art_conds = []
        order = [NewsArticle.importance_score.desc().nulls_last(),
                 eff_threat.desc().nulls_last(), date_expr.desc()]
    elif cutoff is not None:
        # Temporal window + meaningful keywords (time words excluded):
        # recent records matching the topic inside the window.
        meaningful = [t for t in tokens if t not in _TIME_STOPWORDS_NORM]
        art_conds = []
        if meaningful:
            text_conds = []
            for t in meaningful:
                text_conds.append(or_(
                    NewsArticle.title.ilike(f"%{t}%"),
                    NewsArticle.summary.ilike(f"%{t}%"),
                    NewsArticle.content.ilike(f"%{t}%"),
                ))
            art_conds = [or_(*text_conds)]
        order = [date_expr.desc()]
    elif tokens:
        # Match keywords against title OR body (summary/content) so evidence
        # is found when a term appears in the article text, not only the title.
        text_conds = []
        for t in tokens:
            text_conds.append(or_(
                NewsArticle.title.ilike(f"%{t}%"),
                NewsArticle.summary.ilike(f"%{t}%"),
                NewsArticle.content.ilike(f"%{t}%"),
            ))
        art_conds = [or_(*text_conds)]
        order = [date_expr.desc()]
    else:
        art_conds = []
        order = [date_expr.desc()]
    if cutoff is not None:
        art_conds.append(date_expr >= cutoff)
    if window["yemen"]:
        ye_ids = (await session.execute(
            select(Country.id).where(Country.code == "YE"))).scalars().all()
        art_conds.append(or_(NewsArticle.region_class == "yemen",
                             NewsArticle.country_id.in_(ye_ids) if ye_ids else NewsArticle.country_id == -1))
    arts = (await session.execute(select(NewsArticle).where(*art_conds)
            .order_by(*order).limit(limit))).scalars().all()
    for a in arts:
        evidence.append({
            "kind": "article", "id": a.id, "title": a.title, "url": a.url,
            "published_at": a.published_at, "language": a.language,
            "snippet": (a.summary or a.content or "")[:500],
            "threat_score": _eff_threat_score(a),
            "threat_level": _eff_threat_level(a),
            "importance_score": a.importance_score,
        })

    posts = (await session.execute(select(SocialPost).where(
        SocialPost.post_text.ilike(f"%{tokens[0]}%")
        ).order_by(SocialPost.published_at.desc()).limit(5))).scalars().all() if tokens else []
    for p in posts:
        evidence.append({
            "kind": "social_post", "id": p.id, "title": f"{p.platform}: {p.account_name}",
            "url": p.url, "published_at": p.published_at, "language": p.language,
            "snippet": (p.post_text or "")[:500],
        })

    norm = normalize_entity_name(message)
    ent_stmt = select(Entity).where(or_(
        Entity.normalized_value.ilike(f"%{norm}%") if norm else Entity.id == -1,
        Entity.value.ilike(f"%{message[:60]}%"),
    )).limit(5)
    for e in (await session.execute(ent_stmt)).scalars().all():
        evidence.append({
            "kind": "entity", "id": e.id, "title": f"{e.value} ({e.entity_type})",
            "url": None, "published_at": None, "language": e.language,
            "snippet": f"Entity type {e.entity_type}, language {e.language or 'unknown'}",
        })

    evs = (await session.execute(select(Event).where(
        Event.title.ilike(f"%{tokens[0]}%")).order_by(Event.start_at.desc()).limit(5))).scalars().all() if tokens else []
    for ev in evs:
        evidence.append({
            "kind": "event", "id": ev.id, "title": ev.title, "url": None,
            "published_at": ev.start_at, "language": None,
            "snippet": (ev.ai_summary or ev.description or "")[:500],
        })

    # Rank: articles first (primary sources), then the rest, capped.
    order = {"article": 0, "social_post": 1, "event": 2, "entity": 3}
    evidence.sort(key=lambda x: order.get(x["kind"], 9))
    return evidence[:12]


def _deterministic_answer(intent: str, evidence: list[dict], message: str, window: dict) -> str:
    """Extractive, DB-grounded answer for threat-ranking / summary intents.

    Uses only retrieved records and their stored scores — no generation,
    so ranked numbers can never be invented by a model.
    """
    ar = _is_arabic(message)
    articles = [e for e in evidence if e.get("kind") == "article"][:8]
    if intent == "threat":
        scoped = bool(window.get("hours") or window.get("yemen"))
        if ar:
            lines = ["أعلى الأخبار تهديداً في قاعدة البيانات الحالية"
                     + (" (ضمن النطاق المطلوب)" if scoped else "") + ":"]
            for i, e in enumerate(articles, 1):
                score = e.get("threat_score")
                level = e.get("threat_level") or "—"
                lines.append(f"{i}. {e['title']} — درجة التهديد {score if score is not None else '—'} ({level}) [{i}]")
            lines.append("الدرجات مخزنة في قاعدة البيانات (درجة المراجع اليدوية تتجاوز الآلية عند توفرها)، والأرقام بين القوسين تحيل إلى المصادر.")
        else:
            lines = ["Highest-threat news currently in the database"
                     + (" (within the requested scope)" if scoped else "") + ":"]
            for i, e in enumerate(articles, 1):
                score = e.get("threat_score")
                level = e.get("threat_level") or "—"
                lines.append(f"{i}. {e['title']} — threat score {score if score is not None else '—'} ({level}) [{i}]")
            lines.append("Scores are stored in the database (manual reviewer score overrides the automatic one when present); bracketed numbers reference the sources below.")
        return "\n".join(lines)
    hours = window.get("hours") or 24
    if ar:
        lines = [f"موجز أبرز أخبار آخر {hours} ساعة (مرتبة بالأهمية ثم التهديد):"]
        for i, e in enumerate(articles, 1):
            lines.append(f"{i}. {e['title']} [{i}]")
            snippet = (e.get("snippet") or "").strip()
            if snippet:
                lines.append(f"   {snippet[:180]}")
        lines.append("موجز استخراجي من العناوين والملخصات المخزنة فعلياً — تحقق من المصادر بالأسفل قبل الاعتماد.")
    else:
        lines = [f"Digest of top news from the last {hours} hours (ranked by importance, then threat):"]
        for i, e in enumerate(articles, 1):
            lines.append(f"{i}. {e['title']} [{i}]")
            snippet = (e.get("snippet") or "").strip()
            if snippet:
                lines.append(f"   {snippet[:180]}")
        lines.append("Extractive digest from stored titles/summaries — verify against the sources below before relying on it.")
    return "\n".join(lines)


async def chat(session: AsyncSession, message: str,
               provider: Optional[AIProvider], history: Optional[list] = None) -> dict:
    evidence = await retrieve_evidence(session, message)
    window = parse_temporal_window(message)
    intent = detect_intent(message)
    base = {
        "evidence_found": bool(evidence),
        "citations": evidence,
        "ai_generated": False,
        "provider": None,
        "model": None,
        "intent": intent,
        "window_hours": window["hours"],
        "window_label": window["label"],
        "window_yemen": window["yemen"],
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }
    if intent in ("threat", "summary") and evidence:
        return {**base, "status": "ok",
                "answer": _deterministic_answer(intent, evidence, message, window),
                "ai_generated": False,
                "provider": provider.name if provider else None,
                "model": provider.model if provider else None,
                "note": "deterministic_db_ranking"}
    if provider is None:
        return {**base, "status": "not_configured",
                "answer": None,
                "note": "AI provider NOT CONFIGURED — showing retrieved database evidence only; no AI answer was generated."}
    if not evidence:
        return {**base, "status": "insufficient_information", "answer": None,
                "provider": provider.name, "model": provider.model,
                "note": "No relevant records found in the database for this query."}

    passages = "\n\n".join(
        f"[{i + 1}] ({e['kind']}) {e['title']}\n{e.get('snippet') or ''}\nURL: {e.get('url') or 'n/a'}"
        for i, e in enumerate(evidence)
    )
    history_msgs = []
    for turn in (history or [])[-20:]:
        if isinstance(turn, dict) and turn.get("role") in ("user", "assistant"):
            content = str(turn.get("content") or "")[:1000].strip()
            if content:
                history_msgs.append({"role": turn["role"], "content": content})
    # Batch 82: inject a live platform snapshot so a configured LLM can
    # also answer platform/meta questions accurately (counts, status).
    _system = CHAT_SYSTEM
    try:
        from app.ai.platform_assistant import context_text as _pa_context
        _ctx = await _pa_context(session)
        if _ctx:
            _system = CHAT_SYSTEM + "\n\nLive platform context (from the database, authoritative for platform questions):\n" + _ctx
    except Exception:
        pass
    answer = await provider.chat([
        {"role": "system", "content": _system},
        *history_msgs,
        {"role": "user", "content": f"Evidence:\n{passages}\n\nQuestion: {message}"},
    ])
    return {**base, "status": "ok", "answer": answer.strip(),
            "ai_generated": True, "provider": provider.name, "model": provider.model}
