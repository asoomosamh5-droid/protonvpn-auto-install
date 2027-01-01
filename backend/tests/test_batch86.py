"""Batch 86 tests (DB-free): rate-limiter buckets (chat gets its own,
per-user keys, precise Retry-After) and the سلام greeting intent."""

import asyncio

import pytest

import app.core.rate_limit as rl
from app.ai import platform_assistant as pa
from app.core.config import settings
from app.core.security import create_access_token


@pytest.fixture(autouse=True)
def _clean_limiter():
    rl._mem.clear()
    yield
    rl._mem.clear()


def _scope(method, path, sub=None):
    headers = []
    if sub is not None:
        token = create_access_token({"sub": str(sub)})
        headers = [(b"authorization", f"Bearer {token}".encode())]
    return {"method": method, "path": path, "headers": headers, "client": ("203.0.113.7", 12345)}


def test_chat_has_dedicated_bucket():
    cat = rl.categorize("POST", "/api/v1/ai/chat")
    assert cat == ("chat", settings.rate_limit_chat_per_minute, 60)
    assert settings.rate_limit_chat_per_minute >= 60
    # other expensive actions keep their own bucket
    cat2 = rl.categorize("POST", "/api/v1/ai/translate/5")
    assert cat2[0] == "expensive"


def test_expensive_default_raised():
    # Batch 86: was 30/min shared with chat — auto-translate fan-out
    # (up to 12 posts per panel load) starved the chat into 429s.
    assert settings.rate_limit_expensive_per_minute >= 120


def test_health_exempt():
    assert rl.categorize("GET", "/api/v1/health") is None
    assert rl.categorize("OPTIONS", "/api/v1/ai/chat") is None


def test_per_user_keys_separate_buckets(monkeypatch):
    async def _no_redis(key, limit, window):
        return None

    monkeypatch.setattr(rl, "_hit_redis", _no_redis)
    monkeypatch.setattr(settings, "rate_limit_enabled", True)
    monkeypatch.setattr(settings, "rate_limit_chat_per_minute", 1)

    async def run():
        s1 = _scope("POST", "/api/v1/ai/chat", sub=111)
        s2 = _scope("POST", "/api/v1/ai/chat", sub=222)
        assert await rl.check(s1) is None          # user 111: first hit ok
        limited = await rl.check(s1)               # user 111: over limit
        assert limited is not None and 1 <= limited <= 60
        assert await rl.check(s2) is None          # user 222: own bucket
        # anonymous (IP-keyed) unaffected by user buckets
        anon = _scope("POST", "/api/v1/ai/chat")
        assert await rl.check(anon) is None

    asyncio.run(run())


def test_greeting_salam_variants():
    # greeting branch answers before any DB query — bare object session ok
    for msg in ["سلام", "السلام عليكم", "صباح الخير"]:
        text, _cites, handled = asyncio.new_event_loop().run_until_complete(
            pa.answer(object(), msg, []))
        assert handled is True and text, msg
        assert "عبّاد" in text or "ABBAD" in text
