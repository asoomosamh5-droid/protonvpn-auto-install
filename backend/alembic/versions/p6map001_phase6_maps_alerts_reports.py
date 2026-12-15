"""phase6 maps/alerts/notifications/reports

Revision ID: p6map001
Revises: p5ai0002
Create Date: 2026-12-09

Idempotent SQL (mirrors backend/migrations_phase6.sql).
"""
from typing import Sequence, Union

from alembic import op

revision: str = "p6map001"
down_revision: Union[str, None] = "p5ai0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute('ALTER TABLE countries ADD COLUMN IF NOT EXISTS latitude DOUBLE PRECISION')
    op.execute('ALTER TABLE countries ADD COLUMN IF NOT EXISTS longitude DOUBLE PRECISION')
    op.execute('ALTER TABLE countries ADD COLUMN IF NOT EXISTS coordinate_source VARCHAR(100)')
    op.execute('ALTER TABLE countries ADD COLUMN IF NOT EXISTS verification_status VARCHAR(50)')
    op.execute('ALTER TABLE locations ADD COLUMN IF NOT EXISTS coordinate_source VARCHAR(100)')
    op.execute('ALTER TABLE locations ADD COLUMN IF NOT EXISTS verification_status VARCHAR(50)')
    op.execute('ALTER TABLE locations ADD COLUMN IF NOT EXISTS precision VARCHAR(30)')
    op.execute('ALTER TABLE locations ADD COLUMN IF NOT EXISTS original_text VARCHAR(255)')
    op.execute('ALTER TABLE notifications ADD COLUMN IF NOT EXISTS read_at TIMESTAMP WITH TIME ZONE')
    op.execute('ALTER TABLE notifications ADD COLUMN IF NOT EXISTS is_archived BOOLEAN NOT NULL DEFAULT false')
    op.execute('ALTER TABLE notifications ADD COLUMN IF NOT EXISTS payload JSONB')
    op.execute("CREATE TABLE IF NOT EXISTS alert_rules (\n    id SERIAL PRIMARY KEY,\n    owner_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,\n    name VARCHAR(255) NOT NULL,\n    keywords JSONB NOT NULL DEFAULT '[]'::jsonb,\n    hashtags JSONB NOT NULL DEFAULT '[]'::jsonb,\n    country_ids JSONB NOT NULL DEFAULT '[]'::jsonb,\n    cities JSONB NOT NULL DEFAULT '[]'::jsonb,\n    category_ids JSONB NOT NULL DEFAULT '[]'::jsonb,\n    entity_names JSONB NOT NULL DEFAULT '[]'::jsonb,\n    source_ids JSONB NOT NULL DEFAULT '[]'::jsonb,\n    platforms JSONB NOT NULL DEFAULT '[]'::jsonb,\n    event_statuses JSONB NOT NULL DEFAULT '[]'::jsonb,\n    min_confidence DOUBLE PRECISION,\n    breaking_only BOOLEAN NOT NULL DEFAULT false,\n    channels JSONB NOT NULL DEFAULT '[]'::jsonb,\n    is_enabled BOOLEAN NOT NULL DEFAULT true,\n    last_evaluated_at TIMESTAMP WITH TIME ZONE,\n    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now(),\n    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now()\n)")
    op.execute('CREATE INDEX IF NOT EXISTS ix_alert_rules_owner ON alert_rules (owner_id)')
    op.execute('CREATE INDEX IF NOT EXISTS ix_alert_rules_enabled ON alert_rules (is_enabled)')
    op.execute('CREATE TABLE IF NOT EXISTS alert_matches (\n    id SERIAL PRIMARY KEY,\n    rule_id INTEGER NOT NULL REFERENCES alert_rules(id) ON DELETE CASCADE,\n    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,\n    record_type VARCHAR(20) NOT NULL,\n    record_id INTEGER NOT NULL,\n    match_reason TEXT NOT NULL,\n    notification_id INTEGER REFERENCES notifications(id) ON DELETE SET NULL,\n    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now(),\n    CONSTRAINT uq_alert_match_once UNIQUE (rule_id, record_type, record_id)\n)')
    op.execute('CREATE INDEX IF NOT EXISTS ix_alert_matches_user_created ON alert_matches (user_id, created_at)')
    op.execute('CREATE TABLE IF NOT EXISTS notification_preferences (\n    id SERIAL PRIMARY KEY,\n    user_id INTEGER NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,\n    in_app_enabled BOOLEAN NOT NULL DEFAULT true,\n    browser_enabled BOOLEAN NOT NULL DEFAULT false,\n    email_enabled BOOLEAN NOT NULL DEFAULT false,\n    email_address VARCHAR(255),\n    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now(),\n    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now()\n)')
    op.execute("CREATE TABLE IF NOT EXISTS reports (\n    id SERIAL PRIMARY KEY,\n    owner_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,\n    template_key VARCHAR(50) NOT NULL,\n    title VARCHAR(255) NOT NULL,\n    filters JSONB,\n    payload JSONB,\n    status VARCHAR(20) NOT NULL DEFAULT 'completed',\n    error_message TEXT,\n    period_start TIMESTAMP WITH TIME ZONE,\n    period_end TIMESTAMP WITH TIME ZONE,\n    generated_at TIMESTAMP WITH TIME ZONE,\n    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now(),\n    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now()\n)")
    op.execute('CREATE INDEX IF NOT EXISTS ix_reports_owner ON reports (owner_id)')
    op.execute('CREATE INDEX IF NOT EXISTS ix_reports_template ON reports (template_key)')
    op.execute('CREATE TABLE IF NOT EXISTS report_schedules (\n    id SERIAL PRIMARY KEY,\n    owner_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,\n    name VARCHAR(255) NOT NULL,\n    template_key VARCHAR(50) NOT NULL,\n    filters JSONB,\n    frequency VARCHAR(20) NOT NULL,\n    is_enabled BOOLEAN NOT NULL DEFAULT true,\n    next_run_at TIMESTAMP WITH TIME ZONE,\n    last_run_at TIMESTAMP WITH TIME ZONE,\n    last_status VARCHAR(20),\n    last_error TEXT,\n    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now(),\n    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now()\n)')
    op.execute('CREATE INDEX IF NOT EXISTS ix_report_schedules_owner ON report_schedules (owner_id)')
    op.execute('CREATE INDEX IF NOT EXISTS ix_report_schedules_next ON report_schedules (next_run_at)')
    op.execute('CREATE TABLE IF NOT EXISTS report_executions (\n    id SERIAL PRIMARY KEY,\n    schedule_id INTEGER NOT NULL REFERENCES report_schedules(id) ON DELETE CASCADE,\n    report_id INTEGER REFERENCES reports(id) ON DELETE SET NULL,\n    status VARCHAR(20) NOT NULL,\n    error_message TEXT,\n    started_at TIMESTAMP WITH TIME ZONE,\n    finished_at TIMESTAMP WITH TIME ZONE,\n    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now()\n)')
    op.execute('CREATE INDEX IF NOT EXISTS ix_report_executions_schedule ON report_executions (schedule_id)')

