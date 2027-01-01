from datetime import datetime, timezone
from enum import Enum as PyEnum
from typing import Optional

from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin


class UserRole(str, PyEnum):
    ADMIN = "admin"
    ANALYST = "analyst"
    EDITOR = "editor"
    VIEWER = "viewer"


class User(Base, TimestampMixin):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    # Part 22: optional unique username (login accepts username OR email).
    # Existing accounts keep email login; new registrations may set one.
    username: Mapped[Optional[str]] = mapped_column(String(100), unique=True, index=True)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    full_name: Mapped[Optional[str]] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    # Part 22 account lifecycle: pending|active|rejected|suspended.
    # Server default 'active' preserves legacy/test direct creation;
    # the register endpoint sets 'pending' explicitly.
    account_status: Mapped[str] = mapped_column(
        String(20), default="active", server_default="active", nullable=False, index=True)
    must_change_password: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="false", nullable=False)
    is_superuser: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    last_login: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    avatar_url: Mapped[Optional[str]] = mapped_column(String(500))

    roles = relationship("UserRoleAssociation", back_populates="user")
    bookmarks = relationship("Bookmark", back_populates="user")
    saved_searches = relationship("SavedSearch", back_populates="user")
    notifications = relationship("Notification", back_populates="user")
    audit_logs = relationship("AuditLog", back_populates="user")


class EmailVerificationCode(Base, TimestampMixin):
    """Batch 85: hashed 6-digit registration verification code (one
    row per email; replaced on re-request, deleted on use/expiry)."""
    __tablename__ = "email_verification_codes"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    code_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)


class Role(Base):
    __tablename__ = "roles"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(50), unique=True, index=True, nullable=False)
    description: Mapped[Optional[str]] = mapped_column(String(255))

    user_associations = relationship("UserRoleAssociation", back_populates="role")
    permissions = relationship("RolePermission", back_populates="role")


class Permission(Base):
    __tablename__ = "permissions"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True, index=True, nullable=False)
    description: Mapped[Optional[str]] = mapped_column(String(255))

    role_associations = relationship("RolePermission", back_populates="permission")


class UserRoleAssociation(Base):
    __tablename__ = "user_roles"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    role_id: Mapped[int] = mapped_column(ForeignKey("roles.id", ondelete="CASCADE"), nullable=False)
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    user = relationship("User", back_populates="roles")
    role = relationship("Role", back_populates="user_associations")

    __table_args__ = (UniqueConstraint("user_id", "role_id", name="uq_user_role"),)


