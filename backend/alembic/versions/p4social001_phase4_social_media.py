"""phase4 social monitoring + media intelligence

Revision ID: p4social001
Revises: 38c07cb06482
Create Date: 2026-12-09

Idempotent SQL (mirrors backend/migrations_phase4.sql) so it is safe on
databases already migrated by that script.
"""
from typing import Sequence, Union

from alembic import op

revision: str = "p4social001"
down_revision: Union[str, None] = "38c07cb06482"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE IF NOT EXISTS monitoring_rules (
            id SERIAL PRIMARY KEY,
            owner_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            name VARCHAR(255) NOT NULL,
            keywords JSONB NOT NULL DEFAULT '[]'::jsonb,
            hashtags JSONB NOT NULL DEFAULT '[]'::jsonb,
            platforms JSONB NOT NULL DEFAULT '[]'::jsonb,
            languages JSONB NOT NULL DEFAULT '[]'::jsonb,
            config JSONB,
            interval_minutes INTEGER NOT NULL DEFAULT 60,
            is_enabled BOOLEAN NOT NULL DEFAULT true,
            last_run_at TIMESTAMP WITH TIME ZONE,
            last_run_status VARCHAR(50),
            created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now(),
            updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now()
        )
    """)
    op.execute("CREATE INDEX IF NOT EXISTS ix_monitoring_rules_owner_enabled ON monitoring_rules (owner_id, is_enabled)")
    op.execute("ALTER TABLE media_assets ADD COLUMN IF NOT EXISTS social_post_id INTEGER REFERENCES social_posts(id) ON DELETE CASCADE")
    op.execute("ALTER TABLE media_assets ADD COLUMN IF NOT EXISTS thumbnail_url VARCHAR(500)")
    op.execute("ALTER TABLE media_assets ADD COLUMN IF NOT EXISTS platform VARCHAR(50)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_media_assets_social_post ON media_assets (social_post_id)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_media_assets_platform ON media_assets (platform)")
    op.execute("ALTER TABLE collection_jobs ALTER COLUMN source_id DROP NOT NULL")
    op.execute("ALTER TABLE collection_jobs ADD COLUMN IF NOT EXISTS monitoring_rule_id INTEGER REFERENCES monitoring_rules(id) ON DELETE SET NULL")
    op.execute("CREATE INDEX IF NOT EXISTS ix_collection_jobs_rule ON collection_jobs (monitoring_rule_id)")


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_collection_jobs_rule")
    op.execute("ALTER TABLE collection_jobs DROP COLUMN IF EXISTS monitoring_rule_id")
    op.execute("DROP INDEX IF EXISTS ix_media_assets_platform")
    op.execute("DROP INDEX IF EXISTS ix_media_assets_social_post")
    op.execute("ALTER TABLE media_assets DROP COLUMN IF EXISTS platform")
    op.execute("ALTER TABLE media_assets DROP COLUMN IF EXISTS thumbnail_url")
    op.execute("ALTER TABLE media_assets DROP COLUMN IF EXISTS social_post_id")
    op.execute("DROP INDEX IF EXISTS ix_monitoring_rules_owner_enabled")
    op.execute("DROP TABLE IF EXISTS monitoring_rules")
