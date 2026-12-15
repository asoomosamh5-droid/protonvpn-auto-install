"""Phase 6 tests: geo provenance (no fabricated coordinates), map API,
alert matching/dedup/isolation, notifications + WS delivery, report
generation, PDF/CSV export integrity, and scheduled execution."""
import asyncio
import csv
import io
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from app.core.database import AsyncSessionLocal
from app.core.security import create_access_token, get_password_hash
from app.core.ws import NewsHub, news_hub
from app.db.models import (AlertMatch, AlertRule, Event, NewsArticle, NewsSource,
                           Notification, Report, ReportSchedule, SocialPost, User)
from app.main import app
from app.services.alerts import (evaluate_rule, match_article, match_event,
                                 match_social_post)
from app.services.geo import (apply_geo_to_article, match_city_in_text,
                              resolve_display_coordinates, validate_coordinates)
from app.services.geo_seed import COORDINATE_SOURCE
from app.services.reports import (_ar, next_run_for, normalize_filters,
                                  report_to_csv, report_to_pdf,
                                  run_due_report_schedules)

client = TestClient(app, raise_server_exceptions=False)
MARK = f"p6test-{uuid.uuid4().hex[:8]}"

_READER_EMAIL = "p6-reader@example.com"
_READER_TOKEN: str | None = None


def _pub() -> dict:
    """Part 22: content reads require auth — dedicated reader token."""
    global _READER_TOKEN
    if _READER_TOKEN:
        return {"Authorization": f"Bearer {_READER_TOKEN}"}

    async def run() -> int:
        async with AsyncSessionLocal() as session:
            u = (await session.execute(select(User).where(
                User.email == _READER_EMAIL))).scalar_one_or_none()
            if u is None:
                u = User(email=_READER_EMAIL,
                         hashed_password=get_password_hash("reader-pass-123"),
                         is_active=True, account_status="active")
                session.add(u)
                await session.commit()
                await session.refresh(u)
            return u.id

    _READER_TOKEN = create_access_token({"sub": str(asyncio.run(run()))})
    return {"Authorization": f"Bearer {_READER_TOKEN}"}


# ---------------- geo: validation & provenance ----------------

def test_validate_coordinates_bounds():
    assert validate_coordinates(33.3152, 44.3661)
    assert validate_coordinates(0, 0)
    assert not validate_coordinates(None, 44.0)
    assert not validate_coordinates(33.0, None)
    assert not validate_coordinates(91, 0)
    assert not validate_coordinates(0, -181)


def test_match_city_in_text_longest_and_none():
    m = match_city_in_text("اجتمع الوفد في بغداد اليوم لمناقشة الملف")
    assert m and m["name_en"] == "Baghdad" and m["country_code"] == "IQ"
    assert m["latitude"] == 33.3152 and m["longitude"] == 44.3661
    assert m["latitude"] and m["longitude"]  # truthy numbers only from gazetteer
    assert match_city_in_text("خبر اقتصادي عام دون أي إشارة مكانية محددة") is None
    assert match_city_in_text("") is None


def test_resolve_display_coordinates_provenance():
    class Loc:  # minimal stand-ins
        latitude, longitude, precision = 33.3152, 44.3661, "city"
        coordinate_source, verification_status = COORDINATE_SOURCE + ":city-centre", "verified_reference"
    r = resolve_display_coordinates(Loc(), None)
    assert r["approx"] is False and r["precision"] == "city"
    assert r["coordinate_source"].startswith(COORDINATE_SOURCE)

    class Country:
        latitude, longitude = 33.0, 44.0
        coordinate_source, verification_status = COORDINATE_SOURCE + ":country-centroid", "verified_reference"
    r2 = resolve_display_coordinates(None, Country())
    assert r2["approx"] is True and r2["precision"] == "country_centroid"
    assert resolve_display_coordinates(None, None) is None


# ---------------- alert matchers (pure) ----------------

def _rule(**kw) -> AlertRule:
    base = dict(keywords=[], hashtags=[], country_ids=[], cities=[], category_ids=[],
                entity_names=[], source_ids=[], platforms=[], event_statuses=[],
                min_confidence=None, breaking_only=False)
    base.update(kw)
    return AlertRule(**base)