class RolePermission(Base):
    __tablename__ = "role_permissions"

    id: Mapped[int] = mapped_column(primary_key=True)
    role_id: Mapped[int] = mapped_column(ForeignKey("roles.id", ondelete="CASCADE"), nullable=False)
    permission_id: Mapped[int] = mapped_column(ForeignKey("permissions.id", ondelete="CASCADE"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    role = relationship("Role", back_populates="permissions")
    permission = relationship("Permission", back_populates="role_associations")

    __table_args__ = (UniqueConstraint("role_id", "permission_id", name="uq_role_permission"),)


class Country(Base):
    __tablename__ = "countries"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(3), unique=True, index=True, nullable=False)
    name_en: Mapped[str] = mapped_column(String(100), nullable=False)
    name_ar: Mapped[Optional[str]] = mapped_column(String(100))
    region: Mapped[Optional[str]] = mapped_column(String(50))
    is_monitored: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    # Country-centroid reference coordinates (approximate, never an event location)
    latitude: Mapped[Optional[float]] = mapped_column()
    longitude: Mapped[Optional[float]] = mapped_column()
    coordinate_source: Mapped[Optional[str]] = mapped_column(String(100))
    verification_status: Mapped[Optional[str]] = mapped_column(String(50))

    locations = relationship("Location", back_populates="country")
    news_articles = relationship("NewsArticle", back_populates="country")
    social_posts = relationship("SocialPost", back_populates="country")
    events = relationship("Event", back_populates="country")


class Location(Base):
    __tablename__ = "locations"

    id: Mapped[int] = mapped_column(primary_key=True)
    country_id: Mapped[int] = mapped_column(ForeignKey("countries.id", ondelete="SET NULL"), index=True)
    city: Mapped[Optional[str]] = mapped_column(String(100), index=True)
    latitude: Mapped[Optional[float]] = mapped_column()
    longitude: Mapped[Optional[float]] = mapped_column()
    place_name: Mapped[Optional[str]] = mapped_column(String(255))
    # Geo provenance: every coordinate must be traceable.
    coordinate_source: Mapped[Optional[str]] = mapped_column(String(100))
    verification_status: Mapped[Optional[str]] = mapped_column(String(50))
    precision: Mapped[Optional[str]] = mapped_column(String(30))  # city|region|country_centroid
    original_text: Mapped[Optional[str]] = mapped_column(String(255))

    country = relationship("Country", back_populates="locations")
    news_articles = relationship("NewsArticle", back_populates="location")
    events = relationship("Event", back_populates="location")


class Category(Base):
    __tablename__ = "categories"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    slug: Mapped[str] = mapped_column(String(100), unique=True, index=True, nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text)
    color: Mapped[Optional[str]] = mapped_column(String(7))
    parent_id: Mapped[Optional[int]] = mapped_column(ForeignKey("categories.id", ondelete="SET NULL"))

    news_articles = relationship("NewsArticle", back_populates="category")
    events = relationship("Event", back_populates="category")


class NewsSource(Base, TimestampMixin):
    __tablename__ = "news_sources"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    type: Mapped[str] = mapped_column(String(50), index=True, nullable=False)
    url: Mapped[str] = mapped_column(String(500), nullable=False)
    language: Mapped[Optional[str]] = mapped_column(String(10))
    country_id: Mapped[Optional[int]] = mapped_column(ForeignKey("countries.id", ondelete="SET NULL"), index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    config: Mapped[Optional[dict]] = mapped_column(JSONB)
    last_sync_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    sync_status: Mapped[Optional[str]] = mapped_column(String(50))
    error_count: Mapped[int] = mapped_column(default=0)
    # Part 22 source health (status is derived in the API schema).
    last_error: Mapped[Optional[str]] = mapped_column(Text)
    last_success_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    consecutive_failures: Mapped[int] = mapped_column(default=0, nullable=False)
    last_checked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    collect_interval_seconds: Mapped[Optional[int]] = mapped_column(nullable=True)

    country = relationship("Country")
    news_articles = relationship("NewsArticle", back_populates="source")
    integrations = relationship("SourceIntegration", back_populates="source")
    collection_jobs = relationship("CollectionJob", back_populates="source")


class NewsArticle(Base, TimestampMixin):
    __tablename__ = "news_articles"

    id: Mapped[int] = mapped_column(primary_key=True)
    source_id: Mapped[int] = mapped_column(ForeignKey("news_sources.id", ondelete="CASCADE"), index=True, nullable=False)
    country_id: Mapped[Optional[int]] = mapped_column(ForeignKey("countries.id", ondelete="SET NULL"), index=True)
    location_id: Mapped[Optional[int]] = mapped_column(ForeignKey("locations.id", ondelete="SET NULL"), index=True)
    category_id: Mapped[Optional[int]] = mapped_column(ForeignKey("categories.id", ondelete="SET NULL"), index=True)
    title: Mapped[str] = mapped_column(String(500), index=True, nullable=False)
    summary: Mapped[Optional[str]] = mapped_column(Text)
    content: Mapped[Optional[str]] = mapped_column(Text)
    url: Mapped[str] = mapped_column(String(500), unique=True, index=True, nullable=False)
    language: Mapped[Optional[str]] = mapped_column(String(10))
    author: Mapped[Optional[str]] = mapped_column(String(255))
    # Part 22 §5: honest timekeeping. published_at is the SOURCE's own
    # publication time (nullable — missing stays missing, never replaced
    # by ingestion time); published_at_source says where it came from.
    published_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), index=True, nullable=True)
    published_at_source: Mapped[Optional[str]] = mapped_column(String(30))
    source_updated_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    first_seen_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), index=True)
    fetched_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    last_checked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    # Part 22 §4 dedup: combined + title fingerprints and the group
    # (canonical article id) collecting same-story coverage.
    dedup_fingerprint: Mapped[Optional[str]] = mapped_column(String(64), index=True)
    title_fingerprint: Mapped[Optional[str]] = mapped_column(String(64), index=True)
    dedup_group_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("news_articles.id", ondelete="SET NULL"), index=True)
    # Part 22 §10 deterministic threat assessment (+ manual override).
    threat_score: Mapped[Optional[int]] = mapped_column(nullable=True)
    threat_level: Mapped[Optional[str]] = mapped_column(String(20), index=True)
    importance_score: Mapped[Optional[int]] = mapped_column(nullable=True)
    threat_factors: Mapped[Optional[dict]] = mapped_column(JSONB)
    region_class: Mapped[Optional[str]] = mapped_column(String(30), index=True)
    manual_threat_score: Mapped[Optional[int]] = mapped_column(nullable=True)
    manual_threat_level: Mapped[Optional[str]] = mapped_column(String(20))
    threat_reviewed_by: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"))
    threat_reviewed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    is_breaking: Mapped[bool] = mapped_column(Boolean, default=False, index=True, nullable=False)
    verification_status: Mapped[str] = mapped_column(String(50), index=True, nullable=False)
    is_processed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    article_metadata: Mapped[Optional[dict]] = mapped_column("metadata", JSONB, nullable=True)

    source = relationship("NewsSource", back_populates="news_articles")
    country = relationship("Country", back_populates="news_articles")
    location = relationship("Location", back_populates="news_articles")
    category = relationship("Category", back_populates="news_articles")
    entities = relationship("NewsEntity", back_populates="news_article")
    media_assets = relationship("MediaAsset", back_populates="news_article")
    bookmarks = relationship("Bookmark", back_populates="news_article")
    event_sources = relationship("EventSource", back_populates="news_article")

    __table_args__ = (
        Index("ix_news_articles_published_breaking", "published_at", "is_breaking"),
        Index("ix_news_articles_country_published", "country_id", "published_at"),
        Index("ix_news_articles_source_published", "source_id", "published_at"),
        Index("ix_news_articles_language_published", "language", "published_at"),
        Index("ix_news_articles_verif_published", "verification_status", "published_at"),
    )


