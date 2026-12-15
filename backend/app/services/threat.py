"""Part 22 §10 — deterministic, explainable threat assessment.

Pure-function rule engine (no DB, no LLM): the same article always yields
the same score, and every point is accounted for in ``factors`` so an
analyst can review or override it (manual override fields on NewsArticle
take precedence in API output). Deliberate rules:

- Mentioning Yemen alone never raises the score; Yemen adds points only
  in combination with severity factors (violence/infrastructure/
  humanitarian), as a documented regional-context factor.
- Verification status affects *confidence*, never the threat score:
  how dangerous an event is and how sure we are it happened are separate.
- Corroboration (same story from several sources, Part 22 §4 dedup
  groups) raises score modestly and confidence more.
- No inference about intent or military movements beyond what the
  source text itself states (keywords are literal text signals).
"""

from datetime import datetime, timezone

# ---------------------------------------------------------------- regions
_GULF = {"SA", "AE", "QA", "KW", "OM", "BH"}
_ARAB = {
    "YE", "SA", "AE", "QA", "KW", "OM", "BH", "IQ", "SY", "LB", "PS", "JO",
    "EG", "LY", "TN", "DZ", "MA", "MR", "SD", "SO", "DJ", "KM",
}
_MIDDLE_EAST = _ARAB | {"TR", "IR", "IL", "CY"}


def classify_region(country_code: str | None, country_region: str | None) -> str:
    """yemen | arabian_peninsula | middle_east | arab_world | regional | international."""
    code = (country_code or "").upper() or None
    if code == "YE":
        return "yemen"
    if code in _GULF:
        return "arabian_peninsula"
    region = (country_region or "").strip().lower()
    if region == "middle east" or code in _MIDDLE_EAST:
        return "middle_east"
    if code in _ARAB:
        return "arab_world"
    if region in ("asia", "africa", "europe", "oceania"):
        return "regional"
    return "international"


# ---------------------------------------------------------------- keywords
# key -> (points, en/ar substrings matched against lowercased text)
_FACTOR_KEYWORDS: dict[str, tuple[int, list[str]]] = {
    "severe_violence": (18, [
        "killed", "dead", "deaths", "casualties", "explosion", "airstrike",
        "مقتل", "قتلى", "ضحايا", "انفجار", "قصف", "غارات", "تفجير",
    ]),
    "infrastructure_impact": (12, [
        "infrastructure", "power plant", "airport", "seaport", "oil facility",
        "pipeline", "refinery", "بنية تحتية", "محطة كهرباء", "ميناء", "مطار",
        "منشأة نفط", "خط أنابيب", "مصفاة",
    ]),
    "humanitarian_impact": (10, [
        "humanitarian", "displaced", "famine", "civilian", "aid convoy",
        "إنساني", "إنسانية", "نازحين", "مجاعة", "مدنيين", "مساعدات",
    ]),
    "military_operation": (10, [
        "missile", "drone strike", "artillery", "naval blockade", "shelling",
        "صاروخ", "مسيرة", "مدفعية", "حصار بحري", "قصف مدفعي",
    ]),
    "escalation_signal": (8, [
        "escalat", "ultimatum", "threatens to", "mobiliz", "تصعيد", "إنذار",
        "تهديد", "حشد", "تحذير شديد",
    ]),
    "deescalation_signal": (-6, [
        "ceasefire", "truce", "accord signed", "هدنة", "اتفاق", "وقف إطلاق النار",
    ]),
}

_CATEGORY_BASE: list[tuple[str, int]] = [
    ("military", 25), ("disaster", 18), ("humanitarian", 15),
    ("politic", 12), ("economic", 8), ("technolog", 8),
    ("cyber", 12), ("energy", 10), ("maritime", 10), ("diplom", 5),
    ("social", 0),
]


def _category_base(slug: str | None, name: str | None) -> int:
    text = f"{slug or ''} {name or ''}".lower()
    for needle, points in _CATEGORY_BASE:
        if needle in text:
            return points
    return 5


def threat_level(score: int) -> str:
    if score >= 80:
        return "CRITICAL"
    if score >= 60:
        return "HIGH"
    if score >= 40:
        return "MEDIUM"
    if score >= 20:
        return "LOW"
    return "INFORMATIONAL"


def _clamp(value: float, lo: float = 0.0, hi: float = 100.0) -> float:
    return max(lo, min(hi, value))