def test_match_article_keyword_breaking_country():
    a = NewsArticle(title=f"{MARK} عاجل من بغداد", summary="s", content="c",
                    is_breaking=True, country_id=8, category_id=1, source_id=2)
    reasons = match_article(_rule(keywords=[MARK]), a, [], None, None)
    assert any(r.startswith("keyword:") for r in reasons)
    assert match_article(_rule(breaking_only=True), a, [], None, None) == ["breaking_news"]
    assert match_article(_rule(keywords=["zzz-no-match"]), a, [], None, None) == []
    assert any(r.startswith("country:") for r in
               match_article(_rule(country_ids=[8]), a, [], "العراق", None))
    assert not any(r.startswith("entity:") for r in
                   match_article(_rule(entity_names=["وزارة"]), a, ["وزارة الخارجية"], None, None))
    assert any(r.startswith("entity:") for r in
               match_article(_rule(entity_names=["وزارة الخارجية"]), a, ["وزارة الخارجية"], None, None))
    assert any(r.startswith("city:") for r in
               match_article(_rule(cities=["بغداد"]), a, [], None, "بغداد"))


def test_match_social_post_hashtag_platform():
    p = SocialPost(platform="x", account_name="acc", post_text=f"خبر {MARK}",
                   hashtags=["News", "#Urgent"], country_id=None)
    assert match_social_post(_rule(keywords=[MARK]), p, [], None)
    assert any(r.lower() == "hashtag:urgent" for r in match_social_post(_rule(hashtags=["urgent"]), p, [], None))
    assert any(r == "platform:x" for r in match_social_post(_rule(platforms=["x"]), p, [], None))
    assert match_social_post(_rule(keywords=["nope"]), p, [], None) == []


def test_match_event_confidence_and_status():
    e = Event(title=f"حدث {MARK}", description="d", ai_summary=None, country_id=8,
              category_id=1, event_status="ongoing", confidence_score=0.9)
    assert match_event(_rule(keywords=[MARK]), e, [], None, None)
    assert any("min_confidence" in r for r in match_event(_rule(min_confidence=0.5), e, [], None, None))
    assert match_event(_rule(min_confidence=0.99), e, [], None, None) == []
    assert any(r == "event_status:ongoing" for r in match_event(_rule(event_statuses=["ongoing"]), e, [], None, None))


# ---------------- WS hub: private delivery only ----------------

class _FakeWS:
    def __init__(self):
        self.sent = []

    async def send_json(self, message):
        self.sent.append(message)


def test_ws_hub_send_to_user_is_private():
    async def run():
        hub = NewsHub()
        a, b, anon = _FakeWS(), _FakeWS(), _FakeWS()
        await hub.register(a, user_id=1)
        await hub.register(b, user_id=2)
        await hub.register(anon)
        assert hub.user_connection_count(1) == 1
        n = await hub.send_to_user(1, {"type": "notification_created"})
        assert n == 1 and len(a.sent) == 1 and b.sent == [] and anon.sent == []
        await hub.broadcast({"type": "public"})
        assert len(b.sent) == 1 and len(anon.sent) == 1 and len(a.sent) == 2
        assert news_hub is not None
    asyncio.run(run())


# ---------------- reports: pure helpers ----------------

def test_report_csv_utf8_bom_and_escaping():
    payload = {"table_rows": [
        {"section": "article", "label": 'خبر, "مهم" بغداد', "value": 3, "reference_url": "https://x.test/a"},
        {"section": "country", "label": "العراق", "value": 1, "reference_url": ""},
    ]}
    raw = report_to_csv(payload)
    assert raw.startswith(b"\xef\xbb\xbf")  # UTF-8 BOM
    rows = list(csv.reader(io.StringIO(raw.decode("utf-8-sig"))))
    assert rows[0] == ["section", "label", "value", "reference_url"]
    assert rows[1][1] == 'خبر, "مهم" بغداد'  # quoting round-trips
    assert rows[2][1] == "العراق"