class SocialPost(Base, TimestampMixin):
    __tablename__ = "social_posts"

    id: Mapped[int] = mapped_column(primary_key=True)
    platform: Mapped[str] = mapped_column(String(50), index=True, nullable=False)
    platform_id: Mapped[str] = mapped_column(String(100), index=True, nullable=False)
    account_name: Mapped[str] = mapped_column(String(255), index=True, nullable=False)
    account_id: Mapped[Optional[str]] = mapped_column(String(100))
    post_text: Mapped[Optional[str]] = mapped_column(Text)
    url: Mapped[str] = mapped_column(String(500), unique=True, index=True, nullable=False)
    # Part 22 §5: nullable — a post without a source timestamp stays undated.
    published_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), index=True, nullable=True)
    published_at_source: Mapped[Optional[str]] = mapped_column(String(30))
    first_seen_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    fetched_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    language: Mapped[Optional[str]] = mapped_column(String(10))
    country_id: Mapped[Optional[int]] = mapped_column(ForeignKey("countries.id", ondelete="SET NULL"), index=True)
    engagement: Mapped[Optional[dict]] = mapped_column(JSONB)
    hashtags: Mapped[Optional[list]] = mapped_column(JSONB)
    media_urls: Mapped[Optional[list]] = mapped_column(JSONB)
    extracted_entities: Mapped[Optional[dict]] = mapped_column(JSONB)

    country = relationship("Country", back_populates="social_posts")
    media_assets = relationship("MediaAsset", back_populates="social_post")

    __table_args__ = (
        Index("ix_social_platform_published", "platform", "published_at"),
    )


class MediaAsset(Base, TimestampMixin):
    __tablename__ = "media_assets"

    id: Mapped[int] = mapped_column(primary_key=True)
    type: Mapped[str] = mapped_column(String(20), index=True, nullable=False)
    url: Mapped[str] = mapped_column(String(500), unique=True, index=True, nullable=False)
    source_id: Mapped[Optional[int]] = mapped_column(ForeignKey("news_sources.id", ondelete="SET NULL"))
    news_article_id: Mapped[Optional[int]] = mapped_column(ForeignKey("news_articles.id", ondelete="CASCADE"), index=True)
    social_post_id: Mapped[Optional[int]] = mapped_column(ForeignKey("social_posts.id", ondelete="CASCADE"), index=True)
    platform: Mapped[Optional[str]] = mapped_column(String(50), index=True)
    thumbnail_url: Mapped[Optional[str]] = mapped_column(String(500))
    caption: Mapped[Optional[str]] = mapped_column(Text)
    mime_type: Mapped[Optional[str]] = mapped_column(String(100))
    size_bytes: Mapped[Optional[int]] = mapped_column()
    duration_seconds: Mapped[Optional[int]] = mapped_column()
    media_metadata: Mapped[Optional[dict]] = mapped_column("metadata", JSONB, nullable=True)

    source = relationship("NewsSource")
    news_article = relationship("NewsArticle", back_populates="media_assets")
    social_post = relationship("SocialPost", back_populates="media_assets")


class Entity(Base):
    __tablename__ = "entities"

    id: Mapped[int] = mapped_column(primary_key=True)
    entity_type: Mapped[str] = mapped_column(String(50), index=True, nullable=False)
    value: Mapped[str] = mapped_column(String(255), index=True, nullable=False)
    normalized_value: Mapped[str] = mapped_column(String(255), index=True, nullable=False)
    language: Mapped[Optional[str]] = mapped_column(String(10))
    aliases: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    entity_metadata: Mapped[Optional[dict]] = mapped_column("metadata", JSONB, nullable=True)

    news_associations = relationship("NewsEntity", back_populates="entity")

    __table_args__ = (
        UniqueConstraint("entity_type", "normalized_value", "language", name="uq_entity_type_value_lang"),
    )


class NewsEntity(Base):
    __tablename__ = "news_entities"

    id: Mapped[int] = mapped_column(primary_key=True)
    news_article_id: Mapped[int] = mapped_column(ForeignKey("news_articles.id", ondelete="CASCADE"), index=True, nullable=False)
    entity_id: Mapped[int] = mapped_column(ForeignKey("entities.id", ondelete="CASCADE"), index=True, nullable=False)
    relevance_score: Mapped[float] = mapped_column(default=1.0)
    confidence: Mapped[Optional[float]] = mapped_column()
    mention_text: Mapped[Optional[str]] = mapped_column(String(255))
    language: Mapped[Optional[str]] = mapped_column(String(10))
    model: Mapped[Optional[str]] = mapped_column(String(100))
    extracted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))

    news_article = relationship("NewsArticle", back_populates="entities")
    entity = relationship("Entity", back_populates="news_associations")

    __table_args__ = (UniqueConstraint("news_article_id", "entity_id", name="uq_news_entity"),)