def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS report_executions")
    op.execute("DROP TABLE IF EXISTS report_schedules")
    op.execute("DROP TABLE IF EXISTS reports")
    op.execute("DROP TABLE IF EXISTS notification_preferences")
    op.execute("DROP TABLE IF EXISTS alert_matches")
    op.execute("DROP TABLE IF EXISTS alert_rules")
    op.execute("ALTER TABLE notifications DROP COLUMN IF EXISTS payload")
    op.execute("ALTER TABLE notifications DROP COLUMN IF EXISTS is_archived")
    op.execute("ALTER TABLE notifications DROP COLUMN IF EXISTS read_at")
    op.execute("ALTER TABLE locations DROP COLUMN IF EXISTS original_text")
    op.execute("ALTER TABLE locations DROP COLUMN IF EXISTS precision")
    op.execute("ALTER TABLE locations DROP COLUMN IF EXISTS verification_status")
    op.execute("ALTER TABLE locations DROP COLUMN IF EXISTS coordinate_source")
    op.execute("ALTER TABLE countries DROP COLUMN IF EXISTS verification_status")
    op.execute("ALTER TABLE countries DROP COLUMN IF EXISTS coordinate_source")
    op.execute("ALTER TABLE countries DROP COLUMN IF EXISTS longitude")
    op.execute("ALTER TABLE countries DROP COLUMN IF EXISTS latitude")
