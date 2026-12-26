"""Batch 11 (final): storage summary endpoint + 5 more verified
YouTube channels + deploy checklist.

storage_summary is exercised against a fake session whose scalar_one
queue returns canned counts/dates (no DB in sandbox). Isolated solely.
"""

import asyncio
from datetime import datetime, timezone
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
FRONTEND = BACKEND.parent / "frontend"

NEW_IDS = {
    "UCrj5BGAhtWxDfqbza9T9hqA",  # Al Hadath الحدث
    "UCRJUVYt9gjg8MnlGacySUdg",  # Asharq News الشرق للأخبار
    "UCMzjDiWXZgo3iwSxEn6by4A",  # CNBC Arabia
    "UC30ditU5JI16o5NbFsHde_Q",  # DW عربية
    "UCCv1Pd24oPErw5S7zJWltnQ",  # Al Jazeera Mubasher الجزيرة مباشر
}


class _Result:
    def __init__(self, value):
        self._value = value

    def scalar_one(self):
        return self._value


class FakeSession:
    """Each execute() pops the next queued scalar_one() value."""

    def __init__(self, values):
        self._values = list(values)
        self.executed = 0

    async def execute(self, stmt):
        self.executed += 1
        return _Result(self._values.pop(0))


def _summary_run(values, monkeypatch, days):
    from app.core.config import settings
    from app.services.retention import storage_summary

    monkeypatch.setattr(settings, "retention_max_age_days", days)
    return asyncio.run(storage_summary(FakeSession(values)))


def test_storage_summary_enabled(monkeypatch):
    oldest = datetime(2026, 1, 1, tzinfo=timezone.utc)
    newest = datetime(2026, 12, 26, tzinfo=timezone.utc)
    out = _summary_run([1200, 300, 45, 7, 130, oldest, newest], monkeypatch, 90)
    assert out["articles"] == 1200
    assert out["social_posts"] == 300
    assert out["media_assets"] == 45
    assert out["bookmarks"] == 7
    assert out["active_sources"] == 130
    assert out["oldest_article_at"] == oldest.isoformat()
    assert out["newest_article_at"] == newest.isoformat()
    assert out["retention_enabled"] is True
    assert out["retention_max_age_days"] == 90
    assert out["retention_cutoff"] is not None


def test_storage_summary_disabled_and_empty(monkeypatch):
    out = _summary_run([0, 0, 0, 0, 0, None, None], monkeypatch, 0)
    assert out["articles"] == 0
    assert out["oldest_article_at"] is None
    assert out["retention_enabled"] is False
    assert out["retention_cutoff"] is None


def test_stats_router_exposes_storage():
    text = (BACKEND / "app/api/v1/stats.py").read_text(encoding="utf-8")
    assert '@router.get("/storage")' in text
    assert "storage_summary" in text
    # Router-level gate from Batch 4 still covers the new endpoint.
    assert 'require_permission("stats:read")' in text


def test_batch11_channels_seeded_and_live():
    seeds = (BACKEND / "seed_sources.py").read_text(encoding="utf-8")
    live = (FRONTEND / "src/components/feed/live-tv.tsx").read_text(encoding="utf-8")
    for cid in NEW_IDS:
        assert cid in seeds, cid
        assert cid in live, cid
    # Deliberately excluded: feed title was "تنسيقية الميادين"
    # (not the official Al Mayadeen channel) — must stay absent.
    assert "UC-xoa1CYK9JjQbWBVaxNjEw" not in seeds
    assert "UC-xoa1CYK9JjQbWBVaxNjEw" not in live


def test_system_health_shows_storage():
    page = (FRONTEND / "src/app/system-health/page.tsx").read_text(encoding="utf-8")
    assert "getStorage" in page
    assert "storage_title" in page
    assert "storage_retentionOff" in page
    api = (FRONTEND / "src/lib/api.ts").read_text(encoding="utf-8")
    assert 'request<StorageSummary>("/stats/storage")' in api


def test_storage_i18n_keys_bilingual():
    text = (FRONTEND / "src/lib/i18n.tsx").read_text(encoding="utf-8")
    for key in ["storage_title", "storage_articles", "storage_social",
                "storage_media", "storage_bookmarks", "storage_retention",
                "storage_days", "storage_cutoff", "storage_retentionOff"]:
        assert text.count(f"{key}:") >= 2, key


def test_deploy_checklist_doc():
    doc = BACKEND.parent / "docs" / "DEPLOY_CHECKLIST_AR.md"
    assert doc.exists()
    text = doc.read_text(encoding="utf-8")
    for token in ["ccWoR", "PE4GC", "L1DZm", "ed7EH", "DATABASE_URL", "Neon"]:
        assert token in text, token