class Event(Base, TimestampMixin):
    __tablename__ = "events"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(500), index=True, nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text)
    country_id: Mapped[Optional[int]] = mapped_column(ForeignKey("countries.id", ondelete="SET NULL"), index=True)
    location_id: Mapped[Optional[int]] = mapped_column(ForeignKey("locations.id", ondelete="SET NULL"), index=True)
    category_id: Mapped[Optional[int]] = mapped_column(ForeignKey("categories.id", ondelete="SET NULL"), index=True)
    start_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True, nullable=False)
    end_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    is_confirmed: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    confidence_score: Mapped[float] = mapped_column(default=0.0)
    verification_status: Mapped[str] = mapped_column(String(50), default="unverified", index=True, nullable=False)
    event_status: Mapped[str] = mapped_column(String(50), default="detected", index=True, nullable=False)
    ai_summary: Mapped[Optional[str]] = mapped_column(Text)
    ai_model: Mapped[Optional[str]] = mapped_column(String(100))
    summary_generated_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))

    country = relationship("Country", back_populates="events")
    location = relationship("Location", back_populates="events")
    category = relationship("Category", back_populates="events")
    sources = relationship("EventSource", back_populates="event")

    __table_args__ = (
        Index("ix_events_country_start", "country_id", "start_at"),
        Index("ix_events_status_start", "event_status", "start_at"),
    )


class EventSource(Base):
    __tablename__ = "event_sources"

    id: Mapped[int] = mapped_column(primary_key=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("events.id", ondelete="CASCADE"), index=True, nullable=False)
    news_article_id: Mapped[int] = mapped_column(ForeignKey("news_articles.id", ondelete="CASCADE"), index=True, nullable=False)
    relation: Mapped[str] = mapped_column(String(50), default="primary")
    confidence: Mapped[Optional[float]] = mapped_column()
    reason: Mapped[Optional[str]] = mapped_column(Text)
    review_status: Mapped[str] = mapped_column(String(50), default="auto", index=True, nullable=False)

    event = relationship("Event", back_populates="sources")
    news_article = relationship("NewsArticle", back_populates="event_sources")

    __table_args__ = (UniqueConstraint("event_id", "news_article_id", name="uq_event_source"),)


class Bookmark(Base):
    __tablename__ = "bookmarks"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    news_article_id: Mapped[int] = mapped_column(ForeignKey("news_articles.id", ondelete="CASCADE"), index=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    user = relationship("User", back_populates="bookmarks")
    news_article = relationship("NewsArticle", back_populates="bookmarks")

    __table_args__ = (UniqueConstraint("user_id", "news_article_id", name="uq_user_bookmark"),)


class SavedSearch(Base, TimestampMixin):
    __tablename__ = "saved_searches"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    query: Mapped[dict] = mapped_column(JSONB, nullable=False)

    user = relationship("User", back_populates="saved_searches")


class Notification(Base, TimestampMixin):
    __tablename__ = "notifications"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    type: Mapped[str] = mapped_column(String(50), index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False, index=True, nullable=False)
    read_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    is_archived: Mapped[bool] = mapped_column(Boolean, default=False, index=True, nullable=False)
    payload: Mapped[Optional[dict]] = mapped_column(JSONB)
    related_id: Mapped[Optional[int]] = mapped_column()
    related_type: Mapped[Optional[str]] = mapped_column(String(50))

    user = relationship("User", back_populates="notifications")

    __table_args__ = (
        Index("ix_notifications_user_read_created", "user_id", "is_read", "created_at"),
    )


class SourceIntegration(Base, TimestampMixin):
    __tablename__ = "source_integrations"

    id: Mapped[int] = mapped_column(primary_key=True)
    source_id: Mapped[int] = mapped_column(ForeignKey("news_sources.id", ondelete="CASCADE"), index=True, nullable=False)
    integration_type: Mapped[str] = mapped_column(String(50), nullable=False)
    credentials: Mapped[Optional[dict]] = mapped_column(JSONB)
    config: Mapped[Optional[dict]] = mapped_column(JSONB)
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    last_sync_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    sync_status: Mapped[Optional[str]] = mapped_column(String(50))

    source = relationship("NewsSource", back_populates="integrations")


class CollectionJob(Base, TimestampMixin):
    __tablename__ = "collection_jobs"

    id: Mapped[int] = mapped_column(primary_key=True)
    source_id: Mapped[Optional[int]] = mapped_column(ForeignKey("news_sources.id", ondelete="CASCADE"), index=True)
    monitoring_rule_id: Mapped[Optional[int]] = mapped_column(ForeignKey("monitoring_rules.id", ondelete="SET NULL"), index=True)
    job_type: Mapped[str] = mapped_column(String(50), nullable=False)
    status: Mapped[str] = mapped_column(String(20), index=True, default="pending")
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    items_collected: Mapped[int] = mapped_column(default=0)
    error_message: Mapped[Optional[str]] = mapped_column(Text)
    config: Mapped[Optional[dict]] = mapped_column(JSONB)

    source = relationship("NewsSource", back_populates="collection_jobs")
    monitoring_rule = relationship("MonitoringRule", back_populates="collection_jobs")

    __table_args__ = (
        Index("ix_collection_jobs_status_created", "status", "created_at"),
        Index("ix_collection_jobs_source_created", "source_id", "created_at"),
    )


class MonitoringRule(Base, TimestampMixin):
    __tablename__ = "monitoring_rules"

    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    keywords: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    hashtags: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    platforms: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    languages: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    config: Mapped[Optional[dict]] = mapped_column(JSONB)
    interval_minutes: Mapped[int] = mapped_column(default=60, nullable=False)
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=True, index=True, nullable=False)
    last_run_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    last_run_status: Mapped[Optional[str]] = mapped_column(String(50))

    owner = relationship("User")
    collection_jobs = relationship("CollectionJob", back_populates="monitoring_rule")


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    action: Mapped[str] = mapped_column(String(100), index=True, nullable=False)
    resource_type: Mapped[Optional[str]] = mapped_column(String(50))
    resource_id: Mapped[Optional[int]] = mapped_column()
    details: Mapped[Optional[dict]] = mapped_column(JSONB)
    ip_address: Mapped[Optional[str]] = mapped_column(String(45))
    user_agent: Mapped[Optional[str]] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), index=True, nullable=False
    )

    user = relationship("User", back_populates="audit_logs")

    __table_args__ = (
        Index("ix_audit_logs_user_action", "user_id", "action"),
        Index("ix_audit_logs_user_created", "user_id", "created_at"),
    )


