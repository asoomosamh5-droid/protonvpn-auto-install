"""Reporting & analytics (Phase 6, Parts 7-10).

Every number comes from a real SQL aggregate over existing tables at
generation time. Payloads distinguish:
- source-reported records (articles/posts/events with source links),
- AI-generated content (summaries counted/labeled, never as fact),
- unverified/conflicting verification states.
Empty periods produce empty sections — never filled with artificial data.
"""

import csv
import io
from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import (AIJob, AlertMatch, ArticleSummary, Category,
                           Claim, CollectionJob, Country, Entity, Event,
                           NewsArticle, NewsEntity, NewsSource, SocialPost)

REPORT_TEMPLATES = {
    "daily_brief": {"default_days": 1, "title_en": "Daily Intelligence Brief", "title_ar": "موجز الاستخبارات اليومي"},
    "breaking": {"default_days": 7, "title_en": "Breaking News Report", "title_ar": "تقرير الأخبار العاجلة"},
    "country": {"default_days": 7, "title_en": "Country Intelligence Report", "title_ar": "تقرير استخبارات الدول"},
    "event_development": {"default_days": 7, "title_en": "Event Development Report", "title_ar": "تقرير تطور الأحداث"},
    "entity_activity": {"default_days": 7, "title_en": "Entity Activity Report", "title_ar": "تقرير نشاط الكيانات"},
    "social_media": {"default_days": 7, "title_en": "Social Media Monitoring Report", "title_ar": "تقرير مراقبة التواصل الاجتماعي"},
    "source_performance": {"default_days": 7, "title_en": "Source Performance Report", "title_ar": "تقرير أداء المصادر"},
    "alert_activity": {"default_days": 7, "title_en": "Alert Activity Report", "title_ar": "تقرير نشاط التنبيهات"},
    "yemen_watch": {"default_days": 7, "title_en": "Yemen Watch Report", "title_ar": "تقرير رصد اليمن"},
    "middle_east_watch": {"default_days": 7, "title_en": "Middle East Watch Report", "title_ar": "تقرير رصد الشرق الأوسط"},
    "threat_assessment": {"default_days": 7, "title_en": "Threat Assessment Report", "title_ar": "تقرير تقييم التهديدات"},
}

MAX_EXPORT_ROWS = 5000


def _now() -> datetime:
    return datetime.now(timezone.utc)


def normalize_filters(filters: Optional[dict], template_key: str) -> dict:
    f = dict(filters or {})
    spec = REPORT_TEMPLATES.get(template_key, REPORT_TEMPLATES["daily_brief"])
    end = f.get("date_to") or _now()
    if isinstance(end, str):
        end = datetime.fromisoformat(end.replace("Z", "+00:00"))
    start = f.get("date_from")
    if isinstance(start, str):
        start = datetime.fromisoformat(start.replace("Z", "+00:00"))
    if start is None:
        if f.get("hours"):
            start = end - timedelta(hours=int(f["hours"]))
        else:
            start = end - timedelta(days=int(spec["default_days"]))
    out = {k: f.get(k) for k in ("country_id", "category_id", "source_id",
                                 "language", "platform", "event_status",
                                 "region_class", "threat_level", "min_threat_score")}
    # Template-implied defaults (Part 22 Stage F), overridable by filters.
    if template_key == "yemen_watch" and not out.get("region_class"):
        out["region_class"] = "yemen"
    if template_key == "middle_east_watch" and not out.get("region_class"):
        out["region_class"] = "middle_east"
    if template_key == "threat_assessment" and out.get("min_threat_score") is None and not out.get("threat_level"):
        out["min_threat_score"] = 50
    out["date_from"] = start
    out["date_to"] = end
    return out


def _article_conditions(f: dict):
    conds = [NewsArticle.published_at >= f["date_from"], NewsArticle.published_at <= f["date_to"]]
    if f.get("country_id") is not None: conds.append(NewsArticle.country_id == f["country_id"])
    if f.get("category_id") is not None: conds.append(NewsArticle.category_id == f["category_id"])
    if f.get("source_id") is not None: conds.append(NewsArticle.source_id == f["source_id"])
    if f.get("language"): conds.append(NewsArticle.language == f["language"])
    if f.get("region_class"): conds.append(NewsArticle.region_class == f["region_class"])
    if f.get("threat_level"):
        conds.append(func.coalesce(NewsArticle.manual_threat_level,
                                   NewsArticle.threat_level) == str(f["threat_level"]).upper())
    if f.get("min_threat_score") is not None:
        conds.append(func.coalesce(NewsArticle.manual_threat_score,
                                   NewsArticle.threat_score) >= int(f["min_threat_score"]))
    return conds


