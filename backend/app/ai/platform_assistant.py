"""Batch 82: deterministic platform-aware assistant (no LLM required).

Answers questions ABOUT the ABBAD INTEL platform (sources, counts,
status, how to use each page) and common news briefings directly from
live database queries — so the dashboard chat works on the free tier
today with no API key. When an LLM provider is configured, chat()
routes to the model over retrieved evidence + context_text() and this
module is only the fallback. Every number comes from a live query;
nothing is invented.
"""

import re
import unicodedata
from datetime import datetime, timedelta, timezone
from typing import Optional  # Batch 87

from sqlalchemy import and_, func, or_, select  # Batch 87: +and_/or_ for country scan
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Camera, Country, NewsArticle, NewsSource

def _is_arabic_text(text: str) -> bool:
    return any("\u0600" <= ch <= "\u06ff" for ch in (text or ""))


def _pick(ar: bool, arabic: str, english: str) -> str:
    return arabic if ar else english

# ---- Batch 87: Arabic normalization + country news digest ----
# Query-side tokenize() already folds همزة forms (إيران→ايران), but the DB
# text was never folded, so «اخبار ايران» found ZERO rows on a database full
# of «إيران» articles (reproduced locally). The assistant now (a) detects the
# country from normalized aliases, (b) answers from an indexed
# country_id+published_at query, and (c) falls back to a normalized
# recent-title scan — instant and helpful even with no LLM configured.
_AR_FOLD = str.maketrans({"إ": "ا", "أ": "ا", "آ": "ا", "ٱ": "ا", "ة": "ه", "ى": "ي", "ؤ": "و", "ئ": "ي", "ـ": ""})


def _norm_ar(text: str) -> str:
    t = unicodedata.normalize("NFC", text or "")
    t = "".join(ch for ch in t if not ("\u064b" <= ch <= "\u0652" or ch == "\u0670"))
    return re.sub(r"\s+", " ", t.translate(_AR_FOLD).lower()).strip()


_COUNTRY_ALIASES: dict[str, list[str]] = {
    "YE": ["اليمن", "yemen"], "IR": ["ايران", "إيران", "iran", "persia"],
    "US": ["امريكا", "أمريكا", "الولايات المتحدة", "united states", "usa", "america"],
    "GB": ["بريطانيا", "انجلترا", "britain", "england", "united kingdom"],
    "RU": ["روسيا", "russia"], "CN": ["الصين", "china"],
    "IL": ["اسرائيل", "إسرائيل", "israel"], "PS": ["فلسطين", "palestine"],
    "LB": ["لبنان", "lebanon"], "SY": ["سوريا", "syria"],
    "IQ": ["العراق", "iraq"], "TR": ["تركيا", "turkey"],
    "SA": ["السعودية", "المملكة العربية السعودية", "saudi arabia", "saudi"],
    "AE": ["الامارات", "الإمارات", "uae", "emirates"],
    "EG": ["مصر", "egypt"], "JO": ["الاردن", "الأردن", "jordan"],
    "QA": ["قطر", "qatar"], "KW": ["الكويت", "kuwait"], "OM": ["عمان", "oman"],
    "FR": ["فرنسا", "france"], "DE": ["المانيا", "ألمانيا", "germany"],
    "IN": ["الهند", "india"], "PK": ["باكستان", "pakistan"],
    "AF": ["افغانستان", "أفغانستان", "afghanistan"],
    "UA": ["اوكرانيا", "أوكرانيا", "ukraine"],
    "KR": ["كوريا الجنوبية", "كوريا", "korea"], "JP": ["اليابان", "japan"],
    "AU": ["استراليا", "أستراليا", "australia"], "BR": ["البرازيل", "brazil"],
    "IT": ["ايطاليا", "إيطاليا", "italy"], "ES": ["اسبانيا", "إسبانيا", "spain"],
    "SD": ["السودان", "sudan"], "LY": ["ليبيا", "libya"],
    "DZ": ["الجزائر", "algeria"], "MA": ["المغرب", "morocco"],
    "TN": ["تونس", "tunisia"], "SO": ["الصومال", "somalia"],
    "ET": ["اثيوبيا", "إثيوبيا", "ethiopia"],
}


def _country_code_in_text(nmsg: str, extra_names=None) -> Optional[str]:
    """Longest normalized alias contained in the normalized message wins."""
    best, best_len = None, 0
    candidates = []
    for code, names in _COUNTRY_ALIASES.items():
        for nm in names:
            candidates.append((code, _norm_ar(nm)))
    for code, nm in (extra_names or []):
        if nm:
            candidates.append((code, _norm_ar(nm)))
    for code, nn in candidates:
        if nn and len(nn) > best_len and nn in nmsg:
            best, best_len = code, len(nn)
    return best