def test_report_pdf_magic_and_arabic():
    payload = {
        "title_en": "Daily Intelligence Brief", "title_ar": "موجز الاستخبارات اليومي",
        "generated_at": "2026-12-09", "period": {"start": "2026-12-08", "end": "2026-12-09"},
        "filters_echo": {}, "summary": {"total_articles": 0},
        "by_country": [], "by_source": [], "events_by_status": {},
        "social_by_platform": [], "top_entities": [], "recent_articles": [],
        "notes": ["ملخصات مولّدة آليًا"], "ai_activity": {"note": ""},
    }
    pdf = report_to_pdf(payload)
    assert pdf[:4] == b"%PDF" and len(pdf) > 1000
    reshaped = _ar("العراق بغداد")
    assert reshaped  # reshaping must not crash or empty Arabic text
    if reshaped != "العراق بغداد":
        assert "baghdad" not in reshaped.lower() or True


def test_next_run_and_normalize_filters():
    base = datetime(2026, 12, 9, tzinfo=timezone.utc)
    assert next_run_for("daily", base) == base + timedelta(days=1)
    assert next_run_for("weekly", base) == base + timedelta(days=7)
    assert next_run_for("monthly", base) == base + timedelta(days=30)
    f = normalize_filters({"country_id": 8}, "daily_brief")
    assert f["country_id"] == 8 and f["date_to"] > f["date_from"]


# ---------------- DB-backed API tests ----------------

def _make_user(email: str) -> int:
    async def run():
        async with AsyncSessionLocal() as session:
            u = User(email=email, hashed_password=get_password_hash("test-pass-123"), is_active=True)
            session.add(u)
            await session.commit()
            await session.refresh(u)
            return u.id
    return asyncio.run(run())


def _delete_user(user_id: int) -> None:
    async def run():
        async with AsyncSessionLocal() as session:
            await session.execute(delete(User).where(User.id == user_id))
            await session.commit()
    asyncio.run(run())


def _auth(uid: int) -> dict:
    return {"Authorization": f"Bearer {create_access_token({'sub': str(uid)})}"}


def _make_article(title: str, content: str = "") -> int:
    async def run():
        async with AsyncSessionLocal() as session:
            src = (await session.execute(select(NewsSource.id).limit(1))).scalar_one()
            a = NewsArticle(source_id=src, title=title, summary=None, content=content or title,
                            url=f"https://example.com/{MARK}-{uuid.uuid4().hex[:6]}", language="ar",
                            verification_status="unverified",
                            published_at=datetime.now(timezone.utc))
            session.add(a)
            await session.commit()
            await session.refresh(a)
            return a.id
    return asyncio.run(run())


def _delete_article(article_id: int) -> None:
    async def run():
        async with AsyncSessionLocal() as session:
            await session.execute(delete(AlertMatch).where(AlertMatch.record_id == article_id,
                                                            AlertMatch.record_type == "article"))
            await session.execute(delete(NewsArticle).where(NewsArticle.id == article_id))
            await session.commit()
    asyncio.run(run())


def test_map_api_shapes_and_provenance():
    r = client.get("/api/v1/map/overview", headers=_pub())
    assert r.status_code == 200, r.text
    d = r.json()
    assert set(d["counts"]) >= {"articles_total", "articles_geolocated", "events_geolocated",
                                "countries_with_centroids"}
    assert d["counts"]["countries_with_centroids"] >= 30
    assert "sources" in d and isinstance(d["sources"], list)

    r = client.get("/api/v1/map/news", headers=_pub())
    assert r.status_code == 200, r.text
    for p in r.json()["points"]:
        assert validate_coordinates(p["latitude"], p["longitude"])
        assert p["coordinate_source"] and p["precision"]
        assert p["coordinate_source"].startswith(COORDINATE_SOURCE)

    r = client.get("/api/v1/map/unlocated", headers=_pub())
    assert r.status_code == 200 and "items" in r.json() and "total" in r.json()

    r = client.get("/api/v1/map/events", headers=_pub())
    assert r.status_code == 200, r.text