async def build_report_payload(session: AsyncSession, template_key: str, filters: dict) -> dict:
    if template_key not in REPORT_TEMPLATES:
        raise ValueError(f"unknown template '{template_key}'")
    f = normalize_filters(filters, template_key)
    conds = _article_conditions(f)

    total_articles = (await session.execute(select(func.count()).select_from(NewsArticle).where(*conds))).scalar_one()
    breaking = (await session.execute(select(func.count()).select_from(NewsArticle).where(*conds, NewsArticle.is_breaking.is_(True)))).scalar_one()

    by_country_rows = (await session.execute(
        select(Country.name_en, Country.name_ar, func.count(NewsArticle.id))
        .join(NewsArticle, NewsArticle.country_id == Country.id)
        .where(*conds).group_by(Country.id).order_by(func.count(NewsArticle.id).desc()).limit(50))).all()
    by_category_rows = (await session.execute(
        select(Category.name, Category.slug, func.count(NewsArticle.id))
        .join(NewsArticle, NewsArticle.category_id == Category.id)
        .where(*conds).group_by(Category.id).order_by(func.count(NewsArticle.id).desc()).limit(50))).all()
    by_language_rows = (await session.execute(
        select(NewsArticle.language, func.count(NewsArticle.id))
        .where(*conds).group_by(NewsArticle.language).order_by(func.count(NewsArticle.id).desc()))).all()
    source_cond = []
    if f.get("source_id") is not None: source_cond.append(NewsSource.id == f["source_id"])
    by_source_rows = (await session.execute(
        select(NewsSource.id, NewsSource.name, NewsSource.type, func.count(NewsArticle.id), NewsSource.error_count)
        .join(NewsArticle, NewsArticle.source_id == NewsSource.id)
        .where(*conds, *source_cond).group_by(NewsSource.id)
        .order_by(func.count(NewsArticle.id).desc()).limit(50))).all()

    # Events
    ev_conds = [Event.start_at >= f["date_from"], Event.start_at <= f["date_to"]]
    if f.get("country_id") is not None: ev_conds.append(Event.country_id == f["country_id"])
    if f.get("category_id") is not None: ev_conds.append(Event.category_id == f["category_id"])
    if f.get("event_status"): ev_conds.append(Event.event_status == f["event_status"])
    total_events = (await session.execute(select(func.count()).select_from(Event).where(*ev_conds))).scalar_one()
    events_by_status = (await session.execute(select(Event.event_status, func.count(Event.id))
                                              .where(*ev_conds).group_by(Event.event_status))).all()
    events_by_verification = (await session.execute(select(Event.verification_status, func.count(Event.id))
                                                    .where(*ev_conds).group_by(Event.verification_status))).all()
    recent_events = (await session.execute(select(Event).where(*ev_conds)
                                           .order_by(Event.start_at.desc()).limit(20))).scalars().all()

    # Social
    sp_conds = [SocialPost.published_at >= f["date_from"], SocialPost.published_at <= f["date_to"]]
    if f.get("country_id") is not None: sp_conds.append(SocialPost.country_id == f["country_id"])
    if f.get("language"): sp_conds.append(SocialPost.language == f["language"])
    if f.get("platform"): sp_conds.append(SocialPost.platform == f["platform"])
    total_social = (await session.execute(select(func.count()).select_from(SocialPost).where(*sp_conds))).scalar_one()
    social_by_platform = (await session.execute(select(SocialPost.platform, func.count(SocialPost.id))
                                                .where(*sp_conds).group_by(SocialPost.platform)
                                                .order_by(func.count(SocialPost.id).desc()))).all()

    # Entities (real NewsEntity links in period)
    article_ids_in_period = select(NewsArticle.id).where(*conds).subquery()
    top_entities = (await session.execute(
        select(Entity.id, Entity.entity_type, Entity.value, func.count(NewsEntity.id))
        .join(NewsEntity, NewsEntity.entity_id == Entity.id)
        .where(NewsEntity.news_article_id.in_(select(article_ids_in_period)))
        .group_by(Entity.id).order_by(func.count(NewsEntity.id).desc()).limit(20))).all()
    total_entities = (await session.execute(select(func.count()).select_from(Entity))).scalar_one()

    # AI activity (labeled separately; never presented as source fact)
    ai_summaries = (await session.execute(select(func.count()).select_from(ArticleSummary))).scalar_one()
    claims_total = (await session.execute(select(func.count()).select_from(Claim))).scalar_one()
    claims_by_status = (await session.execute(select(Claim.status, func.count(Claim.id))
                                             .group_by(Claim.status))).all()
    ai_jobs_by_status = (await session.execute(select(AIJob.status, func.count(AIJob.id))
                                               .group_by(AIJob.status))).all()

    # Collection health
    failed_jobs = (await session.execute(select(func.count()).select_from(CollectionJob).where(
        CollectionJob.status == "failed", CollectionJob.created_at >= f["date_from"],
        CollectionJob.created_at <= f["date_to"]))).scalar_one()
    total_jobs = (await session.execute(select(func.count()).select_from(CollectionJob).where(
        CollectionJob.created_at >= f["date_from"], CollectionJob.created_at <= f["date_to"]))).scalar_one()

    # Alert activity
    alert_matches = (await session.execute(select(func.count()).select_from(AlertMatch).where(
        AlertMatch.created_at >= f["date_from"], AlertMatch.created_at <= f["date_to"]))).scalar_one()

    breaking_articles = []
    if template_key in ("breaking", "daily_brief"):
        b_conds = list(conds) + [NewsArticle.is_breaking.is_(True)]
        breaking_articles = (await session.execute(select(NewsArticle).where(*b_conds)
                                                   .order_by(NewsArticle.published_at.desc()).limit(20))).scalars().all()

    recent_articles = (await session.execute(select(NewsArticle).where(*conds)
                                             .order_by(NewsArticle.published_at.desc()).limit(20))).scalars().all()

    spec = REPORT_TEMPLATES[template_key]
    payload = {
        "template_key": template_key,
        "title_en": spec["title_en"], "title_ar": spec["title_ar"],
        "generated_at": _now().isoformat(),
        "period": {"start": f["date_from"].isoformat(), "end": f["date_to"].isoformat()},
        "filters_echo": {k: (v.isoformat() if isinstance(v, datetime) else v) for k, v in f.items()},
        "summary": {
            "articles_total": int(total_articles), "breaking_articles": int(breaking),
            "events_total": int(total_events), "social_posts_total": int(total_social),
            "entities_total": int(total_entities),
            "collection_jobs_total": int(total_jobs), "collection_jobs_failed": int(failed_jobs),
            "alert_matches": int(alert_matches),
        },
        "by_country": [{"name_en": n, "name_ar": a, "count": int(c)} for n, a, c in by_country_rows],
        "by_category": [{"name": n, "slug": s, "count": int(c)} for n, s, c in by_category_rows],
        "by_language": [{"language": l or "unknown", "count": int(c)} for l, c in by_language_rows],
        "by_source": [{"source_id": i, "name": n, "type": t, "articles": int(c), "error_count": int(e or 0)}
                      for i, n, t, c, e in by_source_rows],
        "events_by_status": {s: int(c) for s, c in events_by_status},
        "events_by_verification": {s: int(c) for s, c in events_by_verification},
        "social_by_platform": [{"platform": p, "count": int(c)} for p, c in social_by_platform],
        "top_entities": [{"id": i, "type": t, "value": v, "articles": int(c)} for i, t, v, c in top_entities],
        "ai_activity": {
            "summaries_total": int(ai_summaries), "claims_total": int(claims_total),
            "claims_by_status": {s: int(c) for s, c in claims_by_status},
            "jobs_by_status": {s: int(c) for s, c in ai_jobs_by_status},
            "note": "AI-generated summaries/claims are machine-generated analysis, not confirmed facts.",
        },
        "recent_articles": [{"id": a.id, "title": a.title, "url": a.url,
                             "published_at": a.published_at.isoformat(), "is_breaking": a.is_breaking,
                             "verification_status": a.verification_status} for a in recent_articles],
        "breaking_articles": [{"id": a.id, "title": a.title, "url": a.url,
                               "published_at": a.published_at.isoformat()} for a in breaking_articles],
        "recent_events": [{"id": e.id, "title": e.title, "event_status": e.event_status,
                           "verification_status": e.verification_status, "start_at": e.start_at.isoformat(),
                           "confidence_score": e.confidence_score,
                           "ai_generated_summary": e.ai_summary} for e in recent_events],
        "notes": [
            "Source-reported information is linked to its original article/post URLs.",
            "AI-generated summaries are labeled and must not be treated as confirmed fact.",
            "Verification statuses reflect available reporting evidence only.",
        ],
    }
    # Flat table for CSV export (bounded)
    rows = []
    for a in recent_articles[:MAX_EXPORT_ROWS]:
        rows.append({"section": "article", "label": a.title, "value": "", "reference_url": a.url})
    for e in recent_events[:MAX_EXPORT_ROWS]:
        rows.append({"section": "event", "label": e.title, "value": e.event_status, "reference_url": ""})
    for row in payload["by_country"]:
        rows.append({"section": "by_country", "label": row["name_en"], "value": row["count"], "reference_url": ""})
    for row in payload["by_source"]:
        rows.append({"section": "by_source", "label": row["name"], "value": row["articles"], "reference_url": ""})
    payload["table_rows"] = rows[:MAX_EXPORT_ROWS]
    return payload


