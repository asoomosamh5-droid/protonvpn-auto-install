from datetime import datetime
from typing import Optional

from pydantic import BaseModel, HttpUrl


class CategoryRead(BaseModel):
    id: int
    name: str
    slug: str
    color: Optional[str] = None

    class Config:
        from_attributes = True


class CountryRead(BaseModel):
    id: int
    code: str
    name_en: str
    name_ar: Optional[str] = None
    region: Optional[str] = None

    class Config:
        from_attributes = True


class SourceBrief(BaseModel):
    id: int
    name: str
    type: str
    url: str
    language: Optional[str] = None

    class Config:
        from_attributes = True


class NewsArticleRead(BaseModel):
    id: int
    title: str
    summary: Optional[str] = None
    content: Optional[str] = None
    url: str
    author: Optional[str] = None
    language: Optional[str] = None
    # Batch 5: Arabic machine translation when available (originals
    # above are never altered; the UI may prefer these in Arabic mode).
    title_ar: Optional[str] = None
    summary_ar: Optional[str] = None
    # Part 22 §5: honest timekeeping — published_at is the source's own
    # time (None when the source did not provide one); first_seen/fetched
    # are OUR ingestion times; delay is derived, never substituted.
    published_at: Optional[datetime] = None
    published_at_source: Optional[str] = None
    source_updated_at: Optional[datetime] = None
    first_seen_at: Optional[datetime] = None
    fetched_at: Optional[datetime] = None
    last_checked_at: Optional[datetime] = None
    collection_delay_seconds: Optional[int] = None
    is_breaking: bool
    verification_status: str
    # Part 22 §10 threat/importance (effective values: manual override
    # wins over the deterministic assessment when an analyst set one).
    threat_score: Optional[int] = None
    threat_level: Optional[str] = None
    importance_score: Optional[int] = None
    region_class: Optional[str] = None
    # Batch 18: gazetteer text that produced the country assignment
    # (geo provenance). The UI uses a bare 2-letter code here as the
    # fingerprint of the pre-fix substring-matching pollution.
    geo_matched_country: Optional[str] = None
    threat_factors: Optional[dict] = None
    threat_manual: bool = False
    # Part 22 §4 dedup group size (same-story coverage incl. this article).
    dedup_group_id: Optional[int] = None
    dedup_count: int = 1
    bookmarked: bool = False
    thumbnail_url: Optional[str] = None
    source: Optional[SourceBrief] = None
    country: Optional[CountryRead] = None
    category: Optional[CategoryRead] = None
    location: Optional["LocationRead"] = None

    class Config:
        from_attributes = True


class LocationRead(BaseModel):
    id: int
    city: Optional[str] = None
    place_name: Optional[str] = None
    country_id: Optional[int] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    # Part 22 §8 geo provenance.
    precision: Optional[str] = None
    coordinate_source: Optional[str] = None
    verification_status: Optional[str] = None

    class Config:
        from_attributes = True


class NewsArticleDetailResponse(BaseModel):
    article: NewsArticleRead
    related: list[NewsArticleRead] = []


class NewsArticleListResponse(BaseModel):
    items: list[NewsArticleRead]
    total: int
    page: int
    size: int
