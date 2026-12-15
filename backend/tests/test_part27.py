"""Part 27 tests: source-failure alert episode re-arming.

Episode 1 fires at 3 consecutive failures; continued failure stays at one
match; after a recorded recovery (last_success_at newer than the match) a
fresh run of failures fires episode 2; history rows are never deleted.
Fixtures are uniquely-marked rows removed by the tests themselves.
"""
import asyncio
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, select

from app.core.database import AsyncSessionLocal
from app.core.security import get_password_hash
from app.db.models import AlertMatch, AlertRule, NewsSource, User
from app.services.alerts import evaluate_source_failures

MARK = f"p27test-{uuid.uuid4().hex[:8]}"


def _setup() -> tuple[int, int, int]:
    async def run():
        async with AsyncSessionLocal() as s:
            u = User(email=f"{MARK}@example.local", username=MARK,
                     hashed_password=get_password_hash("Password123"),
                     account_status="active")
            s.add(u)
            await s.commit()
            await s.refresh(u)
            src = NewsSource(name=MARK, type="rss",
                             url=f"https://example.local/{MARK}.xml",
                             is_active=True, consecutive_failures=3,
                             last_error="boom")
            s.add(src)
            await s.commit()
            await s.refresh(src)
            rule = AlertRule(owner_id=u.id, name=MARK,
                             channels=["in_app", "source_failure"],
                             is_enabled=True)
            s.add(rule)
            await s.commit()
            await s.refresh(rule)
            return u.id, src.id, rule.id
    return asyncio.run(run())


def _set_source(src_id: int, **kw) -> None:
    async def run():
        async with AsyncSessionLocal() as s:
            src = await s.get(NewsSource, src_id)
            for k, v in kw.items():
                setattr(src, k, v)
            await s.commit()
    asyncio.run(run())


def _evaluate(rule_id: int) -> dict:
    async def run():
        async with AsyncSessionLocal() as s:
            rule = await s.get(AlertRule, rule_id)
            return await evaluate_source_failures(s, rule)
    return asyncio.run(run())


def _matches(rule_id: int) -> list:
    async def run():
        async with AsyncSessionLocal() as s:
            rows = (await s.execute(select(AlertMatch).where(
                AlertMatch.rule_id == rule_id).order_by(AlertMatch.episode))).scalars().all()
            return [(m.episode, m.match_reason) for m in rows]
    return asyncio.run(run())


def _cleanup(uid: int, src_id: int, rule_id: int) -> None:
    async def run():
        async with AsyncSessionLocal() as s:
            await s.execute(delete(AlertMatch).where(AlertMatch.rule_id == rule_id))
            await s.execute(delete(AlertRule).where(AlertRule.id == rule_id))
            await s.execute(delete(NewsSource).where(NewsSource.id == src_id))
            await s.execute(delete(User).where(User.id == uid))
            await s.commit()
    asyncio.run(run())


def test_source_failure_episode_rearm():
    uid, src_id, rule_id = _setup()
    try:
        r = _evaluate(rule_id)
        assert r["matches"] == 1
        assert [e for e, _ in _matches(rule_id)] == [1]

        # Continued failure: no duplicate.
        r = _evaluate(rule_id)
        assert r["matches"] == 0
        assert [e for e, _ in _matches(rule_id)] == [1]

        # Recovery recorded, then a fresh run of 3 failures -> episode 2.
        _set_source(src_id, consecutive_failures=0,
                    last_success_at=datetime.now(timezone.utc),
                    last_error=None)
        _set_source(src_id, consecutive_failures=3, last_error="boom2")
        r = _evaluate(rule_id)
        assert r["matches"] == 1
        assert [e for e, _ in _matches(rule_id)] == [1, 2]

        # Still failing: no third match.
        r = _evaluate(rule_id)
        assert r["matches"] == 0
        assert [e for e, _ in _matches(rule_id)] == [1, 2]
    finally:
        _cleanup(uid, src_id, rule_id)


def test_temporal_window_query_returns_recent_articles():
    """Window-only phrasing must not require title-keyword matches."""
    from app.ai.chat import retrieve_evidence
    from app.db.models import NewsArticle

    async def run():
        async with AsyncSessionLocal() as s:
            src = (await s.execute(select(NewsSource).limit(1))).scalar_one()
            art = NewsArticle(source_id=src.id, title=f"{MARK} عنوان اختبار",
                              url=f"https://example.local/{MARK}",
                              language="ar", verification_status="unverified",
                              fetched_at=datetime.now(timezone.utc),
                              published_at=datetime.now(timezone.utc))
            s.add(art)
            await s.commit()
            art_id = art.id
        try:
            async with AsyncSessionLocal() as s:
                ev = await retrieve_evidence(s, "آخر ساعة")
                assert any(e["id"] == art_id for e in ev)
        finally:
            async with AsyncSessionLocal() as s:
                await s.execute(delete(NewsArticle).where(NewsArticle.id == art_id))
                await s.commit()
    asyncio.run(run())
