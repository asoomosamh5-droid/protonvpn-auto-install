"""Batch 10: free-tier retention guardrail + expanded verified
YouTube/Live-TV channels.

The purge logic is exercised against a fake async session (no DB):
batches, explicit media delete, per-batch commits. Isolated solely.
"""

import asyncio
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from sqlalchemy import Delete, Select

BACKEND = Path(__file__).resolve().parent.parent
FRONTEND = BACKEND.parent / "frontend"


class _Scalars:
    def __init__(self, rows):
        self._rows = rows

    def all(self):
        return list(self._rows)


class _Result:
    def __init__(self, rows=None, rowcount=0):
        self._rows = rows or []
        self.rowcount = rowcount

    def scalars(self):
        return _Scalars(self._rows)


class FakeSession:
    """Queue-driven async session: Select pops id batches, Delete pops rowcounts."""

    def __init__(self, select_batches, delete_rowcounts):
        self._selects = list(select_batches)
        self._rowcounts = list(delete_rowcounts)
        self.commits = 0
        self.statements = []

    async def execute(self, stmt):
        self.statements.append(stmt)
        if isinstance(stmt, Select):
            rows = self._selects.pop(0) if self._selects else []
            return _Result(rows=rows)
        if isinstance(stmt, Delete):
            rc = self._rowcounts.pop(0) if self._rowcounts else 0
            return _Result(rowcount=rc)
        raise AssertionError(f"unexpected statement {stmt!r}")

    async def commit(self):
        self.commits += 1


def test_retention_defaults():
    from app.core.config import Settings

    f = Settings.model_fields
    assert f["retention_max_age_days"].default == 90
    assert f["retention_batch_size"].default == 1000
    assert f["retention_max_batches"].default == 5


def test_retention_cutoff_math(monkeypatch):
    from app.core.config import settings
    from app.services.retention import retention_cutoff

    now = datetime(2026, 12, 26, 12, 0, tzinfo=timezone.utc)
    monkeypatch.setattr(settings, "retention_max_age_days", 90)
    assert retention_cutoff(now) == now - timedelta(days=90)
    monkeypatch.setattr(settings, "retention_max_age_days", 0)
    assert retention_cutoff(now) is None


def test_purge_old_content_batches_and_commits():
    from app.services.retention import purge_old_content

    cutoff = datetime(2026, 9, 27, tzinfo=timezone.utc)
    # articles: batch [11,12] then empty; social: [21] then empty.
    session = FakeSession(
        select_batches=[[11, 12], [], [21], []],
        delete_rowcounts=[3, 2, 1, 1],  # media/articles, media/social
    )
    stats = asyncio.run(purge_old_content(
        session, cutoff, batch_size=2, max_batches=5))
    assert stats == {"articles": 2, "social_posts": 1, "media_assets": 4}
    assert session.commits == 2
    deletes = [s for s in session.statements if isinstance(s, Delete)]
    assert len(deletes) == 4


def test_purge_respects_max_batches():
    from app.services.retention import purge_old_content

    cutoff = datetime(2026, 9, 27, tzinfo=timezone.utc)
    session = FakeSession(
        select_batches=[[1], [2], [3], [4]],
        delete_rowcounts=[0, 1, 0, 1, 0, 1],
    )
    stats = asyncio.run(purge_old_content(
        session, cutoff, batch_size=1, max_batches=3))
    # 3 article batches run; social loop then sees empty queue -> stops.
    assert stats["articles"] == 3


def test_scheduler_runs_retention_daily():
    text = (BACKEND / "app/services/scheduler.py").read_text(encoding="utf-8")
    assert "run_retention_sweep" in text
    assert "86400" in text
    assert "_last_retention_mono" in text


def test_render_yaml_retention_env():
    text = (BACKEND.parent / "render.yaml").read_text(encoding="utf-8")
    assert '- key: RETENTION_MAX_AGE_DAYS\n        value: "90"' in text


def test_batch10_channels_seeded_and_on_live_tv():
    seeds = (BACKEND / "seed_sources.py").read_text(encoding="utf-8")
    live = (FRONTEND / "src/components/feed/live-tv.tsx").read_text(encoding="utf-8")
    for cid in [
        "UCahpxixMCwoANAftn6IxkTg",  # Al Arabiya TV
        "UCknLrEdhRCp1aegoMqRaCZg",  # DW News
        "UCCCPCZNChQdGa9EkATeye4g",  # France 24
    ]:
        assert cid in seeds
        assert cid in live
    ids = set(re.findall(r"UC[A-Za-z0-9_-]{22}", live))
    assert len(ids) >= 8
