"""Idempotent default news sources (credential-free connectors).

Inserts the same two sources configured on the local deployment
(Al Jazeera RSS + GDELT World News) when absent by name; never
updates or deletes existing rows. NewsAPI/social sources are NOT
seeded here because they need operator-provided API keys and are
added via the admin UI instead.

Run inside the backend container (DB is network-internal):
    python seed_sources.py
"""
import asyncio
import sys

from sqlalchemy import select

from app.core.database import AsyncSessionLocal, check_db_connection
from app.db.models import NewsSource

DEFAULT_SOURCES = [
    {
        "name": "Al Jazeera RSS",
        "type": "rss",
        "url": "https://www.aljazeera.net/aljazeerarss/2b9818b5-1cf9-4a51-88e5-3f6d462aa5a6/2b9818b5-1cf9-4a51-88e5-3f6d462aa5a6.xml",
        "language": "ar",
        "is_active": True,
        "collect_interval_seconds": 300,
        "config": {
            "url": "https://www.aljazeera.net/aljazeerarss/2b9818b5-1cf9-4a51-88e5-3f6d462aa5a6/2b9818b5-1cf9-4a51-88e5-3f6d462aa5a6.xml",
            "limit": 5,
            "language": "ar",
        },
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
]


async def main() -> int:
    if not await check_db_connection():
        print("seed_sources: database connection failed", file=sys.stderr)
        return 1
    created = 0
    async with AsyncSessionLocal() as session:
        for src in DEFAULT_SOURCES:
            existing = (await session.execute(
                select(NewsSource).where(NewsSource.name == src["name"])
            )).scalar_one_or_none()
            if existing is not None:
                print(f"seed_sources: exists id={existing.id} name={src['name']}")
                continue
            session.add(NewsSource(**src))
            created += 1
            print(f"seed_sources: created name={src['name']}")
        await session.commit()
    print(f"seed_sources: done created={created}")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
