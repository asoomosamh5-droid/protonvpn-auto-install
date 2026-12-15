"""Normalization helpers shared by all connectors.

Produces unified dicts consumed by the collector service:
  article: {kind, title, summary, content, url, language, author,
            published_at, country_code, category_slug, is_breaking, raw}
  social:  {kind, platform, platform_id, account_name, account_id, post_text,
            url, published_at, language, country_code, engagement,
            hashtags, media_urls, raw}
All strings are cleaned/truncated to DB column limits; datetimes tz-aware UTC.
"""

import hashlib
import html
import re
from datetime import datetime, timezone
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")
_ARABIC_RE = re.compile(r"[\u0600-\u06FF]")

_TRACKING_PARAMS = {
    "utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content",
    "fbclid", "gclid", "ref", "mc_eid", "mc_cid",
}

# keyword (en/ar lowercased) -> category slug (matches seed_data categories)
_CATEGORY_KEYWORDS: dict[str, list[str]] = {
    "political": ["politics", "سياسة", "انتخابات", "election", "government", "حكومة", "برلمان", "parliament", "diplomat", "دبلوماسي", "سفير"],
    "economic": ["economy", "اقتصاد", "stocks", "أسواق", "inflation", "تضخم", "oil prices", "أسعار النفط", "gdp", "مستثمر", "investor"],
    "military": ["security", "أمن", "military", "عسكري", "جيش", "army", "missile", "صاروخ", "weapon", "حرب", "war", "ceasefire", "هدنة", "attack", "هجوم", "قصف", "غارات"],
    "humanitarian": ["health", "صحة", "مرض", "disease", "فيروس", "virus", "outbreak", "لقاح", "vaccine", "إنساني", "humanitarian", "مساعدات"],
    "technology": ["technology", "تقنية", "تكنولوجيا", "ذكاء اصطناعي", "cyber", "سيبراني", "software", "مايكروسوفت"],
    "disasters": ["climate", "مناخ", "طقس", "weather", "flood", "فيضان", "زلزال", "earthquake", "heatwave", "كارثة"],
    "social": ["sports", "رياضة", "كرة قدم", "football", "مباراة", "championship", "بطولة", "اتحاد", "مجتمع", "society"],
    "breaking": ["breaking", "عاجل"],
}


def clean_text(value: str | None, limit: int = 5000) -> str:
    if not value:
        return ""
    text = html.unescape(str(value))
    text = _TAG_RE.sub(" ", text)
    text = _WS_RE.sub(" ", text).strip()
    return text[:limit]


def truncate(value: str | None, limit: int) -> str:
    return clean_text(value, limit)


