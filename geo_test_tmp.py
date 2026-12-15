import asyncio, json
from app.core.database import AsyncSessionLocal
from app.db.models import NewsArticle
from sqlalchemy import select
from app.services.geocoding.cache import ProviderManager
from app.services.geocoding.extraction_engine import extract_record_geo

async def main():
    pm = ProviderManager()
    async with AsyncSessionLocal() as session:
        articles = (await session.execute(select(NewsArticle).order_by(NewsArticle.id))).scalars().all()
        print(f"Total articles: {len(articles)}")
        out = []
        for art in articles:
            ext = await extract_record_geo(art, pm, record_type="news_article")
            cl = ext.classification
            out.append({
                "id": art.id,
                "title": art.title[:80],
                "precision": cl.get("precision_label", "UNKNOWN"),
                "confidence": cl.get("confidence_label", "UNKNOWN"),
                "lat": ext.geocode_result.latitude if ext.geocode_result else None,
                "lng": ext.geocode_result.longitude if ext.geocode_result else None,
                "method": cl.get("method"),
                "evidence": cl.get("evidence"),
            })
        stats = {}
        for o in out:
            stats[o["precision"]] = stats.get(o["precision"], 0) + 1
        print("Precision distribution:", stats)
        print("Confidence distribution:", {})
        cstats = {}
        for o in out:
            cstats[o["confidence"]] = cstats.get(o["confidence"], 0) + 1
        print("Confidence distribution:", cstats)
        # Show some HIGH samples
        high = [o for o in out if o["precision"] == "HIGH"][:8]
        for o in high:
            print(f"  ID {o['id']} {o['title'][:50]} | {o['evidence']} | {o['lat']},{o['lng']} | {o['method']}")
        print("Geo test done")
asyncio.run(main())
