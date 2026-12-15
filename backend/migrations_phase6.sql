-- Phase 6: interactive maps, alerts, notifications, reporting.
-- Idempotent. Reversible via Alembic downgrade (p6map001).

ALTER TABLE countries ADD COLUMN IF NOT EXISTS latitude DOUBLE PRECISION;
ALTER TABLE countries ADD COLUMN IF NOT EXISTS longitude DOUBLE PRECISION;
ALTER TABLE countries ADD COLUMN IF NOT EXISTS coordinate_source VARCHAR(100);
ALTER TABLE countries ADD COLUMN IF NOT EXISTS verification_status VARCHAR(50);

ALTER TABLE locations ADD COLUMN IF NOT EXISTS coordinate_source VARCHAR(100);
ALTER TABLE locations ADD COLUMN IF NOT EXISTS verification_status VARCHAR(50);
ALTER TABLE locations ADD COLUMN IF NOT EXISTS precision VARCHAR(30);
ALTER TABLE locations ADD COLUMN IF NOT EXISTS original_text VARCHAR(255);

ALTER TABLE notifications ADD COLUMN IF NOT EXISTS read_at TIMESTAMP WITH TIME ZONE;
ALTER TABLE notifications ADD COLUMN IF NOT EXISTS is_archived BOOLEAN NOT NULL DEFAULT false;
ALTER TABLE notifications ADD COLUMN IF NOT EXISTS payload JSONB;

CREATE TABLE IF NOT EXISTS alert_rules (
    id SERIAL PRIMARY KEY,
    owner_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name VARCHAR(255) NOT NULL,
    keywords JSONB NOT NULL DEFAULT '[]'::jsonb,
    hashtags JSONB NOT NULL DEFAULT '[]'::jsonb,
    country_ids JSONB NOT NULL DEFAULT '[]'::jsonb,
    cities JSONB NOT NULL DEFAULT '[]'::jsonb,
    category_ids JSONB NOT NULL DEFAULT '[]'::jsonb,
    entity_names JSONB NOT NULL DEFAULT '[]'::jsonb,
    source_ids JSONB NOT NULL DEFAULT '[]'::jsonb,
    platforms JSONB NOT NULL DEFAULT '[]'::jsonb,
    event_statuses JSONB NOT NULL DEFAULT '[]'::jsonb,
    min_confidence DOUBLE PRECISION,
    breaking_only BOOLEAN NOT NULL DEFAULT false,
    channels JSONB NOT NULL DEFAULT '[]'::jsonb,
    is_enabled BOOLEAN NOT NULL DEFAULT true,
    last_evaluated_at TIMESTAMP WITH TIME ZONE,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now(),
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_alert_rules_owner ON alert_rules (owner_id);
CREATE INDEX IF NOT EXISTS ix_alert_rules_enabled ON alert_rules (is_enabled);

CREATE TABLE IF NOT EXISTS alert_matches (
    id SERIAL PRIMARY KEY,
    rule_id INTEGER NOT NULL REFERENCES alert_rules(id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    record_type VARCHAR(20) NOT NULL,
    record_id INTEGER NOT NULL,
    match_reason TEXT NOT NULL,
    notification_id INTEGER REFERENCES notifications(id) ON DELETE SET NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now(),
    CONSTRAINT uq_alert_match_once UNIQUE (rule_id, record_type, record_id)
);
CREATE INDEX IF NOT EXISTS ix_alert_matches_user_created ON alert_matches (user_id, created_at);

CREATE TABLE IF NOT EXISTS notification_preferences (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
    in_app_enabled BOOLEAN NOT NULL DEFAULT true,
    browser_enabled BOOLEAN NOT NULL DEFAULT false,
    email_enabled BOOLEAN NOT NULL DEFAULT false,
    email_address VARCHAR(255),
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now(),
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS reports (
    id SERIAL PRIMARY KEY,
    owner_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    template_key VARCHAR(50) NOT NULL,
    title VARCHAR(255) NOT NULL,
    filters JSONB,
    payload JSONB,
    status VARCHAR(20) NOT NULL DEFAULT 'completed',
    error_message TEXT,
    period_start TIMESTAMP WITH TIME ZONE,
    period_end TIMESTAMP WITH TIME ZONE,
    generated_at TIMESTAMP WITH TIME ZONE,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now(),
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_reports_owner ON reports (owner_id);
CREATE INDEX IF NOT EXISTS ix_reports_template ON reports (template_key);

CREATE TABLE IF NOT EXISTS report_schedules (
    id SERIAL PRIMARY KEY,
    owner_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name VARCHAR(255) NOT NULL,
    template_key VARCHAR(50) NOT NULL,
    filters JSONB,
    frequency VARCHAR(20) NOT NULL,
    is_enabled BOOLEAN NOT NULL DEFAULT true,
    next_run_at TIMESTAMP WITH TIME ZONE,
    last_run_at TIMESTAMP WITH TIME ZONE,
    last_status VARCHAR(20),
    last_error TEXT,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now(),
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_report_schedules_owner ON report_schedules (owner_id);
CREATE INDEX IF NOT EXISTS ix_report_schedules_next ON report_schedules (next_run_at);

CREATE TABLE IF NOT EXISTS report_executions (
    id SERIAL PRIMARY KEY,
    schedule_id INTEGER NOT NULL REFERENCES report_schedules(id) ON DELETE CASCADE,
    report_id INTEGER REFERENCES reports(id) ON DELETE SET NULL,
    status VARCHAR(20) NOT NULL,
    error_message TEXT,
    started_at TIMESTAMP WITH TIME ZONE,
    finished_at TIMESTAMP WITH TIME ZONE,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_report_executions_schedule ON report_executions (schedule_id);