def _csv_safe_cell(value) -> object:
    """Neutralize spreadsheet formula injection (OWASP CSV Injection).

    Cells whose first non-space character is =, +, -, @, | or % — or that
    start with tab/CR — are DDE/formula risks when opened in Excel/Sheets.
    Prefix those with a single quote so spreadsheets treat them as text.
    Numeric values pass through untouched.
    """
    if not isinstance(value, str):
        return value
    stripped = value.lstrip(" \t\r\n")
    if stripped and stripped[0] in ("=", "+", "-", "@", "|", "%"):
        return "'" + value
    if value[:1] in ("\t", "\r"):
        return "'" + value
    return value


def report_to_csv(payload: dict) -> bytes:
    """UTF-8 (BOM for Excel Arabic) CSV with proper escaping via csv module
    and formula-injection sanitization on every cell (Phase 7, Task 6)."""
    output = io.StringIO()
    writer = csv.writer(output, quoting=csv.QUOTE_MINIMAL)
    writer.writerow(["section", "label", "value", "reference_url"])
    for row in payload.get("table_rows", [])[:MAX_EXPORT_ROWS]:
        writer.writerow([_csv_safe_cell(row.get("section", "")), _csv_safe_cell(row.get("label", "")),
                         _csv_safe_cell(row.get("value", "")), _csv_safe_cell(row.get("reference_url", ""))])
    return ("\ufeff" + output.getvalue()).encode("utf-8")


