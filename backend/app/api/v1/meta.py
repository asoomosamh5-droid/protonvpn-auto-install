"""Filter metadata for the frontend (countries, categories, languages, sources)."""

from fastapi import APIRouter, Depends
from sqlalchemy import select

from app.api.deps import require_permission
from app.core.database import AsyncSessionLocal
from app.db.models import Category, Country, NewsArticle, NewsSource

router = APIRouter(prefix="/meta", tags=["meta"],
                   dependencies=[Depends(require_permission("meta:read"))])


@router.get("")
async def get_meta():
    async with AsyncSessionLocal() as session:
        countries = (await session.execute(
            select(Country).order_by(Country.name_en))).scalars().all()
        categories = (await session.execute(
            select(Category).order_by(Category.name))).scalars().all()
        languages = (await session.execute(
            select(NewsArticle.language).where(NewsArticle.language.is_not(None))
            .distinct())).scalars().all()
        sources = (await session.execute(
            select(NewsSource).order_by(NewsSource.name))).scalars().all()

    return {
        "countries": [{"id": c.id, "code": c.code, "name_en": c.name_en,
                       "name_ar": c.name_ar, "region": c.region} for c in countries],
        "categories": [{"id": c.id, "name": c.name, "slug": c.slug, "color": c.color}
                       for c in categories],
        "languages": sorted([lang for lang in languages if lang]),
        "sources": [{"id": s.id, "name": s.name, "type": s.type, "is_active": s.is_active}
                    for s in sources],
    }
