"""Batch 91 tests: 30-second live cycle.

- Scheduler tick is now 30s.
- Regional (priority) sources refresh at most every 60s regardless of
  a stored 900s seed interval; world sources keep the 300s cap.
- collect_all_active actually applies the priority cadence (integration
  against the diagnostic DB with a fake connector).
"""

import uuid
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from app.services.collector import PRIORITY_COUNTRY_CODES, _effective_interval

MARK = f"b91-{uuid.uuid4().hex[:8]}"


# ---------- pure unit tests ----------

def test_priority_cap_applies():
    assert _effective_interval(900, 0, cap=300, default=900, priority_cap=60) == 60
    assert _effective_interval(1800, 0, cap=300, default=900, priority_cap=60) == 60
    assert _effective_interval(None, 0, cap=300, default=900, priority_cap=60) == 60
    assert _effective_interval(30, 0, cap=300, default=900, priority_cap=60) == 30
    # backoff still multiplies from the priority base
    assert _effective_interval(900, 3, cap=300, default=900, priority_cap=60) == 120
    assert _effective_interval(900, 5, cap=300, default=900, priority_cap=60) == 480


def test_general_cap_unchanged_without_priority():
    assert _effective_interval(900, 0, cap=300, default=900) == 300
    assert _effective_interval(900, 3, cap=300, default=900) == 600


def test_priority_country_set():
    assert {"YE", "SA", "IR"} <= PRIORITY_COUNTRY_CODES
    assert "US" not in PRIORITY_COUNTRY_CODES
    assert "FR" not in PRIORITY_COUNTRY_CODES


def test_live_cycle_config_defaults():
    from app.core.config import settings
    assert settings.scheduler_tick_seconds == 30
    assert settings.collect_priority_interval_seconds == 60
    assert settings.collect_max_interval_seconds == 300


# ---------- integration: due-selection honors priority cadence ----------

_sync_engine = None


def _sync_session():
    global _sync_engine
    if _sync_engine is None:
        from sqlalchemy import create_engine
        from app.core.config import settings
        _sync_engine = create_engine(settings.sync_database_url)
    from sqlalchemy.orm import sessionmaker
    return sessionmaker(bind=_sync_engine)()


def test_collect_all_active_priority_due_selection():
    import asyncio

    from sqlalchemy import select

    import app.services.collector as collector
    from app.db.models import Country, NewsSource

    s = _sync_session()
    ids = {}
    try:
        now = datetime.now(timezone.utc)
        countries = {}
        for code, nm in (("YE", "Yemen"), ("US", "United States")):
            # Batch 91: id-only select — full-entity loads decode Arabic
            # name_ar through the SQL_ASCII diagnostic DB and can crash.
            cid = s.execute(select(Country.id).where(Country.code == code)).scalar_one_or_none()
            if cid is None:
                c = Country(code=code, name_en=nm, name_ar="", is_monitored=True)
                s.add(c)
                s.flush()
                cid = c.id
            countries[code] = cid
        # both last succeeded 90s ago: YE (priority cap 60) is DUE, US (cap 300) is not
        for key, code in (("ye", "YE"), ("us", "US")):
            src = NewsSource(name=f"{MARK} {key}", type="rss",
                             url=f"https://example.com/{MARK}/{key}.xml",
                             country_id=countries[code], is_active=True,
                             last_success_at=now - timedelta(seconds=90),
                             last_sync_at=now - timedelta(seconds=90),
                             consecutive_failures=0)
            s.add(src)
            s.flush()
            ids[key] = src.id
        s.commit()
    finally:
        s.close()

    class _Fake:
        config = SimpleNamespace(type="rss")

        async def collect(self):
            return []

    orig = collector.build_connector
    collector.build_connector = lambda fake: _Fake()
    try:
        from app.core.database import engine

        async def _run():
            try:
                return await collector.collect_all_active()
            finally:
                await engine.dispose()

        summaries = asyncio.run(_run())
    finally:
        collector.build_connector = orig

    s = _sync_session()
    try:
        s.execute(NewsSource.__table__.delete().where(NewsSource.id.in_(list(ids.values()))))
        s.commit()
    finally:
        s.close()

    done_ids = {r.get("source_id") for r in summaries}
    assert ids["ye"] in done_ids       # priority: 90s > 60s cap -> collected
    assert ids["us"] not in done_ids   # world: 90s < 300s cap -> skipped this tick