# ---------------- Phase 5: AI intelligence ----------------

class SocialEntity(Base):
    """Entity mention extracted from a social post (traceable to the post)."""
    __tablename__ = "social_entities"

    id: Mapped[int] = mapped_column(primary_key=True)
    social_post_id: Mapped[int] = mapped_column(ForeignKey("social_posts.id", ondelete="CASCADE"), index=True, nullable=False)
    entity_id: Mapped[int] = mapped_column(ForeignKey("entities.id", ondelete="CASCADE"), index=True, nullable=False)
    relevance_score: Mapped[float] = mapped_column(default=1.0)
    confidence: Mapped[Optional[float]] = mapped_column()
    mention_text: Mapped[Optional[str]] = mapped_column(String(255))
    language: Mapped[Optional[str]] = mapped_column(String(10))
    model: Mapped[Optional[str]] = mapped_column(String(100))
    extracted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))

    __table_args__ = (UniqueConstraint("social_post_id", "entity_id", name="uq_social_entity"),)


class EventSocialSource(Base):
    """Social post associated with an event cluster."""
    __tablename__ = "event_social_sources"

    id: Mapped[int] = mapped_column(primary_key=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("events.id", ondelete="CASCADE"), index=True, nullable=False)
    social_post_id: Mapped[int] = mapped_column(ForeignKey("social_posts.id", ondelete="CASCADE"), index=True, nullable=False)
    relation: Mapped[str] = mapped_column(String(50), default="related")
    confidence: Mapped[Optional[float]] = mapped_column()
    reason: Mapped[Optional[str]] = mapped_column(Text)
    review_status: Mapped[str] = mapped_column(String(50), default="auto", index=True, nullable=False)

    __table_args__ = (UniqueConstraint("event_id", "social_post_id", name="uq_event_social_source"),)


class ArticleSummary(Base, TimestampMixin):
    """AI-generated summary of one article. Always labeled AI-generated;
    never replaces the source summary/content."""
    __tablename__ = "article_summaries"

    id: Mapped[int] = mapped_column(primary_key=True)
    news_article_id: Mapped[int] = mapped_column(ForeignKey("news_articles.id", ondelete="CASCADE"), unique=True, index=True, nullable=False)
    short_summary: Mapped[Optional[str]] = mapped_column(Text)
    detailed_summary: Mapped[Optional[str]] = mapped_column(Text)
    key_points: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    main_entities: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    important_dates: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    important_locations: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    related_developments: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    language: Mapped[Optional[str]] = mapped_column(String(10))
    input_scope: Mapped[str] = mapped_column(String(20), default="full", nullable=False)
    provider: Mapped[Optional[str]] = mapped_column(String(50))
    model: Mapped[Optional[str]] = mapped_column(String(100))
    generated_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))