def _ar(text: str) -> str:
    try:
        import arabic_reshaper
        from bidi.algorithm import get_display
        return get_display(arabic_reshaper.reshape(text or ""))
    except Exception:
        return text or ""


def report_to_pdf(payload: dict) -> bytes:
    """Professional PDF (reportlab). Arabic reshaped; page numbers via canvas."""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import cm
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import (Paragraph, SimpleDocTemplate, Spacer,
                                    Table, TableStyle)

    buffer = io.BytesIO()

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 8)
        canvas.drawString(cm, 1.2 * cm, "ABBAD INTEL")
        canvas.drawRightString(A4[0] - cm, 1.2 * cm, f"Page {doc.page}")
        canvas.restoreState()

    doc = SimpleDocTemplate(buffer, pagesize=A4,
                            leftMargin=2 * cm, rightMargin=2 * cm,
                            topMargin=2 * cm, bottomMargin=2 * cm,
                            title=f"ABBAD INTEL — {payload.get('title_en', 'Report')}")
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("t", parent=styles["Title"], fontSize=18)
    h_style = ParagraphStyle("h", parent=styles["Heading2"], fontSize=13, spaceBefore=14)
    body = styles["BodyText"]
    story = []
    story.append(Paragraph("ABBAD INTEL", title_style))
    story.append(Paragraph(payload.get("title_en", "Report"), h_style))
    story.append(Paragraph(_ar(payload.get("title_ar", "")), body))
    period = payload.get("period", {})
    story.append(Spacer(1, 6))
    story.append(Paragraph(f"Generated: {payload.get('generated_at', '')}", body))
    story.append(Paragraph(f"Period: {period.get('start', '')} — {period.get('end', '')}", body))
    story.append(Paragraph(f"Filters: {payload.get('filters_echo', {})}", body))

    summary = payload.get("summary", {})
    story.append(Paragraph("Summary", h_style))
    data = [["Metric", "Value"]] + [[str(k), str(v)] for k, v in summary.items()]
    t = Table(data, colWidths=[9 * cm, 7 * cm])
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1f3a5f")),
                           ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                           ("GRID", (0, 0), (-1, -1), 0.4, colors.grey)]))
    story.append(t)

    def add_table(title, headers, rows):
        if not rows:
            story.append(Paragraph(title, h_style))
            story.append(Paragraph("No data for this period.", body))
            return
        story.append(Paragraph(title, h_style))
        data = [headers] + [[str(c) for c in r] for r in rows]
        tt = Table(data, colWidths=[16 * cm / len(headers)] * len(headers))
        tt.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1f3a5f")),
                                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                                ("GRID", (0, 0), (-1, -1), 0.4, colors.grey)]))
        story.append(tt)

    add_table("Articles by country", ["Country (EN)", "Count"],
              [[r["name_en"], r["count"]] for r in payload.get("by_country", [])])
    add_table("Articles by source", ["Source", "Articles", "Errors"],
              [[r["name"], r["articles"], r["error_count"]] for r in payload.get("by_source", [])])
    add_table("Events by status", ["Status", "Count"],
              [[k, v] for k, v in payload.get("events_by_status", {}).items()])
    add_table("Social by platform", ["Platform", "Count"],
              [[r["platform"], r["count"]] for r in payload.get("social_by_platform", [])])
    add_table("Top entities", ["Entity", "Type", "Articles"],
              [[r["value"], r["type"], r["articles"]] for r in payload.get("top_entities", [])])

    story.append(Paragraph("Source references", h_style))
    for a in payload.get("recent_articles", [])[:20]:
        story.append(Paragraph(f"{a['title']} — {a['url']}", body))
    story.append(Paragraph("Notes", h_style))
    for note in payload.get("notes", []):
        story.append(Paragraph(_ar(note), body))
    ai_note = payload.get("ai_activity", {}).get("note", "")
    if ai_note:
        story.append(Paragraph(_ar(ai_note), body))

    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buffer.getvalue()


