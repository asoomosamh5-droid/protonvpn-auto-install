"""Part 22 backfill: deterministic threat assessment for legacy articles.

Safety properties (Part 22 constraints):
- Additive only: fills NULL threat fields; never overwrites an existing
  assessment and never touches analyst manual overrides.
- `published_at` is NEVER modified — missing stays missing; the script
  does not fabricate source timestamps. (Legacy rows collected before
  Part 22 may carry the old ingestion-time value; it is left as-is and
  flagged in the Part 22 report rather than rewritten.)
- first_seen_at falls back to the row's created_at ONLY when both
  first_seen_at and fetched_at are NULL — created_at is our own
  ingestion record, so this is honest provenance, not a source time.
- Corroboration counts same-story group members when dedup data exists.

Usage:
    python backfill_threat.py [--dry-run]
"""
import argparse
import asyncio

from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from app.core.database import AsyncSessionLocal
from app.db.models import NewsArticle
from app.services.threat import assess


async def main(dry_run: bool) -> int:
    async with AsyncSessionLocal() as session:
        articles = (await session.execute(
            select(NewsArticle).options(
                selectinload(NewsArticle.country),
                selectinload(NewsArticle.category),
            ).order_by(NewsArticle.id))).scalars().all()

        # Same-story group sizes for corroboration (Part 22 §4 keys when
        # present; legacy rows simply corroborate=1).
        group_key = func.coalesce(NewsArticle.dedup_group_id, NewsArticle.id)
        group_counts = dict((await session.execute(
            select(group_key, func.count()).group_by(group_key))).all())

        updated = skipped = stamped = 0
        for article in articles:
            country = article.country
            category = article.category
            corroboration = int(group_counts.get(
                article.dedup_group_id or article.id, 1))
            if article.threat_score is None:
                result = assess(
                    title=article.title, summary=article.summary,
                    content=article.content,
                    category_slug=category.slug if category else None,
                    category_name=category.name if category else None,
                    country_code=country.code if country else None,
                    country_region=country.region if country else None,
                    is_breaking=bool(article.is_breaking),
                    verification_status=article.verification_status,
                    corroboration=corroboration,
                )
                if not dry_run:
                    article.threat_score = result["threat_score"]
                    article.threat_level = result["threat_level"]
                    article.importance_score = result["importance_score"]
                    article.threat_factors = result["factors"]
                    article.region_class = result["region_class"]
                updated += 1
            else:
                skipped += 1
            if article.first_seen_at is None and article.fetched_at is None \
                    and article.created_at is not None:
                if not dry_run:
                    article.first_seen_at = article.created_at
                stamped += 1
        if not dry_run:
            await session.commit()
        print(f"backfill_threat: assessed={updated} already_assessed={skipped} "
              f"first_seen_stamped={stamped} dry_run={dry_run}")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    raise SystemExit(asyncio.run(main(args.dry_run)))