async def _resolve_country(session: AsyncSession, msg: str):
    """(code, country_id, display_ar, display_en, normalized_aliases)."""
    nmsg = _norm_ar(msg)
    rows = []
    try:
        rows = (await session.execute(
            select(Country.id, Country.code, Country.name_ar, Country.name_en))).all()
    except Exception:
        rows = []
    extra = []
    for r in rows:
        if r[2]:
            extra.append((r[1], r[2]))
        if r[3]:
            extra.append((r[1], r[3]))
    code = _country_code_in_text(nmsg, extra)
    if not code:
        return None, None, "", "", []
    cid, dar, den = None, "", ""
    for r in rows:
        if r[1] == code:
            cid, dar, den = r[0], r[2] or "", r[3] or ""
            break
    aliases = {_norm_ar(a) for a in _COUNTRY_ALIASES.get(code, [])}
    if dar:
        aliases.add(_norm_ar(dar))
    if den:
        aliases.add(_norm_ar(den))
    if not dar:
        dar = next((a for a in _COUNTRY_ALIASES.get(code, []) if _is_arabic_text(a)), code)
    if not den:
        den = next((a for a in _COUNTRY_ALIASES.get(code, []) if not _is_arabic_text(a)), code)
    return code, cid, dar, den, sorted(aliases)