def ensure_tz(dt: datetime | None) -> datetime | None:
    """Normalize to aware UTC. None stays None (Part 22 §5: a missing
    source timestamp must never be replaced by ingestion time)."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def parse_datetime(value) -> datetime | None:
    """Parse the many date shapes connectors emit.

    Returns None when the value is missing or unparseable — callers must
    store NULL (honest 'publication time unavailable'), never now().
    """
    if value is None:
        return None
    if isinstance(value, datetime):
        return ensure_tz(value)
    if isinstance(value, (list, tuple)):  # feedparser struct_time
        try:
            return datetime(*value[:6], tzinfo=timezone.utc)
        except Exception:
            return None
    s = str(value).strip()
    if not s:
        return None
    # GDELT: 20240101T120000Z
    for fmt in ("%Y%m%dT%H%M%SZ", "%Y%m%dT%H%M%S"):
        try:
            return datetime.strptime(s, fmt).replace(tzinfo=timezone.utc)
        except ValueError:
            pass
    iso = s.replace("Z", "+00:00")
    try:
        return ensure_tz(datetime.fromisoformat(iso))
    except ValueError:
        pass
    for fmt in ("%a, %d %b %Y %H:%M:%S %Z", "%a, %d %b %Y %H:%M:%S %z", "%Y-%m-%d %H:%M:%S"):
        try:
            return ensure_tz(datetime.strptime(s, fmt))
        except ValueError:
            continue
    return None


def canonical_url(url: str | None) -> str:
    if not url:
        return ""
    u = str(url).strip()
    try:
        p = urlparse(u)
        query = [(k, v) for k, v in parse_qsl(p.query) if k.lower() not in _TRACKING_PARAMS]
        host = (p.hostname or "").lower()
        netloc = host + (f":{p.port}" if p.port else "")
        u = urlunparse((p.scheme.lower() or "https", netloc, p.path or "/", p.params, urlencode(query), ""))
    except Exception:
        pass
    return u[:500]


_PUB_KEYS = ("published_at", "publishedAt", "published_parsed", "pubDate", "date", "seendate")
_UPD_KEYS = ("source_updated_at", "updated_at", "updatedAt", "updated_parsed", "updated")


def _first_present(raw: dict, keys) -> tuple[object, str | None]:
    for key in keys:
        value = raw.get(key)
        if value is not None and value != "":
            return value, key
    return None, None


def normalized_title_key(title: str | None) -> str:
    """Stable comparable form of a headline for dedup (Part 22 §4):
    lowercased, punctuation/diacritics dropped, whitespace collapsed,
    leading wire prefixes (عاجل/Breaking) removed."""
    text = html.unescape(title or "").lower().strip()
    text = re.sub(r"^((عاجل|breaking)\s*[:\-–—|]\s*)+", "", text)
    text = re.sub(r"[\u064b-\u0652]", "", text)  # Arabic harakat
    text = re.sub(r"[^\w\s\u0600-\u06ff]", " ", text, flags=re.UNICODE)
    text = _WS_RE.sub(" ", text).strip()
    return text[:300]


def title_fingerprint(title: str | None) -> str:
    return hashlib.sha256(normalized_title_key(title).encode("utf-8")).hexdigest()


def dedup_fingerprint(canonical_url: str | None, title: str | None) -> str:
    payload = f"{canonical_url or ''}|{normalized_title_key(title)}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def guess_language(text: str, default: str | None = None) -> str:
    if default:
        return default[:10]
    if text:
        arabic = len(_ARABIC_RE.findall(text))
        if arabic and arabic / max(len(text.strip()), 1) > 0.15:
            return "ar"
    return "en"


def guess_category_slug(text: str) -> str | None:
    low = f" {text.lower()} "
    for slug, keywords in _CATEGORY_KEYWORDS.items():
        if any(k in low for k in keywords):
            return slug
    return None


def is_breaking(text: str) -> bool:
    return guess_category_slug(text) == "breaking" or "عاجل" in text or "breaking" in text.lower()


def normalize_article(raw: dict, *, source_language: str | None = None,
                      country_code: str | None = None, title_field="title") -> dict | None:
    url = canonical_url(raw.get("url") or raw.get("link") or raw.get("canonical_url"))
    title = truncate(raw.get(title_field) or raw.get("title") or raw.get("headline"), 500)
    if not url or not title:
        return None
    summary = clean_text(raw.get("summary") or raw.get("description") or raw.get("excerpt"), 5000) or None
    content = clean_text(raw.get("content") or raw.get("body") or raw.get("text"), 20000) or summary
    lang = guess_language(f"{title} {summary or ''}", raw.get("language") or source_language)
    combined = f"{title} {summary or ''}"
    slug = raw.get("category_slug") or guess_category_slug(combined)
    # Part 22 §5: keep the publication time, its update time and the
    # provenance of each. Missing published_at stays None (never now());
    # an 'updated' stamp is used as published only as a last resort and
    # is labelled 'feed_updated' so the UI can say so honestly.
    pub_value, _ = _first_present(raw, _PUB_KEYS)
    published_at = parse_datetime(pub_value)
    published_source = raw.get("published_at_source")
    upd_value, _ = _first_present(raw, _UPD_KEYS)
    source_updated_at = parse_datetime(upd_value)
    if published_at is None and source_updated_at is not None:
        published_at, source_updated_at = source_updated_at, None
        published_source = published_source or "feed_updated"
    elif published_at is not None:
        published_source = published_source or "feed_published"
    return {
        "kind": "article",
        "title": title,
        "summary": summary,
        "content": content,
        "url": url,
        "language": lang,
        "author": truncate(raw.get("author") or raw.get("creator"), 255) or None,
        "published_at": published_at,
        "published_at_source": published_source,
        "source_updated_at": source_updated_at,
        "country_code": (raw.get("country_code") or country_code or "")[:3].upper() or None,
        "category_slug": slug if slug != "breaking" else None,
        "is_breaking": bool(raw.get("is_breaking")) or is_breaking(combined),
        "media": raw.get("media") or [],
        "raw": raw,
    }


def normalize_social(raw: dict, *, platform: str, source_language: str | None = None,
                     country_code: str | None = None) -> dict | None:
    url = canonical_url(raw.get("url") or raw.get("permalink") or raw.get("link"))
    text = clean_text(raw.get("post_text") or raw.get("text") or raw.get("title")
                      or raw.get("description"), 10000)
    platform_id = truncate(raw.get("platform_id") or raw.get("id_str") or raw.get("id"), 100)
    account = truncate(raw.get("account_name") or raw.get("author") or raw.get("channelTitle"), 255)
    if not url or not platform_id or (not text and not account):
        return None
    pub_value, _ = _first_present(
        raw, ("published_at", "created_at", "created_utc", "publishedAt"))
    published_at = parse_datetime(pub_value)
    return {
        "kind": "social",
        "platform": platform[:50],
        "platform_id": platform_id,
        "account_name": account or platform,
        "account_id": truncate(raw.get("account_id"), 100) or None,
        "post_text": text or None,
        "url": url,
        "published_at": published_at,
        "published_at_source": raw.get("published_at_source")
        or ("provider" if published_at is not None else None),
        "language": guess_language(text, raw.get("language") or source_language),
        "country_code": (raw.get("country_code") or country_code or "")[:3].upper() or None,
        "engagement": raw.get("engagement") or {},
        "hashtags": raw.get("hashtags") or [],
        "media_urls": raw.get("media_urls") or [],
        "raw": raw,
    }