class ArticleTranslation(Base):
    """Machine translation stored separately; originals are never overwritten."""
    __tablename__ = "article_translations"

    id: Mapped[int] = mapped_column(primary_key=True)
    news_article_id: Mapped[int] = mapped_column(ForeignKey("news_articles.id", ondelete="CASCADE"), index=True, nullable=False)
    source_language: Mapped[str] = mapped_column(String(10), nullable=False)
    target_language: Mapped[str] = mapped_column(String(10), nullable=False)
    translated_title: Mapped[Optional[str]] = mapped_column(Text)
    translated_summary: Mapped[Optional[str]] = mapped_column(Text)
    translated_content: Mapped[Optional[str]] = mapped_column(Text)
    provider: Mapped[Optional[str]] = mapped_column(String(50))
    model: Mapped[Optional[str]] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), index=True, nullable=False
    )

    __table_args__ = (
        UniqueConstraint("news_article_id", "source_language", "target_language", name="uq_article_translation"),
    )


class Claim(Base):
    """Factual claim extracted from one report. `status` describes the
    available reporting evidence only — never absolute truth."""
    __tablename__ = "claims"

    id: Mapped[int] = mapped_column(primary_key=True)
    news_article_id: Mapped[Optional[int]] = mapped_column(ForeignKey("news_articles.id", ondelete="CASCADE"), index=True)
    social_post_id: Mapped[Optional[int]] = mapped_column(ForeignKey("social_posts.id", ondelete="CASCADE"), index=True)
    claim_text: Mapped[str] = mapped_column(Text, nullable=False)
    language: Mapped[Optional[str]] = mapped_column(String(10))
    status: Mapped[str] = mapped_column(String(30), default="REPORTED", index=True, nullable=False)
    provider: Mapped[Optional[str]] = mapped_column(String(50))
    model: Mapped[Optional[str]] = mapped_column(String(100))
    extracted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), index=True, nullable=False
    )
    evidence: Mapped[Optional[dict]] = mapped_column(JSONB)


class AIJob(Base, TimestampMixin):
    """Background AI processing job (queue-based; duplicates prevented)."""
    __tablename__ = "ai_jobs"

    id: Mapped[int] = mapped_column(primary_key=True)
    job_type: Mapped[str] = mapped_column(String(50), index=True, nullable=False)
    status: Mapped[str] = mapped_column(String(20), index=True, default="pending", nullable=False)
    news_article_id: Mapped[Optional[int]] = mapped_column(ForeignKey("news_articles.id", ondelete="CASCADE"), index=True)
    social_post_id: Mapped[Optional[int]] = mapped_column(ForeignKey("social_posts.id", ondelete="CASCADE"), index=True)
    target_language: Mapped[Optional[str]] = mapped_column(String(10))
    provider: Mapped[Optional[str]] = mapped_column(String(50))
    model: Mapped[Optional[str]] = mapped_column(String(100))
    attempts: Mapped[int] = mapped_column(default=0, nullable=False)
    max_attempts: Mapped[int] = mapped_column(default=3, nullable=False)
    error_message: Mapped[Optional[str]] = mapped_column(Text)
    result: Mapped[Optional[dict]] = mapped_column(JSONB)
    requested_by: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        Index("ix_ai_jobs_pending", "status", "created_at"),
    )


# ---------------- Phase 6: maps, alerts, notifications, reporting ----------------

class AlertRule(Base, TimestampMixin):
    """User-owned alert rule. Evaluated incrementally by the alert engine."""
    __tablename__ = "alert_rules"

    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    keywords: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    hashtags: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    country_ids: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    cities: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    category_ids: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    entity_names: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    source_ids: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    platforms: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    event_statuses: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    min_confidence: Mapped[Optional[float]] = mapped_column()
    breaking_only: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    channels: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=True, index=True, nullable=False)
    last_evaluated_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))

    owner = relationship("User")
    matches = relationship("AlertMatch", back_populates="rule", cascade="all, delete-orphan")

    __table_args__ = (
        Index("ix_alert_rules_owner_enabled", "owner_id", "is_enabled"),
    )


class AlertMatch(Base):
    """One rule matched one record. Unique constraint prevents duplicates."""
    __tablename__ = "alert_matches"

    id: Mapped[int] = mapped_column(primary_key=True)
    rule_id: Mapped[int] = mapped_column(ForeignKey("alert_rules.id", ondelete="CASCADE"), index=True, nullable=False)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    record_type: Mapped[str] = mapped_column(String(20), index=True, nullable=False)  # article|social_post|event
    record_id: Mapped[int] = mapped_column(index=True, nullable=False)
    episode: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    match_reason: Mapped[str] = mapped_column(Text, nullable=False)
    notification_id: Mapped[Optional[int]] = mapped_column(ForeignKey("notifications.id", ondelete="SET NULL"), index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), index=True, nullable=False
    )

    rule = relationship("AlertRule", back_populates="matches")

    __table_args__ = (
        UniqueConstraint("rule_id", "record_type", "record_id", "episode", name="uq_alert_match_episode"),
        Index("ix_alert_matches_user_created", "user_id", "created_at"),
    )