def assess(
    *,
    title: str | None,
    summary: str | None = None,
    content: str | None = None,
    category_slug: str | None = None,
    category_name: str | None = None,
    country_code: str | None = None,
    country_region: str | None = None,
    is_breaking: bool = False,
    verification_status: str | None = None,
    source_trust_tier: str | None = None,
    corroboration: int = 1,
) -> dict:
    """Return the full assessment dict stored in ``threat_factors`` plus
    the scalar columns (threat_score/level, importance_score, region_class).
    """
    region = classify_region(country_code, country_region)
    title_low = (title or "").lower()
    body_low = " ".join(p for p in (summary, (content or "")[:4000]) if p).lower()

    base = _category_base(category_slug, category_name)
    factors: list[dict] = [{"key": "category_base", "points": base}]
    score = float(base)
    seen: set[str] = set()

    def _apply(key: str) -> None:
        nonlocal score
        if key in seen:
            return
        points, needles = _FACTOR_KEYWORDS[key]
        where = None
        if any(n in title_low for n in needles):
            where = "title"
            gained = points
        elif any(n in body_low for n in needles):
            where = "summary"
            gained = round(points * 0.6) if points > 0 else points
        else:
            return
        # Only matched factors count as "seen": severity/context rules
        # below rely on `seen` meaning a genuine text signal was found.
        seen.add(key)
        score += gained
        factors.append({"key": key, "points": gained, "where": where})

    for key in _FACTOR_KEYWORDS:
        _apply(key)

    severity_present = bool(seen & {"severe_violence", "infrastructure_impact",
                                    "humanitarian_impact", "military_operation"})
    if region == "yemen" and severity_present:
        score += 8
        factors.append({"key": "yemen_severity_context", "points": 8})
        seen.add("yemen_severity_context")
    if is_breaking:
        score += 10
        factors.append({"key": "breaking_wire", "points": 10})
    n = max(int(corroboration or 1), 1)
    if n >= 2:
        gained = min(3 * (n - 1), 12)
        score += gained
        factors.append({"key": "multi_source_corroboration", "points": gained,
                        "sources": n})

    threat = int(round(_clamp(score)))
    level = threat_level(threat)

    # Sub-scores (explainable, derived from the same factors).
    by_key = {f["key"]: f["points"] for f in factors}
    impact = int(round(_clamp(
        by_key.get("category_base", 0) * 0.4
        + by_key.get("infrastructure_impact", 0) * 1.5
        + by_key.get("humanitarian_impact", 0) * 1.5
        + by_key.get("severe_violence", 0))))
    urgency = int(round(_clamp(
        (80 if is_breaking else 10)
        + by_key.get("escalation_signal", 0) * 2
        + by_key.get("severe_violence", 0))))
    corroboration_bonus = min(3 * (n - 1), 9) if n >= 2 else 0
    importance = int(round(_clamp(
        threat * 0.55 + base * 0.8
        + (15 if is_breaking else 0) + corroboration_bonus)))

    trust = {"high": 0.8, "medium": 0.5, "low": 0.3}.get(
        (source_trust_tier or "").lower(), 0.5)
    confidence = trust + (min(0.05 * (n - 1), 0.2) if n >= 2 else 0.0)
    if verification_status == "verified":
        confidence = max(confidence, 0.7)
    elif verification_status == "disputed":
        confidence = min(confidence, 0.35)
    confidence = round(max(0.05, min(confidence, 0.97)), 2)

    return {
        "threat_score": threat,
        "threat_level": level,
        "importance_score": importance,
        "region_class": region,
        "factors": {
            "version": "p22-rules-v1",
            "region_class": region,
            "base": base,
            "factor_points": factors,
            "impact": impact,
            "urgency": urgency,
            "confidence": confidence,
            "corroboration_sources": n,
            "computed_at": datetime.now(timezone.utc).isoformat(),
        },
    }


def effective_threat(article) -> tuple[int | None, str | None, str]:
    """(score, level, origin) honoring the analyst manual override."""
    if getattr(article, "manual_threat_score", None) is not None:
        return (article.manual_threat_score,
                article.manual_threat_level or threat_level(article.manual_threat_score),
                "manual")
    return (getattr(article, "threat_score", None),
            getattr(article, "threat_level", None), "auto")
