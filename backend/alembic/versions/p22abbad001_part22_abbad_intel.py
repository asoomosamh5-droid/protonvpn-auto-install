"""Part 22 (ABBAD INTEL): account workflow, honest news time fields,
dedup fingerprints/groups, threat assessment, source health, new categories.

Revision ID: p22abbad001
Revises: p7idx001
Create Date: 2026-12-09

Additive and reversible. No existing table/row is dropped or rewritten
except nullable-flag changes and value backfills:
- users: +username (unique, nullable), +account_status (backfilled from
  is_active), +must_change_password (default false).
- news_articles: published_at becomes nullable (missing source dates stay
  missing — never fabricated from ingestion time), +published_at_source,
  +source_updated_at/+first_seen_at/+fetched_at/+last_checked_at
  (first_seen/fetched backfilled from created_at for legacy rows),
  +dedup fingerprints/group id, +threat/importance/region assessment
  fields and manual-review override fields.
- news_sources: +last_error/+last_success_at/+consecutive_failures/
  +last_checked_at/+collect_interval_seconds (backfilled from sync fields).
- social_posts: published_at becomes nullable (same honesty rule).
- categories: +energy, +maritime, +cybersecurity (only if absent).

Downgrade restores published_at NOT NULL by backfilling NULLs with
created_at (documented, data-preserving), drops added columns/indexes,
and deletes the three new categories only when no article references them.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "p22abbad001"
down_revision: Union[str, None] = "p7idx001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_NEW_CATEGORIES = [
    ("Energy", "energy", "الطاقة", "#F59E0B"),
    ("Maritime", "maritime", "الشحن والملاحة البحرية", "#06B6D4"),
    ("Cybersecurity", "cybersecurity", "الأمن السيبراني", "#8B5CF6"),
]


def upgrade() -> None:
    # ---- users ------------------------------------------------------
    op.add_column("users", sa.Column("username", sa.String(100), nullable=True))
    op.add_column("users", sa.Column("account_status", sa.String(20),
                                     server_default="active", nullable=False))
    op.add_column("users", sa.Column("must_change_password", sa.Boolean(),
                                     server_default=sa.false(), nullable=False))
    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS ix_users_username ON users (username)")
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_users_account_status ON users (account_status)")
    op.execute(
        "UPDATE users SET account_status = CASE WHEN is_active THEN 'active' "
        "ELSE 'suspended' END")

    # ---- news_sources ----------------------------------------------
    op.add_column("news_sources", sa.Column("last_error", sa.Text(), nullable=True))
    op.add_column("news_sources", sa.Column("last_success_at",
                                            sa.DateTime(timezone=True), nullable=True))
    op.add_column("news_sources", sa.Column("consecutive_failures", sa.Integer(),
                                            server_default="0", nullable=False))
    op.add_column("news_sources", sa.Column("last_checked_at",
                                            sa.DateTime(timezone=True), nullable=True))
    op.add_column("news_sources", sa.Column("collect_interval_seconds",
                                            sa.Integer(), nullable=True))
    op.execute(
        "UPDATE news_sources SET "
        "consecutive_failures = CASE WHEN sync_status = 'error' "
        "THEN GREATEST(error_count, 1) ELSE 0 END, "
        "last_success_at = CASE WHEN sync_status = 'ok' THEN last_sync_at END")

    # ---- news_articles: honest timestamps ---------------------------
    op.alter_column("news_articles", "published_at", nullable=True)
    op.add_column("news_articles", sa.Column("published_at_source",
                                             sa.String(30), nullable=True))
    op.add_column("news_articles", sa.Column("source_updated_at",
                                             sa.DateTime(timezone=True), nullable=True))
    op.add_column("news_articles", sa.Column("first_seen_at",
                                             sa.DateTime(timezone=True), nullable=True))
    op.add_column("news_articles", sa.Column("fetched_at",
                                             sa.DateTime(timezone=True), nullable=True))
    op.add_column("news_articles", sa.Column("last_checked_at",
                                             sa.DateTime(timezone=True), nullable=True))
    op.execute(
        "UPDATE news_articles SET first_seen_at = created_at, "
        "fetched_at = created_at, "
        "published_at_source = CASE WHEN published_at IS NOT NULL "
        "THEN 'legacy_import' END")

    # ---- news_articles: dedup ----------------------------------------
    op.add_column("news_articles", sa.Column("dedup_fingerprint",
                                             sa.String(64), nullable=True, index=True))
    op.add_column("news_articles", sa.Column("title_fingerprint",
                                             sa.String(64), nullable=True, index=True))
    op.add_column("news_articles", sa.Column(
        "dedup_group_id", sa.Integer(),
        sa.ForeignKey("news_articles.id", ondelete="SET NULL"), nullable=True))
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_articles_dedup_group "
        "ON news_articles (dedup_group_id)")

    # ---- news_articles: threat assessment ----------------------------
    op.add_column("news_articles", sa.Column("threat_score", sa.Integer(), nullable=True))
    op.add_column("news_articles", sa.Column("threat_level", sa.String(20),
                                             nullable=True, index=True))
    op.add_column("news_articles", sa.Column("importance_score", sa.Integer(), nullable=True))
    op.add_column("news_articles", sa.Column("threat_factors",
                                             sa.dialects.postgresql.JSONB, nullable=True))
    op.add_column("news_articles", sa.Column("region_class", sa.String(30),
                                             nullable=True, index=True))
    op.add_column("news_articles", sa.Column("manual_threat_score", sa.Integer(), nullable=True))
    op.add_column("news_articles", sa.Column("manual_threat_level", sa.String(20), nullable=True))
    op.add_column("news_articles", sa.Column(
        "threat_reviewed_by", sa.Integer(),
        sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True))
    op.add_column("news_articles", sa.Column("threat_reviewed_at",
                                             sa.DateTime(timezone=True), nullable=True))
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_articles_first_seen "
        "ON news_articles (first_seen_at)")
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_articles_region_published "
        "ON news_articles (region_class, published_at)")

    # ---- social_posts: honest timestamps ------------------------------
    op.alter_column("social_posts", "published_at", nullable=True)
    op.add_column("social_posts", sa.Column("published_at_source",
                                            sa.String(30), nullable=True))
    op.add_column("social_posts", sa.Column("first_seen_at",
                                            sa.DateTime(timezone=True), nullable=True))
    op.add_column("social_posts", sa.Column("fetched_at",
                                            sa.DateTime(timezone=True), nullable=True))
    op.execute(
        "UPDATE social_posts SET first_seen_at = created_at, fetched_at = created_at, "
        "published_at_source = CASE WHEN published_at IS NOT NULL "
        "THEN 'legacy_import' END")

    # ---- categories ----------------------------------------------------
    for name_en, slug, _name_ar, color in _NEW_CATEGORIES:
        op.execute(
            "INSERT INTO categories (name, slug, color) "
            f"SELECT '{name_en}', '{slug}', '{color}' "
            f"WHERE NOT EXISTS (SELECT 1 FROM categories WHERE slug = '{slug}')")


def downgrade() -> None:
    # Categories first (only when unreferenced; articles keep theirs).
    op.execute(
        "DELETE FROM categories c WHERE c.slug IN ('energy','maritime','cybersecurity') "
        "AND NOT EXISTS (SELECT 1 FROM news_articles a WHERE a.category_id = c.id)")

    for col in ("fetched_at", "first_seen_at", "published_at_source"):
        op.drop_column("social_posts", col)
    op.execute(
        "UPDATE social_posts SET published_at = created_at WHERE published_at IS NULL")
    op.alter_column("social_posts", "published_at", nullable=False)

    for name in ("ix_articles_region_published", "ix_articles_first_seen",
                 "ix_articles_dedup_group"):
        op.execute(f"DROP INDEX IF EXISTS {name}")
    for col in ("threat_reviewed_at", "threat_reviewed_by", "manual_threat_level",
                "manual_threat_score", "region_class", "threat_factors",
                "importance_score", "threat_level", "threat_score",
                "dedup_group_id", "title_fingerprint", "dedup_fingerprint",
                "last_checked_at", "fetched_at", "first_seen_at",
                "source_updated_at", "published_at_source"):
        op.drop_column("news_articles", col)
    # Restore NOT NULL: rows without a source date take their ingestion
    # time (legacy behavior) so no row is lost.
    op.execute(
        "UPDATE news_articles SET published_at = created_at WHERE published_at IS NULL")
    op.alter_column("news_articles", "published_at", nullable=False)

    for col in ("collect_interval_seconds", "last_checked_at",
                "consecutive_failures", "last_success_at", "last_error"):
        op.drop_column("news_sources", col)

    op.execute("DROP INDEX IF EXISTS ix_users_account_status")
    op.execute("DROP INDEX IF EXISTS ix_users_username")
    for col in ("must_change_password", "account_status", "username"):
        op.drop_column("users", col)