class NotificationPreference(Base, TimestampMixin):
    __tablename__ = "notification_preferences"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True, index=True, nullable=False)
    in_app_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    browser_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    email_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    email_address: Mapped[Optional[str]] = mapped_column(String(255))


class Report(Base, TimestampMixin):
    """Generated report snapshot computed from real DB queries at generation time."""
    __tablename__ = "reports"

    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    template_key: Mapped[str] = mapped_column(String(50), index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    filters: Mapped[Optional[dict]] = mapped_column(JSONB)
    payload: Mapped[Optional[dict]] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(String(20), default="completed", index=True, nullable=False)
    error_message: Mapped[Optional[str]] = mapped_column(Text)
    period_start: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    period_end: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    generated_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))

    owner = relationship("User")


class ReportSchedule(Base, TimestampMixin):
    __tablename__ = "report_schedules"

    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    template_key: Mapped[str] = mapped_column(String(50), index=True, nullable=False)
    filters: Mapped[Optional[dict]] = mapped_column(JSONB)
    frequency: Mapped[str] = mapped_column(String(20), nullable=False)  # daily|weekly|monthly
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=True, index=True, nullable=False)
    next_run_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), index=True)
    last_run_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    last_status: Mapped[Optional[str]] = mapped_column(String(20))
    last_error: Mapped[Optional[str]] = mapped_column(Text)

    owner = relationship("User")
    executions = relationship("ReportExecution", back_populates="schedule", cascade="all, delete-orphan")

    __table_args__ = (
        Index("ix_report_schedules_due", "is_enabled", "next_run_at"),
    )


class ReportExecution(Base):
    __tablename__ = "report_executions"

    id: Mapped[int] = mapped_column(primary_key=True)
    schedule_id: Mapped[int] = mapped_column(ForeignKey("report_schedules.id", ondelete="CASCADE"), index=True, nullable=False)
    report_id: Mapped[Optional[int]] = mapped_column(ForeignKey("reports.id", ondelete="SET NULL"), index=True)
    status: Mapped[str] = mapped_column(String(20), index=True, nullable=False)  # running|completed|failed
    error_message: Mapped[Optional[str]] = mapped_column(Text)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), index=True, nullable=False
    )

    schedule = relationship("ReportSchedule", back_populates="executions")


# ---------------- Phase D Batch 4: Camera Persistence ----------------

class CameraSource(Base, TimestampMixin):
    """Registered camera source / provider (analogous to NewsSource).
    Represents one configured camera provider with its own credentials
    and health state. Disabling (is_enabled=False) archives the source
    without deleting its camera records.
    """
    __tablename__ = "camera_sources"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    provider: Mapped[str] = mapped_column(String(100), index=True, nullable=False)
    # Public base URL of the provider API (SSRF-validated before save).
    base_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    config: Mapped[Optional[dict]] = mapped_column(JSONB, nullable=True)
    is_enabled: Mapped[bool] = mapped_column(
        Boolean, default=True, nullable=False, index=True)
    last_sync_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True)
    sync_status: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    error_count: Mapped[int] = mapped_column(default=0, nullable=False)
    last_error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    last_success_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True)
    consecutive_failures: Mapped[int] = mapped_column(default=0, nullable=False)
    last_checked_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True)

    cameras = relationship("Camera", back_populates="source",
                           cascade="all, delete-orphan")


class Camera(Base, TimestampMixin):
    """Individual camera entry belonging to a registered CameraSource.
    All optional coordinate/URL fields stay None when the source did not
    provide them — nothing is invented. Snapshot/METADATA_ONLY is never
    promoted to LIVE_STREAM by persistence logic.
    """
    __tablename__ = "cameras"

    id: Mapped[int] = mapped_column(primary_key=True)
    source_id: Mapped[int] = mapped_column(
        ForeignKey("camera_sources.id", ondelete="CASCADE"),
        index=True, nullable=False)
    provider_camera_id: Mapped[str] = mapped_column(
        String(255), index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    source_url: Mapped[Optional[str]] = mapped_column(
        String(500), nullable=True)
    metadata_url: Mapped[Optional[str]] = mapped_column(
        String(500), nullable=True)
    content_type: Mapped[str] = mapped_column(
        String(50), nullable=False, index=True)
    camera_type: Mapped[str] = mapped_column(
        String(50), nullable=False, index=True)
    latitude: Mapped[Optional[float]] = mapped_column(nullable=True)
    longitude: Mapped[Optional[float]] = mapped_column(nullable=True)
    location_name: Mapped[Optional[str]] = mapped_column(
        String(255), nullable=True)
    country_code: Mapped[Optional[str]] = mapped_column(
        String(3), index=True, nullable=True)
    region: Mapped[Optional[str]] = mapped_column(
        String(100), index=True, nullable=True)
    status: Mapped[str] = mapped_column(
        String(50), nullable=False, index=True,
        default="unverified")
    verification_status: Mapped[Optional[str]] = mapped_column(
        String(50), nullable=True, index=True)
    last_checked_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True)
    last_seen_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True)
    is_enabled: Mapped[bool] = mapped_column(
        Boolean, default=True, nullable=False, index=True)
    cam_metadata: Mapped[Optional[dict]] = mapped_column(
        "metadata", JSONB, nullable=True)

    source = relationship("CameraSource", back_populates="cameras")

    __table_args__ = (
        UniqueConstraint("source_id", "provider_camera_id",
                         name="uq_camera_source_provider_camera_id"),
        Index("ix_cameras_provider_status", "source_id", "status"),
        Index("ix_cameras_content_type", "content_type"),
        Index("ix_cameras_country_region", "country_code", "region"),
        Index("ix_cameras_enabled_status", "is_enabled", "status"),
    )


