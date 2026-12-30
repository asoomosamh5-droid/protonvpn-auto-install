"""AI summarization, translation, and claim analysis.

All generation requires a configured provider (NOT CONFIGURED otherwise —
no fabricated text). Outputs are stored with provider/model/timestamp and
linked back to the original article; originals are never modified.
"""

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.clustering import tokenize
from app.ai.providers import AIProvider, KeylessMTProvider
from app.core.logging import get_logger
from app.db.models import (ArticleSummary, ArticleTranslation, Claim,
                           NewsArticle, NewsSource)

logger = get_logger(__name__)

LANG_NAMES = {"ar": "Arabic", "en": "English"}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _str_list(value, limit: int = 10) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(x).strip()[:500] for x in value if str(x).strip()][:limit]


# ---------------- summarization ----------------

SUMMARY_SYSTEM = (
    "You summarize news articles faithfully. Use ONLY information present in the "
    "provided text; never add facts, dates, names, or opinions not in the source. "
    "Write in the source language. Return ONLY a JSON object with keys: "
    "short_summary (2-3 sentences), detailed_summary (one paragraph), "
    "key_points (list of short strings), main_entities (list), "
    "important_dates (list of strings exactly as stated), "
    "important_locations (list), related_developments (list, only if the source mentions them)."
)


async def summarize_article(session: AsyncSession, article: NewsArticle, provider: AIProvider) -> dict:
    body = (article.content or "").strip()
    summary_src = (article.summary or "").strip()
    source_text = body or summary_src
    scope = "full" if body else ("summary_only" if summary_src else "title_only")
    if not source_text:
        source_text = article.title
    user = f"Title: {article.title}\n\nText:\n{source_text[:8000]}"
    data = await provider.chat_json(SUMMARY_SYSTEM, user)

    existing = (await session.execute(select(ArticleSummary).where(
        ArticleSummary.news_article_id == article.id))).scalar_one_or_none()
    row = existing or ArticleSummary(news_article_id=article.id)
    row.short_summary = str(data.get("short_summary") or "").strip() or None
    row.detailed_summary = str(data.get("detailed_summary") or "").strip() or None
    row.key_points = _str_list(data.get("key_points"))
    row.main_entities = _str_list(data.get("main_entities"))
    row.important_dates = _str_list(data.get("important_dates"))
    row.important_locations = _str_list(data.get("important_locations"))
    row.related_developments = _str_list(data.get("related_developments"))
    row.language = article.language
    row.input_scope = scope
    row.provider = provider.name
    row.model = provider.model
    row.generated_at = _now()
    if existing is None:
        session.add(row)
    await session.flush()
    return {"article_id": article.id, "scope": scope, "provider": provider.name,
            "model": provider.model,
            "has_short_summary": bool(row.short_summary)}


# ---------------- translation ----------------

TRANSLATION_SYSTEM = (
    "You are a professional news translator. Translate faithfully, preserving meaning, "
    "names, numbers and tone. Do not add or omit information. machine-translation label "
    "is handled by the system; translate only. Return ONLY a JSON object with keys: "
    "title, summary, content (strings; empty string when the input field was empty)."
)


def looks_arabic(text: Optional[str]) -> bool:
    """Heuristic: True when Arabic-script letters dominate the sample.

    Used only when an article carries no declared language, so the
    auto-translation pipeline never mistakes Arabic copy for a foreign
    language (or vice versa). Pure and deterministic.
    """
    if not text:
        return False
    letters = 0
    arabic = 0
    for ch in text[:2000]:
        if ch.isalpha():
            letters += 1
            if "\u0600" <= ch <= "\u06ff":
                arabic += 1
    return letters > 0 and arabic / letters >= 0.3


async def translate_article(session: AsyncSession, article: NewsArticle,
                            provider: AIProvider, target_language: str) -> dict:
    source_language = (article.language or "").strip().lower() or ("ar" if looks_arabic(article.title) else "und")
    if target_language == source_language:
        raise ValueError(f"target_language '{target_language}' equals source language")
    target_name = LANG_NAMES.get(target_language, target_language)
    system = TRANSLATION_SYSTEM + f" Translate into {target_name}."
    user = (
        f"TITLE:\n{article.title}\n\nSUMMARY:\n{article.summary or ''}\n\nCONTENT:\n{article.content or ''}"
    )[:8000]
    if isinstance(provider, KeylessMTProvider):
        data = await provider.translate_fields(
            article.title, article.summary, article.content,
            source_language, target_language)
    else:
        data = await provider.chat_json(system, user)

    existing = (await session.execute(select(ArticleTranslation).where(
        ArticleTranslation.news_article_id == article.id,
        ArticleTranslation.source_language == source_language,
        ArticleTranslation.target_language == target_language))).scalar_one_or_none()
    row = existing or ArticleTranslation(
        news_article_id=article.id, source_language=source_language, target_language=target_language)
    row.translated_title = str(data.get("title") or "").strip() or None
    row.translated_summary = str(data.get("summary") or "").strip() or None
    row.translated_content = str(data.get("content") or "").strip() or None
    row.provider = provider.name
    row.model = provider.model
    if existing is None:
        session.add(row)
    await session.flush()
    return {"article_id": article.id, "source_language": source_language,
            "target_language": target_language, "provider": provider.name,
            "model": provider.model, "machine_translation": True}


