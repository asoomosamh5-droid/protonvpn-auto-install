"""phase7 composite indexes for hot query paths

Revision ID: p7idx001
Revises: p6map001
Create Date: 2026-12-09

Audit (Phase 7, Task 8): single-column indexes already cover FKs and
timestamps. The composites below cover the filtered+ordered queries used
by map/timeline/report endpoints and the scheduler due-job scans.
Idempotent (IF NOT EXISTS).
"""
from typing import Sequence, Union

from alembic import op

revision: str = "p7idx001"
down_revision: Union[str, None] = "p6map001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_INDEXES = [
    ("ix_news_articles_source_published", "news_articles", "source_id, published_at"),
    ("ix_news_articles_language_published", "news_articles", "language, published_at"),
    ("ix_news_articles_verif_published", "news_articles", "verification_status, published_at"),
    ("ix_events_country_start", "events", "country_id, start_at"),
    ("ix_events_status_start", "events", "event_status, start_at"),
    ("ix_social_platform_published", "social_posts", "platform, published_at"),
    ("ix_notifications_user_read_created", "notifications", "user_id, is_read, created_at"),
    ("ix_collection_jobs_status_created", "collection_jobs", "status, created_at"),
    ("ix_collection_jobs_source_created", "collection_jobs", "source_id, created_at"),
    ("ix_report_schedules_due", "report_schedules", "is_enabled, next_run_at"),
    ("ix_alert_rules_owner_enabled", "alert_rules", "owner_id, is_enabled"),
    ("ix_audit_logs_user_created", "audit_logs", "user_id, created_at"),
]


def upgrade() -> None:
    for name, table, cols in _INDEXES:
        op.execute(f"CREATE INDEX IF NOT EXISTS {name} ON {table} ({cols})")


def downgrade() -> None:
    for name, _table, _cols in reversed(_INDEXES):
        op.execute(f"DROP INDEX IF EXISTS {name}")