def _xlsx_sheet_xml(rows: list[list]) -> str:
    """One worksheet XML document (inline strings; numbers as numbers).

    Every string cell passes through _csv_safe_cell so formula/DDE
    injection is neutralized exactly as in CSV export.
    """
    from xml.sax.saxutils import escape

    def col_letter(i: int) -> str:
        s = ""
        i += 1
        while i:
            i, rem = divmod(i - 1, 26)
            s = chr(65 + rem) + s
        return s

    out = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
           '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>']
    for r_idx, row in enumerate(rows, start=1):
        out.append(f'<row r="{r_idx}">')
        for c_idx, value in enumerate(row):
            ref = f"{col_letter(c_idx)}{r_idx}"
            if isinstance(value, bool) or value is None:
                text = "" if value is None else str(value)
                out.append(f'<c r="{ref}" t="inlineStr"><is><t xml:space="preserve">{escape(text)}</t></is></c>')
            elif isinstance(value, (int, float)):
                out.append(f'<c r="{ref}"><v>{value}</v></c>')
            else:
                text = str(_csv_safe_cell(str(value)))
                out.append(f'<c r="{ref}" t="inlineStr"><is><t xml:space="preserve">{escape(text)}</t></is></c>')
        out.append("</row>")
    out.append("</sheetData></worksheet>")
    return "".join(out)