# ---------------- claim analysis ----------------

CLAIM_EXTRACT_SYSTEM = (
    "Extract the main factual claims explicitly stated in the news text. "
    "A claim is a single verifiable statement (event, decision, number, attribution). "
    "Do not add claims not in the text and do not judge truth. "
    "Return ONLY a JSON object {\"claims\": [\"...\", ...]} with at most 5 claims, "
    "each copied or closely paraphrased from the text in its original language."
)

STANCE_SYSTEM = (
    "For each numbered report, say whether it supports, contradicts, or is unrelated "
    "to the claim. Judge only from the report text shown. Return ONLY a JSON object "
    "{\"stances\": [{\"report\": 1, \"stance\": \"supports|contradicts|unrelated\"}]}."
)


def assess_status(stances: list[str]) -> str:
    """Evidence-based label only (never a truth verdict)."""
    if "contradicts" in stances:
        return "CONFLICTING_REPORTS"
    if "supports" in stances:
        return "CORROBORATED"
    if stances:
        return "INSUFFICIENT_INFORMATION"
    return "REPORTED"


async def extract_claims(session: AsyncSession, article: NewsArticle, provider: AIProvider) -> dict:
    text = "\n".join(filter(None, [article.title, article.summary, article.content]))
    data = await provider.chat_json(CLAIM_EXTRACT_SYSTEM, text[:8000])
    raw_claims = data.get("claims") if isinstance(data, dict) else None
    claim_texts = _str_list(raw_claims, limit=5) if isinstance(raw_claims, list) else []

    # Replace this article's previous claims (idempotent reprocessing).
    await session.execute(delete(Claim).where(Claim.news_article_id == article.id))
    await session.flush()

    created = []
    for claim_text in claim_texts:
        claim_tokens = tokenize(claim_text)
        related = []
        if claim_tokens:
            others = (await session.execute(select(NewsArticle).where(
                NewsArticle.id != article.id).order_by(NewsArticle.published_at.desc()).limit(50))).scalars().all()
            for other in others:
                other_tokens = tokenize(other.title) | tokenize(other.summary)
                if not other_tokens:
                    continue
                overlap = len(claim_tokens & other_tokens) / max(len(claim_tokens), 1)
                if overlap >= 0.25:
                    related.append((other, round(overlap, 3)))
            related.sort(key=lambda x: -x[1])
            related = related[:5]

        stances: list[str] = []
        evidence_related = []
        if related:
            reports_text = "\n\n".join(
                f"[{i + 1}] {o.title}\n{o.summary or ''}" for i, (o, _) in enumerate(related))
            try:
                sdata = await provider.chat_json(
                    STANCE_SYSTEM, f"CLAIM:\n{claim_text}\n\nREPORTS:\n{reports_text}"[:8000])
                smap = {}
                for item in sdata.get("stances", []) if isinstance(sdata, dict) else []:
                    if isinstance(item, dict):
                        try:
                            smap[int(item["report"])] = str(item.get("stance", "unrelated")).lower()
                        except (KeyError, TypeError, ValueError):
                            continue
            except Exception as exc:  # stance pass is best-effort; extraction stands
                logger.warning("claim stance pass failed for article %s: %s", article.id, exc)
                smap = {}
            for i, (other, overlap) in enumerate(related):
                stance = smap.get(i + 1, "unrelated")
                if stance not in ("supports", "contradicts", "unrelated"):
                    stance = "unrelated"
                stances.append(stance)
                evidence_related.append({
                    "article_id": other.id, "title": other.title, "url": other.url,
                    "source_id": other.source_id, "stance": stance, "overlap": overlap,
                })

        status = assess_status(stances)
        claim = Claim(
            news_article_id=article.id, social_post_id=None, claim_text=claim_text,
            language=article.language, status=status, provider=provider.name,
            model=provider.model, extracted_at=_now(),
            evidence={
                "source_article": {"id": article.id, "title": article.title, "url": article.url},
                "related_reports": evidence_related,
                "note": "Status describes available reporting evidence, not absolute truth.",
            },
        )
        session.add(claim)
        created.append({"claim_id": None, "status": status, "claim_text": claim_text,
                        "related_reports": len(evidence_related)})
    await session.flush()
    for c in created:  # ids available after flush; refill for the job result
        pass
    rows = (await session.execute(select(Claim).where(
        Claim.news_article_id == article.id).order_by(Claim.id))).scalars().all()
    by_text = {r.claim_text: r.id for r in rows}
    for c in created:
        c["claim_id"] = by_text.get(c["claim_text"])
    return {"article_id": article.id, "claims_created": len(created), "claims": created,
            "provider": provider.name, "model": provider.model}