class SatelliteScene(Base, TimestampMixin):
    """Satellite scene persistence model.

    Mirrors the domain SatelliteScene (Batch 3) without inventing any
    coordinates, timestamps, or quality values. All fields remain
    Optional until a provider reports them. Coordinates (bounding_box /
    geometry) are coverage geometry only — never treated as event
    locations or verified points.
    """
    __tablename__ = "satellite_scenes"

    id: Mapped[int] = mapped_column(primary_key=True)
    provider_id: Mapped[Optional[str]] = mapped_column(
        String(100), nullable=True, index=True)
    # Provider-assigned scene identifier.
    provider_scene_id: Mapped[Optional[str]] = mapped_column(
        String(255), nullable=True, index=True)
    product_id: Mapped[Optional[str]] = mapped_column(
        String(255), nullable=True)
    collection_id: Mapped[Optional[str]] = mapped_column(
        String(255), nullable=True)
    satellite_name: Mapped[Optional[str]] = mapped_column(
        String(255), nullable=True, index=True)
    sensor_name: Mapped[Optional[str]] = mapped_column(
        String(255), nullable=True)
    product_type: Mapped[Optional[str]] = mapped_column(
        String(100), nullable=True)
    source_url: Mapped[Optional[str]] = mapped_column(
        String(500), nullable=True)
    metadata_url: Mapped[Optional[str]] = mapped_column(
        String(500), nullable=True)
    # Bounding box stored as JSONB {west, south, east, north} — coverage
    # geometry only, never promoted to an event location.
    bounding_box: Mapped[Optional[dict]] = mapped_column(
        JSONB, nullable=True)
    geometry: Mapped[Optional[dict]] = mapped_column(
        JSONB, nullable=True)
    coordinate_reference_system: Mapped[Optional[str]] = mapped_column(
        String(50), nullable=True)
    spatial_resolution_meters: Mapped[Optional[float]] = mapped_column(
        nullable=True)
    acquisition_time: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True)
    published_time: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True)
    fetched_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True)
    processing_time: Mapped[Optional[float]] = mapped_column(nullable=True)
    cloud_cover_percentage: Mapped[Optional[float]] = mapped_column(
        nullable=True, index=True)
    band_information: Mapped[Optional[list]] = mapped_column(
        JSONB, nullable=True)
    processing_level: Mapped[Optional[str]] = mapped_column(
        String(50), nullable=True)
    quality_indicators: Mapped[Optional[dict]] = mapped_column(
        JSONB, nullable=True)
    availability_status: Mapped[Optional[str]] = mapped_column(
        String(50), nullable=True)
    acquisition_type: Mapped[Optional[str]] = mapped_column(
        String(50), nullable=True)
    acquisition_evidence: Mapped[Optional[str]] = mapped_column(
        Text, nullable=True)
    verification_status: Mapped[Optional[str]] = mapped_column(
        String(50), nullable=True, index=True)
    license: Mapped[Optional[str]] = mapped_column(
        Text, nullable=True)
    usage_constraints: Mapped[Optional[str]] = mapped_column(
        Text, nullable=True)
    metadata_verified_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True)
    last_checked_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True)
    source_status: Mapped[Optional[str]] = mapped_column(
        String(50), nullable=True)
    # Unknown provider fields preserved verbatim.
    extra: Mapped[Optional[dict]] = mapped_column(
        JSONB, nullable=True)

    __table_args__ = (
        UniqueConstraint("provider_id", "provider_scene_id",
                         name="uq_satellite_provider_scene_id"),
        Index("ix_satellite_scenes_provider_status",
              "provider_id", "source_status"),
        Index("ix_satellite_scenes_availability",
              "availability_status"),
        Index("ix_satellite_scenes_acquisition",
              "acquisition_type"),
        Index("ix_satellite_scenes_acquisition_time",
              "acquisition_time"),
        Index("ix_satellite_scenes_published_time",
              "published_time"),
        Index("ix_satellite_scenes_cloud_cover",
              "cloud_cover_percentage"),
        Index("ix_satellite_scenes_verified",
              "verification_status"),
    )