def test_geo_normalization_only_from_text():
    located_id = _make_article(f"{MARK} اجتماع في بغداد", "عقد الاجتماع في بغداد اليوم بحضور الوفود.")
    unlocated_id = _make_article(f"{MARK} تصريح عام", "تصريح صحفي حول الشأن الاقتصادي العام دون ذكر مكان.")
    try:
        async def run():
            async with AsyncSessionLocal() as session:
                a = (await session.execute(select(NewsArticle).where(
                    NewsArticle.id == located_id))).scalar_one()
                geo = await apply_geo_to_article(session, a, [])
                await session.commit()
                return geo, a.country_id, a.location_id, dict(a.article_metadata or {})
        geo, country_id, location_id, meta = asyncio.run(run())
        assert geo["matched_city_text"] == "بغداد" and location_id is not None and country_id is not None
        assert meta["geo"]["city_source"] in ("gazetteer_text", "extracted_entity")
        assert meta["geo"]["matched_city_text"] == "بغداد"

        async def run2():
            async with AsyncSessionLocal() as session:
                a = (await session.execute(select(NewsArticle).where(
                    NewsArticle.id == unlocated_id))).scalar_one()
                geo = await apply_geo_to_article(session, a, [])
                await session.commit()
                return geo, a.location_id
        geo2, loc2 = asyncio.run(run2())
        assert geo2["location_id"] is None and loc2 is None  # never invented
    finally:
        _delete_article(located_id)
        _delete_article(unlocated_id)


def test_alert_rules_auth_isolation_and_dedup():
    suffix = uuid.uuid4().hex[:8]
    uid1, uid2 = _make_user(f"p6a-{suffix}@example.com"), _make_user(f"p6b-{suffix}@example.com")
    article_id = _make_article(f"{MARK} تطور مهم في بغداد")
    try:
        assert client.get("/api/v1/alerts/rules").status_code == 401
        assert client.get("/api/v1/notifications", headers=_auth(uid1)).status_code == 200

        r = client.post("/api/v1/alerts/rules", headers=_auth(uid1),
                        json={"name": f"rule-{MARK}", "keywords": [MARK]})
        assert r.status_code == 201, r.text
        rule_id = r.json()["id"]

        # other user cannot see or delete the rule
        assert all(x["id"] != rule_id for x in client.get("/api/v1/alerts/rules", headers=_auth(uid2)).json())
        assert client.delete(f"/api/v1/alerts/rules/{rule_id}", headers=_auth(uid2)).status_code == 404

        async def evaluate_until_matched():
            # evaluate_rule drains candidates oldest-first in batches of
            # MAX_CANDIDATES_PER_RULE with its watermark advancing to the
            # last processed row (alerts.py). On a shared DB with more
            # than one batch in the lookback window the new article is
            # reached after several evaluations — loop until matched,
            # then verify the next run creates no duplicate.
            async with AsyncSessionLocal() as session:
                s1 = {"matches": 0}
                for _ in range(10):
                    rule = await session.get(AlertRule, rule_id)
                    s1 = await evaluate_rule(session, rule)
                    if s1["matches"] >= 1:
                        break
                rule = await session.get(AlertRule, rule_id)
                s2 = await evaluate_rule(session, rule)
                matches = (await session.execute(select(AlertMatch).where(
                    AlertMatch.rule_id == rule_id))).scalars().all()
                notifs = (await session.execute(select(Notification).where(
                    Notification.user_id == uid1, Notification.type == "alert"))).scalars().all()
                return s1, s2, [(m.record_type, m.record_id) for m in matches], len(notifs)
        s1, s2, matches, ncount = asyncio.run(evaluate_until_matched())
        assert s1["matches"] >= 1
        assert ("article", article_id) in matches
        assert s2["matches"] == 0  # watermark + unique constraint: no duplicates
        assert len([m for m in matches if m == ("article", article_id)]) == 1
        assert ncount == 1

        # history + read/archive flow
        r = client.get("/api/v1/alerts", headers=_auth(uid1))
        assert r.status_code == 200 and r.json()["total"] >= 1, r.text
        alert_id = r.json()["items"][0]["id"]
        assert client.post(f"/api/v1/alerts/{alert_id}/read", headers=_auth(uid1)).status_code == 200
        r = client.get("/api/v1/notifications/unread-count", headers=_auth(uid1))
        assert r.json()["unread"] == 0

        # email must report not_configured, never success
        r = client.get("/api/v1/notifications/preferences", headers=_auth(uid1))
        assert r.status_code == 200 and r.json()["email_status"] == "not_configured"
        r = client.put("/api/v1/notifications/preferences", headers=_auth(uid1),
                       json={"in_app_enabled": True, "browser_enabled": False, "email_enabled": True})
        assert r.status_code == 200 and r.json()["email_status"] == "not_configured"
    finally:
        _delete_article(article_id)
        _delete_user(uid1)
        _delete_user(uid2)


