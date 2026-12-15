-- Phase 4 migration: social monitoring rules + multimedia intelligence.
-- Idempotent; safe to run repeatedly. Existing Phase 1-3 schema untouched otherwise.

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
);
CREATE INDEX IF NOT EXISTS ix_monitoring_rules_owner_enabled
    ON monitoring_rules (owner_id, is_enabled);

-- Media assets: link to social posts, platform attribution, thumbnail preview URL.
ALTER TABLE media_assets ADD COLUMN IF NOT EXISTS social_post_id INTEGER REFERENCES social_posts(id) ON DELETE CASCADE;
ALTER TABLE media_assets ADD COLUMN IF NOT EXISTS thumbnail_url VARCHAR(500);
ALTER TABLE media_assets ADD COLUMN IF NOT EXISTS platform VARCHAR(50);
CREATE INDEX IF NOT EXISTS ix_media_assets_social_post ON media_assets (social_post_id);
CREATE INDEX IF NOT EXISTS ix_media_assets_platform ON media_assets (platform);

-- Collection jobs: allow rule/social one-off runs without a news source.
ALTER TABLE collection_jobs ALTER COLUMN source_id DROP NOT NULL;
ALTER TABLE collection_jobs ADD COLUMN IF NOT EXISTS monitoring_rule_id INTEGER REFERENCES monitoring_rules(id) ON DELETE SET NULL;
CREATE INDEX IF NOT EXISTS ix_collection_jobs_rule ON collection_jobs (monitoring_rule_id);