def report_to_xlsx(payload: dict) -> bytes:
    """Real .xlsx workbook built with the stdlib only (zip + OOXML).

    Sheets: Summary (metrics), Data (same bounded table_rows as CSV),
    Articles (recent/breaking rows with source URLs). No new dependency.
    """
    import zipfile

    summary_rows = [["metric", "value"]]
    for k, v in (payload.get("summary") or {}).items():
        summary_rows.append([str(k), v])
    summary_rows.append(["title_en", str(payload.get("title_en", ""))])
    summary_rows.append(["title_ar", str(payload.get("title_ar", ""))])
    summary_rows.append(["generated_at", str(payload.get("generated_at", ""))])
    period = payload.get("period") or {}
    summary_rows.append(["period_start", str(period.get("start", ""))])
    summary_rows.append(["period_end", str(period.get("end", ""))])

    data_rows = [["section", "label", "value", "reference_url"]]
    for row in payload.get("table_rows", [])[:MAX_EXPORT_ROWS]:
        data_rows.append([row.get("section", ""), row.get("label", ""),
                          row.get("value", ""), row.get("reference_url", "")])

    article_rows = [["id", "title", "url", "published_at", "is_breaking", "verification_status"]]
    for a in payload.get("recent_articles", [])[:MAX_EXPORT_ROWS]:
        article_rows.append([a.get("id", ""), a.get("title", ""), a.get("url", ""),
                             a.get("published_at", ""),
                             str(a.get("is_breaking", "")), a.get("verification_status", "")])

    sheets = [("Summary", summary_rows), ("Data", data_rows), ("Articles", article_rows)]
    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        + "".join(
            f'<Override PartName="/xl/worksheets/sheet{i}.xml" '
            f'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
            for i in range(1, len(sheets) + 1))
        + "</Types>"
    )
    rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
        "</Relationships>"
    )
    workbook_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        + "".join(
            f'<Relationship Id="rId{i}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{i}.xml"/>'
            for i in range(1, len(sheets) + 1))
        + "</Relationships>"
    )
    sheet_tags = "".join(
        f'<sheet name="{name}" sheetId="{i}" r:id="rId{i}"/>'
        for i, (name, _) in enumerate(sheets, start=1))
    workbook = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        f"<sheets>{sheet_tags}</sheets></workbook>"
    )

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types)
        zf.writestr("_rels/.rels", rels)
        zf.writestr("xl/workbook.xml", workbook)
        zf.writestr("xl/_rels/workbook.xml.rels", workbook_rels)
        for i, (_, rows) in enumerate(sheets, start=1):
            zf.writestr(f"xl/worksheets/sheet{i}.xml", _xlsx_sheet_xml(rows))
    return buffer.getvalue()


def next_run_for(frequency: str, from_dt: Optional[datetime] = None) -> datetime:
    base = from_dt or _now()
    if frequency == "weekly":
        return base + timedelta(days=7)
    if frequency == "monthly":
        return base + timedelta(days=30)
    return base + timedelta(days=1)  # daily default


async def execute_schedule(session: AsyncSession, schedule) -> dict:
    """Generate one scheduled report; records execution + next run. No email."""
    from app.db.models import Report, ReportExecution
    started = _now()
    execution = ReportExecution(schedule_id=schedule.id, status="running", started_at=started)
    session.add(execution)
    await session.flush()
    try:
        payload = await build_report_payload(session, schedule.template_key, schedule.filters or {})
        report = Report(
            owner_id=schedule.owner_id, template_key=schedule.template_key,
            title=f"{schedule.name} — scheduled",
            filters=schedule.filters, payload=payload, status="completed",
            period_start=datetime.fromisoformat(payload["period"]["start"]),
            period_end=datetime.fromisoformat(payload["period"]["end"]),
            generated_at=started,
        )
        session.add(report)
        await session.flush()
        execution.report_id = report.id
        execution.status = "completed"
        schedule.last_status = "completed"
        schedule.last_error = None
        result = {"schedule_id": schedule.id, "report_id": report.id, "status": "completed"}
    except Exception as exc:
        execution.status = "failed"
        execution.error_message = str(exc)[:1000]
        schedule.last_status = "failed"
        schedule.last_error = str(exc)[:1000]
        result = {"schedule_id": schedule.id, "status": "failed", "error": str(exc)[:500]}
    execution.finished_at = _now()
    schedule.last_run_at = execution.finished_at
    schedule.next_run_at = next_run_for(schedule.frequency, execution.finished_at)
    await session.commit()
    from app.core.ws import news_hub
    await news_hub.send_to_user(schedule.owner_id, {
        "type": "report_completed" if result["status"] == "completed" else "report_failed",
        "schedule_id": schedule.id, "report_id": result.get("report_id"),
    })
    return result


async def run_due_report_schedules(limit: int = 10) -> list[dict]:
    """Scheduler entry point: run due enabled schedules (bounded)."""
    from app.core.database import AsyncSessionLocal
    from app.db.models import ReportSchedule
    results = []
    async with AsyncSessionLocal() as session:
        ids = (await session.execute(
            select(ReportSchedule.id).where(
                ReportSchedule.is_enabled.is_(True),
                ReportSchedule.next_run_at.is_not(None),
                ReportSchedule.next_run_at <= _now())
            .order_by(ReportSchedule.next_run_at).limit(limit))).scalars().all()
    for sid in ids:
        try:
            async with AsyncSessionLocal() as session:
                schedule = await session.get(ReportSchedule, sid)
                if schedule and schedule.is_enabled and schedule.next_run_at and schedule.next_run_at <= _now():
                    results.append(await execute_schedule(session, schedule))
        except Exception:
            from app.core.logging import get_logger
            get_logger(__name__).warning("scheduled report %s failed", sid, exc_info=True)
    return results