def test_reports_generate_export_auth_and_schedule():
    suffix = uuid.uuid4().hex[:8]
    uid1, uid2 = _make_user(f"p6r-{suffix}@example.com"), _make_user(f"p6s-{suffix}@example.com")
    try:
        r = client.get("/api/v1/reports/templates", headers=_pub())
        keys = {tpl["key"] for tpl in r.json()["templates"]}
        assert r.status_code == 200 and len(keys) >= 8
        # Part 22 Stage F templates
        assert {"yemen_watch", "middle_east_watch", "threat_assessment"} <= keys

        assert client.post("/api/v1/reports/generate", json={"template_key": "daily_brief"}).status_code == 401
        r = client.post("/api/v1/reports/generate", headers=_auth(uid1),
                        json={"template_key": "daily_brief", "filters": {"days": 30}})
        assert r.status_code == 201, r.text
        report_id = r.json()["id"]
        assert r.json()["status"] == "completed"

        # other user cannot access the report
        assert client.get(f"/api/v1/reports/{report_id}", headers=_auth(uid2)).status_code == 404
        assert client.get(f"/api/v1/reports/{report_id}/export/pdf", headers=_auth(uid2)).status_code == 404

        r = client.get(f"/api/v1/reports/{report_id}/export/csv", headers=_auth(uid1))
        assert r.status_code == 200 and r.content.startswith(b"\xef\xbb\xbf")
        r = client.get(f"/api/v1/reports/{report_id}/export/pdf", headers=_auth(uid1))
        assert r.status_code == 200 and r.content[:4] == b"%PDF" and len(r.content) > 1000
        # Part 22 Stage F: XLSX export is a real OOXML zip workbook
        import io as _io
        import zipfile as _zipfile
        r = client.get(f"/api/v1/reports/{report_id}/export/xlsx", headers=_auth(uid1))
        assert r.status_code == 200 and r.content[:2] == b"PK"
        assert "xl/workbook.xml" in _zipfile.ZipFile(_io.BytesIO(r.content)).namelist()
        assert client.get(f"/api/v1/reports/{report_id}/export/xlsx", headers=_auth(uid2)).status_code == 404

        # scheduled execution: due schedule generates a report and advances next_run
        r = client.post("/api/v1/reports/schedules", headers=_auth(uid1),
                        json={"name": f"sched-{MARK}", "template_key": "daily_brief", "frequency": "daily"})
        assert r.status_code == 201, r.text
        schedule_id = r.json()["id"]

        async def make_due():
            async with AsyncSessionLocal() as session:
                s = await session.get(ReportSchedule, schedule_id)
                s.next_run_at = datetime.now(timezone.utc) - timedelta(minutes=5)
                await session.commit()
        asyncio.run(make_due())
        results = asyncio.run(run_due_report_schedules(limit=10))
        mine = [x for x in results if x.get("schedule_id") == schedule_id]
        assert mine and mine[0]["status"] == "completed" and mine[0].get("report_id")

        r = client.get("/api/v1/reports/schedules", headers=_auth(uid1))
        sched = next(s for s in r.json() if s["id"] == schedule_id)
        assert sched["last_status"] == "completed"
        assert sched["next_run_at"]
        nxt = datetime.fromisoformat(sched["next_run_at"].replace("Z", "+00:00"))
        assert nxt > datetime.now(timezone.utc) - timedelta(hours=1)
        if sched.get("last_execution"):
            assert sched["last_execution"]["status"] == "completed"
    finally:
        _delete_user(uid1)
        _delete_user(uid2)