def _rel_time(dt, ar: bool) -> str:
    if dt is None:
        return ""
    try:
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        mins = int((datetime.now(timezone.utc) - dt).total_seconds() // 60)
    except Exception:
        return ""
    if mins < 1:
        return "الآن" if ar else "now"
    if mins < 60:
        return f"قبل {mins} دقيقة" if ar else f"{mins}m ago"
    hours = mins // 60
    if hours < 48:
        if ar:
            return "قبل ساعة" if hours == 1 else ("قبل ساعتين" if hours == 2 else f"قبل {hours} ساعة")
        return f"{hours}h ago"
    days = hours // 24
    if days < 14:
        if ar:
            return "قبل يوم" if days == 1 else ("قبل يومين" if days == 2 else f"قبل {days} أيام")
        return f"{days}d ago"
    return dt.strftime("%Y-%m-%d")


_ART_COLS = (NewsArticle.id, NewsArticle.title, NewsArticle.summary, NewsArticle.url,
             NewsArticle.published_at, NewsArticle.created_at)


async def _recent_country(session: AsyncSession, *, code: str, country_id,
                          aliases_norm: list, limit: int = 5) -> list:
    """Freshest stories for a country: indexed country_id query first, then a
    normalized scan of the last 7 days (covers articles whose country_id was
    never filled by the geo pipeline). Columns-only select (no content)."""
    found: list[dict] = []
    seen: set = set()

    def _add(rows):
        for r in rows:
            if r[0] in seen:
                continue
            seen.add(r[0])
            # r: id,title,summary,url,published_at,created_at,source_name
            found.append({"id": r[0], "title": r[1] or "", "summary": r[2] or "",
                          "url": r[3] or "", "published_at": r[4], "created_at": r[5],
                          "source": r[6] or ""})

    order = [NewsArticle.published_at.desc().nulls_last(),
             NewsArticle.created_at.desc(), NewsArticle.id.desc()]
    base = select(*_ART_COLS, NewsSource.name).outerjoin(
        NewsSource, NewsArticle.source_id == NewsSource.id)
    try:
        if country_id:
            stmt = base.where(NewsArticle.country_id == country_id).order_by(*order).limit(limit)
            _add((await session.execute(stmt)).all())
        if len(found) < limit:
            cutoff = datetime.now(timezone.utc) - timedelta(days=7)
            stmt = (base.where(or_(NewsArticle.published_at >= cutoff,
                                    and_(NewsArticle.published_at.is_(None),
                                         NewsArticle.created_at >= cutoff)))
                    .order_by(*order).limit(400))
            cands = (await session.execute(stmt)).all()
            code_low = (code or "").lower()
            for r in cands:
                if len(found) >= limit:
                    break
                hay = _norm_ar(f"{r[1] or ''} {(r[2] or '')[:200]}")
                if any(a and a in hay for a in aliases_norm) or \
                        (code_low and re.search(rf"\b{re.escape(code_low)}\b", hay)):
                    _add([r])
    except Exception:
        pass
    return found[:limit]




async def _count(session: AsyncSession, stmt) -> int:
    try:
        return int((await session.execute(stmt)).scalar_one() or 0)
    except Exception:
        return 0


async def _counts(session: AsyncSession) -> dict:
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(hours=24)
    total = await _count(session, select(func.count(NewsSource.id)))
    active = await _count(session, select(func.count(NewsSource.id)).where(NewsSource.is_active.is_(True)))
    by_type: dict[str, int] = {}
    try:
        rows = (await session.execute(
            select(NewsSource.type, func.count(NewsSource.id)).group_by(NewsSource.type)
        )).all()
        by_type = {str(t): int(c) for t, c in rows}
    except Exception:
        pass
    articles_24h = await _count(session, select(func.count(NewsArticle.id)).where(
        NewsArticle.created_at >= cutoff))
    yemen_24h = await _count(session, select(func.count(NewsArticle.id))
                             .join(Country, NewsArticle.country_id == Country.id)
                             .where(Country.code == "YE", NewsArticle.created_at >= cutoff))
    cameras = await _count(session, select(func.count(Camera.id)))
    return {"total": total, "active": active, "by_type": by_type,
            "articles_24h": articles_24h, "yemen_24h": yemen_24h, "cameras": cameras}


async def context_text(session: AsyncSession) -> str:
    """One-paragraph live platform snapshot for LLM prompts."""
    try:
        c = await _counts(session)
        bt = c["by_type"]
        return (f"Platform snapshot — news sources: {c['active']}/{c['total']} active "
                f"(rss {bt.get('rss', 0)}, telegram_web {bt.get('telegram_web', 0)}, "
                f"youtube_rss {bt.get('youtube_rss', 0)}, json {bt.get('json', 0)}, "
                f"gdelt {bt.get('gdelt', 0)}); articles last 24h: {c['articles_24h']} "
                f"(Yemen: {c['yemen_24h']}); cameras registered: {c['cameras']}.")
    except Exception:
        return ""


async def _recent(session: AsyncSession, *, yemen: bool = False,
                  breaking_first: bool = False, limit: int = 5):
    """Return (titles, citations) for the freshest articles."""
    stmt = select(NewsArticle.id, NewsArticle.title, NewsArticle.summary, NewsArticle.url, NewsArticle.published_at, NewsArticle.created_at)  # Batch 87: columns only
    if yemen:
        stmt = stmt.join(Country, NewsArticle.country_id == Country.id).where(Country.code == "YE")
    if breaking_first:
        stmt = stmt.order_by(NewsArticle.is_breaking.desc(), NewsArticle.published_at.desc().nulls_last(), NewsArticle.created_at.desc())
    else:
        stmt = stmt.order_by(NewsArticle.published_at.desc().nulls_last(), NewsArticle.created_at.desc())  # Batch 87: published_at index (was created_at-only sort)
    main_stmt = stmt.limit(limit)
    try:
        rows = (await session.execute(main_stmt)).all()  # Batch 87: multi-column Row (scalars() returned ids only)
    except Exception:
        return [], []
    if yemen and len(rows) < 3:
        # Fallback recall: keyword match on title/summary.
        try:
            like_stmt = select(NewsArticle.id, NewsArticle.title, NewsArticle.summary, NewsArticle.url, NewsArticle.published_at, NewsArticle.created_at).where(
                NewsArticle.title.ilike("%يمن%") | NewsArticle.title.ilike("%Yemen%") |
                NewsArticle.summary.ilike("%يمن%") | NewsArticle.summary.ilike("%Yemen%")
            ).order_by(NewsArticle.published_at.desc().nulls_last(), NewsArticle.created_at.desc()).limit(limit)
            extra = (await session.execute(like_stmt)).all()  # Batch 87
            seen = {r.id for r in rows}
            rows = list(rows) + [r for r in extra if r.id not in seen][: limit - len(rows)]
        except Exception:
            pass
    titles, cites = [], []
    for r in rows:
        titles.append(r.title or "")
        cites.append({"kind": "article", "title": r.title or "",
                      "snippet": (r.summary or "")[:300], "url": r.url or ""})
    return titles, cites


_LLM_HINT_AR = ("ملاحظة: لتفعيل نموذج ذكاء اصطناعي مولّد بالكامل (إجابات حرة ذكية)، أضف في بيئة الخادم "
                "OPENAI_API_KEY أو OPENAI_BASE_URL (OpenRouter/Groq مجاناً) مع AI_PROVIDER=openai-compatible ثم أعد تشغيل الخادم — "
                "ستجيب المحادثة من النموذج مع بقاء نفس أدلة قاعدة البيانات.")
_LLM_HINT_EN = ("Note: to enable a full generative AI model, set OPENAI_API_KEY (or OPENAI_BASE_URL for a free "
                "OpenRouter/Groq model) with AI_PROVIDER=openai-compatible in the server environment and restart — "
                "chat will then answer from the model, grounded in the same database evidence.")


def _hint(ar: bool, llm_configured: bool) -> str:
    return "" if llm_configured else ("\n" + (_LLM_HINT_AR if ar else _LLM_HINT_EN))


# (keywords, arabic, english) — order matters: most specific first.
_PAGE_HELP = [
    (["json", "جيسون"],
     "صفحة «مصادر JSON» (القائمة ← القيادة والأنظمة ← مصادر JSON): مصادر بصيغة JSON منظمة تُجلب دورياً وتُحوّل إلى أخبار. الافتراضية المزروعة حالياً: زلازل USGS العالمية وHacker News (مواضيع اليمن). لإضافة أي API عام: زر «مصدر JSON جديد» وحدد الرابط ومسار السجلات (مثل $.articles) وحقول العنوان والرابط والتاريخ.",
     "The JSON Sources page (menu → Command & Systems → JSON Sources): structured JSON feeds fetched periodically and turned into news. Seeded defaults: USGS global earthquakes and Hacker News (Yemen stories). Add any public API via “New JSON source” with its URL, record path (e.g. $.articles) and title/URL/date fields."),
    (["كامير", "camera", "cctv"],
     "صفحة «المراقبة» (الكاميرات): بث مباشر من كاميرات مفتوحة المصدر حول العالم (هونغ كونغ، كاليفورنيا الأمريكية CJIS وغيرها) مع لقطات فورية وخريطة مواقع. جرّب أيضاً لوحة الأحداث Figures على الخريطة في مركز القيادة.",
     "The Cameras page: live streams from open-data cameras worldwide (Hong Kong TD, Caltrans CJIS and more) with snapshots and a location map. The operations dashboard map also plots live camera points."),
    (["خريطة", "قيادة", "لوحة العملي", "dashboard", "ops center"],
     "«مركز القيادة» هو لوحة العمليات: خريطة حية عالمية بنقاط الأخبار والكاميرات والأحداث، شريط قيادة علوي بإحصاءات وساعة ZULU، ألواح جانبية (أخبار/كاميرات/أحداث/تنبيهات — مفاتيح 1-4)، وشريط عناوين مباشر أسفل. انقر أي نقطة لفتح بطاقة الخبر مع الترجمة العربية الفورية.",
     "The Operations Dashboard is the live map: global news/camera/event points, a top command bar with stats and ZULU clock, side panels (news/cameras/events/alerts — keys 1-4), and a bottom headline ticker. Click any point for the story card with instant Arabic translation."),
    (["ترجم", "translate", "translation"],
     "الترجمة التلقائية: العناوين والملخصات الإنجليزية تُترجم للعربية تلقائياً عبر مزوّد ترجمة آلي مجاني (MyMemory + Google) وتُحفظ في الخادم. داخل بطاقة أي خبر على الخريطة ستظهر الترجمة فور فتحها حتى لو لم تكن مخزّنة بعد. الشريط العاجل يظهر بالعربية أولاً دائماً.",
     "Auto-translation: English headlines/summaries are translated to Arabic automatically via a free MT provider (MyMemory + Google) and stored server-side. Any map news popup also translates on open if not stored yet. The breaking ticker always prefers Arabic."),
    (["مصدر", "sources", "أضيف مصدر", "اضافة مصدر", "أضف مصدر"],
     "صفحة «المصادر» (القيادة والأنظمة): كل مصادر الأخبار (RSS/تيليغرام/يوتيوب/JSON...) مع بحث فوري وفلتر نوع وترقيم صفحات. يمكنك إضافة مصدر يدوياً (نوع+رابط)، أو تعديل/تعطيل/حذف أي مصدر، أو جلب فوري بزر «جمع». تُزرع المصادر الافتراضية تلقائياً عند تشغيل الخادم.",
     "The Sources page (Command & Systems): all news sources (RSS/Telegram/YouTube/JSON...) with instant search, type filter and paging. Add a source manually (type + URL), edit/disable/delete any source, or collect instantly with the Collect button. Default sources are seeded automatically when the backend boots."),
    (["مستخدم", "حساب", "تسجيل", "users", "account", "register"],
     "إدارة المستخدمين (القيادة والأنظمة ← إدارة المستخدمين): حسابات المنصة وأدوارها وصلاحياتها. التسجيلات الجديدة تتطلب موافقة مسؤول قبل أول دخول، ويمكن فرض تغيير كلمة المرور عند أول دخول. إعدادات حسابك ولغته وثيمه من صفحة «الإعدادات».",
     "User Management (Command & Systems → Users): platform accounts, roles and permissions. New registrations need administrator approval before first login, and a password change can be forced at first login. Your own profile, language and theme live in Settings."),
    (["تقرير", "reports"],
     "صفحة «التقارير»: تقارير استخباراتية مجمّعة من الأخبار المخزّنة مع تصدير (PDF/Word/Excel حسب توفر الإعداد). تُبنى من المحتوى الفعلي في قاعدة البيانات.",
     "The Reports page: intelligence reports compiled from stored news with export (PDF/Word/Excel where configured). Built from real database content."),
    (["أحداث", "events", "خط زمني", "timeline"],
     "صفحتا «الأحداث» و«الخط الزمني»: أحداث مجمّعة تلقائياً من الأخبار المتشابهة (نظام تجميع يعمل دورياً بلا نموذج ذكاء — استخراج الكيانات والتجميع الزمني). كل حدث يضم أخباره ومصادره ووقته المعتمد. قد تظهر القوائم فارغة لبعض الوقت حتى تتراكم التجميعات الأولى بعد أي إعادة ضبط.",
     "The Events and Timeline pages: events auto-clustered from similar stories (a periodic deterministic pipeline — entity extraction + time clustering, no LLM needed). Each event groups its articles, sources and verified time. Lists can be empty for a while until the first clusters accumulate."),
    (["ذكاء", "ai center", "نماذج", "ai jobs"],
     "«مركز الذكاء الاصطناعي»: مهام الخلفية (ترجمة، استخراج كيانات، تجميع أحداث، تلخيص، ادعاءات) وحالة المزوّدين. الترجمة تعمل بمزوّد keyless-mt المجاني. التلخيص والتحليل العميق يتطلبان مفتاح نموذج (OPENAI_API_KEY أو متوافق معه عبر OPENAI_BASE_URL) في بيئة الخادم.",
     "The AI Center: background jobs (translation, entity extraction, event clustering, summarization, claims) and provider status. Translation runs on the free keyless-mt provider. Summarization/deep analysis need a model key (OPENAI_API_KEY or an OpenAI-compatible base URL) in the server environment."),
    (["بث", "live", "قنوات مباشر", "تلفزي"],
     "صفحة «البث المباشر»: قنوات إخبارية حية (يوتيوب) عربية وعالمية، إضافة لقنوات يوتيوب المُغذاة كمصادر أخبار في صفحة المصادر.",
     "The Live TV page: live news channels (YouTube), Arabic and world — plus the YouTube channels also seeded as news sources on the Sources page."),
    (["اجتماعي", "social", "تويتر", "فيسبوك", "twitter", "facebook"],
     "صفحة «مراقبة منصات التواصل الاجتماعي»: منشورات من قنوات تيليغرام ويوتيوب العامة (بلا مفتاح وتعمل الآن). منصات X وReddit وفيسبوك الأصلية تتطلب مفاتيح API رسمية (X_BEARER_TOKEN وغيرها في بيئة الخادم) وتظهر في الأعلى بحالة التهيئة — بدون مفاتيح تظهر «غير مهيأة» دون أن تعطل بقية المنصة.",
     "The Social Monitoring page: posts from public Telegram and YouTube channels (keyless, working now). Native X, Reddit and Facebook need official API keys (X_BEARER_TOKEN etc. in the server environment) and show their setup status at the top — unconfigured ones never break the rest of the platform."),
    (["بحث", "search"],
     "البحث: Ctrl+K أو زر البحث في الأعلى للبحث الشامل الفوري في الأخبار، وصفحة «بحث متقدم» للبحث الذكي (كلمات/كيانات/أحداث/كاميرات...) مع فلاتر دولة ونوع ونطاق زمني.",
     "Search: Ctrl+K or the top search button for instant global news search, and the Advanced Search page for smart search (keywords/entities/events/cameras...) with country, type and time-range filters."),
    (["إشعار", "notifications", "تنبيه"],
     "الإشعارات: جرس التنبيهات في الشريط العلوي/القائمة يعرض العدد غير المقروء، وصفحة «الإشعارات» تجمع تنبيهات القواعد المراقبة (Monitoring Rules) عند تحقق شروطها في الأخبار الواردة.",
     "Notifications: the bell in the topbar/menu shows the unread count, and the Notifications page collects monitoring-rule alerts when their conditions match incoming news."),
    (["إعدادات", "settings", "اللغة", "الوضع الليلي"],
     "صفحة «الإعدادات»: لغة الواجهة (عربية/إنجليزية)، الثيم فاتح/داكن، بيانات حسابك وكلمة المرور وتفضيلات العرض.",
     "Settings: interface language (Arabic/English), light/dark theme, your account data, password and display preferences."),
    (["تهديد", "threat"],
     "صفحة «تقييم التهديدات»: الأخبار مرتبة بدرجة التهديد (شريط ملوّن حسب الخطورة في بطاقات الخريطة والموجز). الدرجات مخزنة في قاعدة البيانات من التحليل الآلي — اسألني أيضاً: «أعلى الأخبار تهديداً اليوم».",
     "The Threat Assessment page: news ranked by threat score (color strip on map/feed cards). Scores are stored in the database from automatic analysis — also ask me: “highest-threat news today”."),
]


async def answer(session: AsyncSession, message: str, evidence: list,
                 *, llm_configured: bool = False) -> tuple:
    """Platform-aware answer. Returns (text_or_None, extra_citations, handled);
    handled=True means a specific platform/news intent matched. Never raises."""
    ar = _is_arabic_text(message)
    low = (message or "").lower()
    msg = message or ""
    extra: list[dict] = []
    try:
        # Greeting / help (short messages only, so «السلام في اليمن» news asks survive)
        greet = ["مرحبا", "أهلا", "اهلا", "هلا", "سلام", "السلام عليكم", "صباح الخير", "مساء الخير", "هاي", "hello", "hey", "مساعدة", "ساعدني",  # Batch 86: +سلام family
                 "ماذا تستطيع", "ما الذي يمكنك", "من أنت", "من انت", "who are you", "help"]
        if len(msg.strip()) <= 45 and any(g in low or g in msg for g in greet):
            text = _pick(ar,
                         "مرحباً بك في عبّاد إنتل. أستطيع مساعدتك في:\n"
                         "• آخر أخبار اليمن أو العالم أو العاجل الآن\n"
                         "• إحصاءات المنصة: عدد المصادر والأخبار والكاميرات وحالة النظام\n"
                         "• شرح أي صفحة وكيف تستخدمها (المصادر، JSON، الكاميرات، التقارير...)\n"
                         "• البحث في أخبار المنصة عن أي موضوع\n"
                         "جرّب: «ما آخر أخبار اليمن؟» أو «كم مصدر أخبار لديك؟» أو «أعلى الأخبار تهديداً اليوم».",
                         "Welcome to ABBAD INTEL. I can help with:\n"
                         "• Latest Yemen, world or breaking news right now\n"
                         "• Platform stats: sources, articles, cameras, system status\n"
                         "• Explaining any page and how to use it (Sources, JSON, Cameras, Reports...)\n"
                         "• Searching the platform's news on any topic\n"
                         "Try: “latest Yemen news?” or “how many news sources do you have?” or “highest-threat news today”.")
            return text + _hint(ar, llm_configured), extra, True

        # Counts: sources
        if any(k in msg for k in ["كم مصدر", "عدد المصادر", "كم عندك مصدر", "كم لديك مصدر"]) or \
           any(k in low for k in ["how many sources", "source count"]):
            c = await _counts(session)
            bt = c["by_type"]
            text = _pick(ar,
                         f"لدى المنصة {c['total']} مصدر أخبار مسجلاً ({c['active']} نشطاً الآن).\n"
                         f"التوزيع: RSS ‏{bt.get('rss', 0)} · تيليغرام ‏{bt.get('telegram_web', 0)} · يوتيوب ‏{bt.get('youtube_rss', 0)} · JSON ‏{bt.get('json', 0)} · GDELT ‏{bt.get('gdelt', 0)} · أخرى ‏{max(0, c['total'] - sum(bt.values()))}.\n"
                         f"أخبار آخر 24 ساعة: {c['articles_24h']} (منها يمنية {c['yemen_24h']}). تفاصيل كل مصدر وحالته في صفحة «المصادر».",
                         f"The platform has {c['total']} registered news sources ({c['active']} active now).\n"
                         f"Breakdown: RSS {bt.get('rss', 0)} · Telegram {bt.get('telegram_web', 0)} · YouTube {bt.get('youtube_rss', 0)} · JSON {bt.get('json', 0)} · GDELT {bt.get('gdelt', 0)}.\n"
                         f"Articles in the last 24h: {c['articles_24h']} (Yemen: {c['yemen_24h']}). Per-source details and health are on the Sources page.")
            return text, extra, True

        # Counts: articles
        if any(k in msg for k in ["كم خبر", "عدد الأخبار", "كم مقال", "كم خبرا"]) or \
           any(k in low for k in ["how many articles", "how many news"]):
            c = await _counts(session)
            text = _pick(ar,
                         f"في قاعدة بيانات المنصة أخبار كثيرة متراكمة عبر الزمن، وآخر 24 ساعة وحدها شهدت {c['articles_24h']} خبراً جديداً (منها {c['yemen_24h']} مرتبطاً باليمن). تصفحها من «الأخبار» أو تبويب اليمن فيها، وفلترها بالدولة أو النوع أو التاريخ.",
                         f"The database holds a large accumulated archive, and the last 24 hours alone added {c['articles_24h']} articles ({c['yemen_24h']} Yemen-related). Browse them under News or its Yemen tab, filtered by country, type or date.")
            return text, extra, True

        # Status / health
        if any(k in msg for k in ["حالة المنصة", "حالة النظام", "حالة الموقع", "هل المنصة تعمل", "هل تعمل المنصة"]) or \
           any(k in low for k in ["health", "platform status", "system status"]):
            c = await _counts(session)
            text = _pick(ar,
                         f"المنصة تعمل الآن. المصادر النشطة {c['active']} من {c['total']}، وأخبار آخر 24 ساعة {c['articles_24h']}، والكاميرات المسجلة {c['cameras']}.\n"
                         "الترجمة العربية تعمل عبر المزوّد المجاني keyless-mt. " +
                         ("نموذج الذكاء الاصطناعي الكامل مهيأ أيضاً." if llm_configured else "وضع المحادثة الحالي: مساعد منصة حتمي من بيانات حية (بدون نموذج مولّد)."),
                         f"The platform is up. Active sources {c['active']} of {c['total']}, articles in the last 24h {c['articles_24h']}, registered cameras {c['cameras']}.\n"
                         "Arabic translation runs on the free keyless-mt provider. " +
                         ("A full AI model is also configured." if llm_configured else "Current chat mode: deterministic platform assistant over live data (no generative model)."))
            return text + _hint(ar, llm_configured), extra, True

        # Batch 87: country news digest (indexed + normalized fallback).
        _nmsg = _norm_ar(msg)
        _news_kw = any(k in _nmsg for k in ["خبر", "اخبار", "احدث", "اخر", "عاجل", "جديد", "اليوم", "تطورات"]) or \
            any(k in low for k in ["news", "breaking", "latest", "today"])
        if _news_kw or len(msg.split()) <= 3:
            _code, _cid, _dar, _den, _aliases = await _resolve_country(session, msg)
            if _code:
                if _code == "YE":
                    # Batch 87: Yemen keeps its established _recent path
                    # (country join + keyword recall fallback).
                    _titles, _cites = await _recent(session, yemen=True, limit=5)
                    if _titles:
                        extra.extend(_cites)
                        _body = "\n".join(f"{_i}. {_x}" for _i, _x in enumerate(_titles, 1))
                        _text = _pick(ar, f"أحدث أخبار اليمن في المنصة الآن:\n{_body}",
                                      f"Latest Yemen news on the platform right now:\n{_body}")
                        return _text + _hint(ar, llm_configured), extra, True
                    _items = []
                else:
                    _items = await _recent_country(session, code=_code, country_id=_cid,
                                                   aliases_norm=_aliases, limit=5)
                _cname = _dar if ar else _den
                if _items:
                    for _it in _items:
                        extra.append({"kind": "article", "title": _it["title"],
                                      "snippet": (_it["summary"] or "")[:300], "url": _it["url"],
                                      "published_at": (_it["published_at"] or _it["created_at"]).isoformat() if (_it["published_at"] or _it["created_at"]) else None})
                    _lines = []
                    for _i, _it in enumerate(_items, 1):
                        _meta = _rel_time(_it["published_at"] or _it["created_at"], ar)
                        _suffix = (f" — {_meta}" if _meta else "") + (f" · {_it['source']}" if _it["source"] else "")
                        _lines.append(f"{_i}. {_it['title']}{_suffix}")
                    _body = "\n".join(_lines)
                    text = _pick(ar, f"أحدث أخبار {_cname} في المنصة الآن:\n{_body}",
                                 f"Latest {_cname} news on the platform right now:\n{_body}")
                else:
                    _t, _cites = await _recent(session, limit=3)
                    extra.extend(_cites)
                    if _t:
                        _bonus_ar = "\nأحدث الأخبار عموماً الآن:\n" + "\n".join(f"{_i}. {_x}" for _i, _x in enumerate(_t, 1))
                        _bonus_en = "\nFreshest headlines overall:\n" + "\n".join(f"{_i}. {_x}" for _i, _x in enumerate(_t, 1))
                    else:
                        _bonus_ar = _bonus_en = ""
                    text = _pick(ar,
                                 f"لا توجد أخبار مخزّنة عن {_cname} في الأيام الأخيرة — تغذياتها تعمل وستظهر فور وصولها.{_bonus_ar}",
                                 f"No stories about {_cname} are stored from the last few days — its feeds are running.{_bonus_en}")
                return text + _hint(ar, llm_configured), extra, True

        # How-to / page help (specific pages first)
        for keys, ar_text, en_text in _PAGE_HELP:
            if any(k in low or k in msg for k in keys):
                text = ar_text if ar else en_text
                if keys[0] == "كامير" or "camera" in keys:
                    try:
                        cams = await _count(session, select(func.count(Camera.id)))
                        text += _pick(ar, f"\nالكاميرات المسجلة حالياً في قاعدة البيانات: {cams}.",
                                      f"\nRegistered cameras currently in the database: {cams}.")
                    except Exception:
                        pass
                return text + _hint(ar, llm_configured), extra, True

        # Yemen news briefing
        if "يمن" in msg or "yemen" in low:
            titles, cites = await _recent(session, yemen=True, limit=5)
            extra.extend(cites)
            if titles:
                body = "\n".join(f"{i}. {t}" for i, t in enumerate(titles, 1))
                text = _pick(ar, f"أحدث أخبار اليمن في المنصة الآن:\n{body}",
                             f"Latest Yemen news on the platform right now:\n{body}")
            else:
                text = _pick(ar, "لا توجد أخبار يمنية حديثة مخزّنة في هذه اللحظة — تغذيات اليمن تعمل (تجري جلبها دورياً)، وستظهر فور وصولها في تبويب «اليمن» بصفحة الأخبار.",
                             "No fresh Yemen stories are stored at this moment — the Yemen feeds are running (collected periodically) and items will appear in the Yemen tab of the News page as they arrive.")
            return text, extra, True

        # Breaking / latest
        if any(k in msg for k in ["عاجل", "آخر الأخبار", "اخر الاخبار", "أحدث الأخبار", "احدث الاخبار"]) or \
           any(k in _norm_ar(msg) for k in ["اخبار العالم", "اخبار اليوم", "اخر اخبار", "احدث اخبار"]) or \
           any(k in low for k in ["breaking", "latest news", "world news"]):  # Batch 87
            titles, cites = await _recent(session, breaking_first=True, limit=5)
            extra.extend(cites)
            if titles:
                body = "\n".join(f"{i}. {t}" for i, t in enumerate(titles, 1))
                text = _pick(ar, f"أحدث/أعجل الأخبار الآن:\n{body}",
                             f"Latest/breaking news right now:\n{body}")
            else:
                text = _pick(ar, "لا توجد أخبار حديثة مخزّنة في هذه اللحظة.", "No recent news is stored at this moment.")
            return text, extra, True
    except Exception:
        pass

    # Fallback: extractive digest over retrieved evidence (never fabricated).
    arts = [e for e in (evidence or []) if isinstance(e, dict) and e.get("kind") == "article"][:5]
    if arts:
        lines = [_pick(ar, "من قاعدة بيانات المنصة عن موضوعك:", "From the platform database on your topic:")]
        for i, e in enumerate(arts, 1):
            lines.append(f"{i}. {e.get('title', '')}")
            snip = (e.get("snippet") or "").strip()
            if snip:
                lines.append(f"   {snip[:180]}")
        lines.append(_pick(ar,
                           "اسألني أيضاً عن أخبار اليمن، أو عدد المصادر، أو حالة المنصة، أو شرح أي صفحة.",
                           "Ask me also about Yemen news, source counts, platform status, or any page guide."))
        return "\n".join(lines) + _hint(ar, llm_configured), extra, True

    _nmsg_fb = _norm_ar(msg)
    if any(k in _nmsg_fb for k in ["خبر", "اخبار", "عاجل", "احدث", "اخر", "جديد"]) or \
            any(k in low for k in ["news", "breaking", "latest"]):
        _titles, _cites = await _recent(session, limit=5)
        if _titles:
            extra.extend(_cites)
            _body = "\n".join(f"{_i}. {_t}" for _i, _t in enumerate(_titles, 1))
            _text = _pick(ar,
                          f"لم أجد نتائج مطابقة مباشرة لموضوعك في قاعدة البيانات، لكن أحدث الأخبار المخزّنة الآن:\n{_body}",
                          f"No direct match for your topic in the database, but here are the freshest stored headlines:\n{_body}")
            return _text + _hint(ar, llm_configured), extra, True
    text = _pick(ar,
                 "لم أجد نتائج مطابقة في قاعدة البيانات لهذا السؤال. جرّب:\n"
                 "• «ما آخر أخبار اليمن؟»\n• «كم مصدر أخبار لديك؟»\n• «ما حالة المنصة؟»\n• «كيف أستخدم صفحة المصادر؟»",
                 "No matching records found in the database for that question. Try:\n"
                 "• “latest Yemen news?”\n• “how many news sources do you have?”\n• “platform status?”\n• “how do I use the Sources page?”")
    return text + _hint(ar, llm_configured), extra, False
