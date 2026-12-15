-- Phase 5 migration: AI intelligence, entity extraction, event analysis.
-- Idempotent; safe to run repeatedly. Existing Phase 1-4 schema preserved.
-- Semantic search note: pgvector is NOT installed in this PostgreSQL
-- (checked pg_extension: no 'vector', no 'pg_trgm'). No vector columns are
-- created and semantic search is reported unavailable; keyword/entity
-- search is used instead (see /ai/status). Install pgvector to enable it.

ALTER TABLE entities ADD COLUMN IF NOT EXISTS aliases JSONB NOT NULL DEFAULT '[]'::jsonb;

ALTER TABLE news_entities ADD COLUMN IF NOT EXISTS confidence DOUBLE PRECISION;
ALTER TABLE news_entities ADD COLUMN IF NOT EXISTS mention_text VARCHAR(255);
ALTER TABLE news_entities ADD COLUMN IF NOT EXISTS language VARCHAR(10);
ALTER TABLE news_entities ADD COLUMN IF NOT EXISTS model VARCHAR(100);
ALTER TABLE news_entities ADD COLUMN IF NOT EXISTS extracted_at TIMESTAMP WITH TIME ZONE;

CREATE TABLE IF NOT EXISTS social_entities (
    id SERIAL PRIMARY KEY,
    social_post_id INTEGER NOT NULL REFERENCES social_posts(id) ON DELETE CASCADE,
    entity_id INTEGER NOT NULL REFERENCES entities(id) ON DELETE CASCADE,
    relevance_score DOUBLE PRECISION NOT NULL DEFAULT 1.0,
    confidence DOUBLE PRECISION,
    mention_text VARCHAR(255),
    language VARCHAR(10),
    model VARCHAR(100),
    extracted_at TIMESTAMP WITH TIME ZONE,
    CONSTRAINT uq_social_entity UNIQUE (social_post_id, entity_id)
);
CREATE INDEX IF NOT EXISTS ix_social_entities_post ON social_entities (social_post_id);
CREATE INDEX IF NOT EXISTS ix_social_entities_entity ON social_entities (entity_id);

ALTER TABLE events ADD COLUMN IF NOT EXISTS verification_status VARCHAR(50) NOT NULL DEFAULT 'unverified';
ALTER TABLE events ADD COLUMN IF NOT EXISTS event_status VARCHAR(50) NOT NULL DEFAULT 'detected';
ALTER TABLE events ADD COLUMN IF NOT EXISTS ai_summary TEXT;
ALTER TABLE events ADD COLUMN IF NOT EXISTS ai_model VARCHAR(100);
ALTER TABLE events ADD COLUMN IF NOT EXISTS summary_generated_at TIMESTAMP WITH TIME ZONE;
CREATE INDEX IF NOT EXISTS ix_events_status ON events (event_status, verification_status);

ALTER TABLE event_sources ADD COLUMN IF NOT EXISTS confidence DOUBLE PRECISION;
ALTER TABLE event_sources ADD COLUMN IF NOT EXISTS reason TEXT;
ALTER TABLE event_sources ADD COLUMN IF NOT EXISTS review_status VARCHAR(50) NOT NULL DEFAULT 'auto';
CREATE INDEX IF NOT EXISTS ix_event_sources_review ON event_sources (review_status);

CREATE TABLE IF NOT EXISTS event_social_sources (
    id SERIAL PRIMARY KEY,
    event_id INTEGER NOT NULL REFERENCES events(id) ON DELETE CASCADE,
    social_post_id INTEGER NOT NULL REFERENCES social_posts(id) ON DELETE CASCADE,
    relation VARCHAR(50) NOT NULL DEFAULT 'related',
    confidence DOUBLE PRECISION,
    reason TEXT,
    review_status VARCHAR(50) NOT NULL DEFAULT 'auto',
    CONSTRAINT uq_event_social_source UNIQUE (event_id, social_post_id)
);
CREATE INDEX IF NOT EXISTS ix_event_social_event ON event_social_sources (event_id);
CREATE INDEX IF NOT EXISTS ix_event_social_post ON event_social_sources (social_post_id);

CREATE TABLE IF NOT EXISTS article_summaries (
    id SERIAL PRIMARY KEY,
    news_article_id INTEGER NOT NULL UNIQUE REFERENCES news_articles(id) ON DELETE CASCADE,
    short_summary TEXT,
    detailed_summary TEXT,
    key_points JSONB NOT NULL DEFAULT '[]'::jsonb,
    main_entities JSONB NOT NULL DEFAULT '[]'::jsonb,
    important_dates JSONB NOT NULL DEFAULT '[]'::jsonb,
    important_locations JSONB NOT NULL DEFAULT '[]'::jsonb,
    related_developments JSONB NOT NULL DEFAULT '[]'::jsonb,
    language VARCHAR(10),
    input_scope VARCHAR(20) NOT NULL DEFAULT 'full',
    provider VARCHAR(100),
    model VARCHAR(100),
    generated_at TIMESTAMP WITH TIME ZONE,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now(),
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS article_translations (
    id SERIAL PRIMARY KEY,
    news_article_id INTEGER NOT NULL REFERENCES news_articles(id) ON DELETE CASCADE,
    source_language VARCHAR(10) NOT NULL,
    target_language VARCHAR(10) NOT NULL,
    translated_title TEXT,
    translated_summary TEXT,
    translated_content TEXT,
    provider VARCHAR(100),
    model VARCHAR(100),
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now(),
    CONSTRAINT uq_article_translation UNIQUE (news_article_id, source_language, target_language)
);
CREATE INDEX IF NOT EXISTS ix_article_translations_article ON article_translations (news_article_id);

CREATE TABLE IF NOT EXISTS claims (
    id SERIAL PRIMARY KEY,
    news_article_id INTEGER REFERENCES news_articles(id) ON DELETE CASCADE,
    social_post_id INTEGER REFERENCES social_posts(id) ON DELETE CASCADE,
    claim_text TEXT NOT NULL,
    language VARCHAR(10),
    status VARCHAR(30) NOT NULL DEFAULT 'REPORTED',
    provider VARCHAR(100),
    model VARCHAR(100),
    extracted_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now(),
    evidence JSONB
);
CREATE INDEX IF NOT EXISTS ix_claims_article ON claims (news_article_id);
CREATE INDEX IF NOT EXISTS ix_claims_status ON claims (status);
CREATE INDEX IF NOT EXISTS ix_claims_extracted ON claims (extracted_at);

CREATE TABLE IF NOT EXISTS ai_jobs (
    id SERIAL PRIMARY KEY,
    job_type VARCHAR(50) NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'pending',
    news_article_id INTEGER REFERENCES news_articles(id) ON DELETE CASCADE,
    social_post_id INTEGER REFERENCES social_posts(id) ON DELETE CASCADE,
    target_language VARCHAR(10),
    provider VARCHAR(100),
    model VARCHAR(100),
    attempts INTEGER NOT NULL DEFAULT 0,
    max_attempts INTEGER NOT NULL DEFAULT 3,
    error_message TEXT,
    result JSONB,
    requested_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    started_at TIMESTAMP WITH TIME ZONE,
    finished_at TIMESTAMP WITH TIME ZONE,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now(),
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_ai_jobs_type_status ON ai_jobs (job_type, status);
CREATE INDEX IF NOT EXISTS ix_ai_jobs_pending ON ai_jobs (status, created_at);
CREATE INDEX IF NOT EXISTS ix_ai_jobs_article ON ai_jobs (news_article_id);
