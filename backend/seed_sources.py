"""Idempotent managed news sources + disabled social source templates.

Managed news sources (credential-free connectors) are code-owned:
inserted when absent, and config/url/language/interval reconciled
to the defaults below when present (is_active is never touched, so
an operator-disabled source stays disabled).

Social sources are seeded DISABLED (is_active=False) as templates:
every social connector requires an operator API credential from
environment variables (X_BEARER_TOKEN, REDDIT_CLIENT_ID/SECRET,
TELEGRAM_BOT_TOKEN, YOUTUBE_API_KEY). Add the key in the deployment
environment, then enable the row in the admin UI. Meta/TikTok are
intentionally omitted: their connectors are stubs that never return
data, so seeding rows for them would only produce permanent errors.

Run inside the backend container (DB is network-internal):
    python seed_sources.py
"""
import asyncio
import sys

from sqlalchemy import select

from app.core.database import AsyncSessionLocal, check_db_connection
from app.db.models import NewsSource

ALJAZEERA_FEED = (
    "https://www.aljazeera.net/aljazeerarss/"
    "2b9818b5-1cf9-4a51-88e5-3f6d462aa5a6/2b9818b5-1cf9-4a51-88e5-3f6d462aa5a6.xml"
)

DEFAULT_SOURCES = [
    {
        "name": "Al Jazeera RSS",
        "type": "rss",
        "url": ALJAZEERA_FEED,
        "language": "ar",
        "is_active": True,
        "collect_interval_seconds": 300,
        "config": {"url": ALJAZEERA_FEED, "limit": 25, "language": "ar"},
    },
    {
        "name": "GDELT World News",
        "type": "gdelt",
        "url": "https://api.gdeltproject.org/api/v2/doc/doc",
        "language": "en",
        "is_active": True,
        "collect_interval_seconds": 900,
        "config": {"query": "world", "timespan": "1d", "maxrecords": 10},
    },
    {
        "name": "BBC News",
        "type": "rss",
        "url": "https://feeds.bbci.co.uk/news/rss.xml",
        "language": "en",
        "is_active": True,
        "collect_interval_seconds": 900,
        "config": {"url": "https://feeds.bbci.co.uk/news/rss.xml", "limit": 25, "language": "en"},
    },
    {
        "name": "BBC Arabic",
        "type": "rss",
        "url": "https://feeds.bbci.co.uk/arabic/rss.xml",
        "language": "ar",
        "is_active": True,
        "collect_interval_seconds": 900,
        "config": {"url": "https://feeds.bbci.co.uk/arabic/rss.xml", "limit": 25, "language": "ar"},
    },
    {
        "name": "France 24 Arabic",
        "type": "rss",
        "url": "https://www.france24.com/ar/rss",
        "language": "ar",
        "is_active": True,
        "collect_interval_seconds": 900,
        "config": {"url": "https://www.france24.com/ar/rss", "limit": 25, "language": "ar"},
    },
    {
        "name": "DW Arabic",
        "type": "rss",
        "url": "https://rss.dw.com/xml/rss-ar-all",
        "language": "ar",
        "is_active": True,
        "collect_interval_seconds": 900,
        "config": {"url": "https://rss.dw.com/xml/rss-ar-all", "limit": 25, "language": "ar"},
    },
    {
        "name": "Sky News Arabia",
        "type": "rss",
        "url": "https://www.skynewsarabia.com/rss",
        "language": "ar",
        "is_active": True,
        "collect_interval_seconds": 900,
        "config": {"url": "https://www.skynewsarabia.com/rss", "limit": 25, "language": "ar"},
    },
]

SOCIAL_SOURCES = [
    {
        "name": "X (Twitter)",
        "type": "x",
        "url": "https://api.twitter.com/2/tweets/search/recent",
        "language": None,
        "is_active": False,
        "collect_interval_seconds": 900,
        "config": {"query": "news", "max_results": 25},
    },
    {
        "name": "Reddit r/worldnews",
        "type": "reddit",
        "url": "https://oauth.reddit.com/r/worldnews/new",
        "language": "en",
        "is_active": False,
        "collect_interval_seconds": 900,
        "config": {"subreddit": "worldnews", "limit": 25},
    },
    {
        "name": "Telegram (Bot API)",
        "type": "telegram",
        "url": "https://api.telegram.org",
        "language": None,
        "is_active": False,
        "collect_interval_seconds": 900,
        "config": {"limit": 100},
    },
    {
        "name": "YouTube",
        "type": "youtube",
        "url": "https://www.googleapis.com/youtube/v3/search",
        "language": None,
        "is_active": False,
        "collect_interval_seconds": 900,
        "config": {"max_results": 25, "order": "date"},
    },
]

_RECONCILED_FIELDS = ("url", "language", "config", "collect_interval_seconds")


async def main() -> int:
    if not await check_db_connection():
        print("seed_sources: database connection failed", file=sys.stderr)
        return 1
    created = updated = 0
    async with AsyncSessionLocal() as session:
        for src in DEFAULT_SOURCES:
            existing = (await session.execute(
                select(NewsSource).where(NewsSource.name == src["name"])
            )).scalar_one_or_none()
            if existing is None:
                session.add(NewsSource(**src))
                created += 1
                print(f"seed_sources: created name={src['name']}")
                continue
            changed = [f for f in _RECONCILED_FIELDS if getattr(existing, f) != src[f]]
            if changed:
                for f in changed:
                    setattr(existing, f, src[f])
                updated += 1
                print(f"seed_sources: updated name={src['name']} fields={changed}")
            else:
                print(f"seed_sources: exists id={existing.id} name={src['name']}")
        for src in SOCIAL_SOURCES:
            existing = (await session.execute(
                select(NewsSource).where(NewsSource.name == src["name"])
            )).scalar_one_or_none()
            if existing is not None:
                print(f"seed_sources: social exists id={existing.id} name={src['name']}")
                continue
            session.add(NewsSource(**src))
            created += 1
            print(f"seed_sources: created social (disabled) name={src['name']}")
        await session.commit()
    print(f"seed_sources: done created={created} updated={updated}")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
