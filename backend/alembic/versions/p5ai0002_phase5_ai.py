"""phase5 AI intelligence, entities, events, summaries, translations, claims, jobs

Revision ID: p5ai0002
Revises: p4social001
Create Date: 2026-12-09

Idempotent SQL (mirrors backend/migrations_phase5.sql). pgvector is not
installed in this PostgreSQL, so no vector columns are created; semantic
search is reported unavailable in /ai/status.
"""
from typing import Sequence, Union

from alembic import op

revision: str = "p5ai0002"
down_revision: Union[str, None] = "p4social001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("ALTER TABLE entities ADD COLUMN IF NOT EXISTS aliases JSONB NOT NULL DEFAULT '[]'::jsonb")
    op.execute('ALTER TABLE news_entities ADD COLUMN IF NOT EXISTS confidence DOUBLE PRECISION')
    op.execute('ALTER TABLE news_entities ADD COLUMN IF NOT EXISTS mention_text VARCHAR(255)')
    op.execute('ALTER TABLE news_entities ADD COLUMN IF NOT EXISTS language VARCHAR(10)')
    op.execute('ALTER TABLE news_entities ADD COLUMN IF NOT EXISTS model VARCHAR(100)')
    op.execute('ALTER TABLE news_entities ADD COLUMN IF NOT EXISTS extracted_at TIMESTAMP WITH TIME ZONE')
    op.execute('CREATE TABLE IF NOT EXISTS social_entities (\n    id SERIAL PRIMARY KEY,\n    social_post_id INTEGER NOT NULL REFERENCES social_posts(id) ON DELETE CASCADE,\n    entity_id INTEGER NOT NULL REFERENCES entities(id) ON DELETE CASCADE,\n    relevance_score DOUBLE PRECISION NOT NULL DEFAULT 1.0,\n    confidence DOUBLE PRECISION,\n    mention_text VARCHAR(255),\n    language VARCHAR(10),\n    model VARCHAR(100),\n    extracted_at TIMESTAMP WITH TIME ZONE,\n    CONSTRAINT uq_social_entity UNIQUE (social_post_id, entity_id)\n)')
    op.execute('CREATE INDEX IF NOT EXISTS ix_social_entities_post ON social_entities (social_post_id)')
    op.execute('CREATE INDEX IF NOT EXISTS ix_social_entities_entity ON social_entities (entity_id)')
    op.execute("ALTER TABLE events ADD COLUMN IF NOT EXISTS verification_status VARCHAR(50) NOT NULL DEFAULT 'unverified'")
    op.execute("ALTER TABLE events ADD COLUMN IF NOT EXISTS event_status VARCHAR(50) NOT NULL DEFAULT 'detected'")
    op.execute('ALTER TABLE events ADD COLUMN IF NOT EXISTS ai_summary TEXT')
    op.execute('ALTER TABLE events ADD COLUMN IF NOT EXISTS ai_model VARCHAR(100)')
    op.execute('ALTER TABLE events ADD COLUMN IF NOT EXISTS summary_generated_at TIMESTAMP WITH TIME ZONE')
    op.execute('CREATE INDEX IF NOT EXISTS ix_events_status ON events (event_status, verification_status)')
    op.execute('ALTER TABLE event_sources ADD COLUMN IF NOT EXISTS confidence DOUBLE PRECISION')
    op.execute('ALTER TABLE event_sources ADD COLUMN IF NOT EXISTS reason TEXT')
    op.execute("ALTER TABLE event_sources ADD COLUMN IF NOT EXISTS review_status VARCHAR(50) NOT NULL DEFAULT 'auto'")
    op.execute('CREATE INDEX IF NOT EXISTS ix_event_sources_review ON event_sources (review_status)')
    op.execute("CREATE TABLE IF NOT EXISTS event_social_sources (\n    id SERIAL PRIMARY KEY,\n    event_id INTEGER NOT NULL REFERENCES events(id) ON DELETE CASCADE,\n    social_post_id INTEGER NOT NULL REFERENCES social_posts(id) ON DELETE CASCADE,\n    relation VARCHAR(50) NOT NULL DEFAULT 'related',\n    confidence DOUBLE PRECISION,\n    reason TEXT,\n    review_status VARCHAR(50) NOT NULL DEFAULT 'auto',\n    CONSTRAINT uq_event_social_source UNIQUE (event_id, social_post_id)\n)")
    op.execute('CREATE INDEX IF NOT EXISTS ix_event_social_event ON event_social_sources (event_id)')
    op.execute('CREATE INDEX IF NOT EXISTS ix_event_social_post ON event_social_sources (social_post_id)')
    op.execute("CREATE TABLE IF NOT EXISTS article_summaries (\n    id SERIAL PRIMARY KEY,\n    news_article_id INTEGER NOT NULL UNIQUE REFERENCES news_articles(id) ON DELETE CASCADE,\n    short_summary TEXT,\n    detailed_summary TEXT,\n    key_points JSONB NOT NULL DEFAULT '[]'::jsonb,\n    main_entities JSONB NOT NULL DEFAULT '[]'::jsonb,\n    important_dates JSONB NOT NULL DEFAULT '[]'::jsonb,\n    important_locations JSONB NOT NULL DEFAULT '[]'::jsonb,\n    related_developments JSONB NOT NULL DEFAULT '[]'::jsonb,\n    language VARCHAR(10),\n    input_scope VARCHAR(20) NOT NULL DEFAULT 'full',\n    provider VARCHAR(100),\n    model VARCHAR(100),\n    generated_at TIMESTAMP WITH TIME ZONE,\n    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now(),\n    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now()\n)")
    op.execute('CREATE TABLE IF NOT EXISTS article_translations (\n    id SERIAL PRIMARY KEY,\n    news_article_id INTEGER NOT NULL REFERENCES news_articles(id) ON DELETE CASCADE,\n    source_language VARCHAR(10) NOT NULL,\n    target_language VARCHAR(10) NOT NULL,\n    translated_title TEXT,\n    translated_summary TEXT,\n    translated_content TEXT,\n    provider VARCHAR(100),\n    model VARCHAR(100),\n    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now(),\n    CONSTRAINT uq_article_translation UNIQUE (news_article_id, source_language, target_language)\n)')
    op.execute('CREATE INDEX IF NOT EXISTS ix_article_translations_article ON article_translations (news_article_id)')
    op.execute("CREATE TABLE IF NOT EXISTS claims (\n    id SERIAL PRIMARY KEY,\n    news_article_id INTEGER REFERENCES news_articles(id) ON DELETE CASCADE,\n    social_post_id INTEGER REFERENCES social_posts(id) ON DELETE CASCADE,\n    claim_text TEXT NOT NULL,\n    language VARCHAR(10),\n    status VARCHAR(30) NOT NULL DEFAULT 'REPORTED',\n    provider VARCHAR(100),\n    model VARCHAR(100),\n    extracted_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now(),\n    evidence JSONB\n)")
    op.execute('CREATE INDEX IF NOT EXISTS ix_claims_article ON claims (news_article_id)')
    op.execute('CREATE INDEX IF NOT EXISTS ix_claims_status ON claims (status)')
    op.execute('CREATE INDEX IF NOT EXISTS ix_claims_extracted ON claims (extracted_at)')
    op.execute("CREATE TABLE IF NOT EXISTS ai_jobs (\n    id SERIAL PRIMARY KEY,\n    job_type VARCHAR(50) NOT NULL,\n    status VARCHAR(20) NOT NULL DEFAULT 'pending',\n    news_article_id INTEGER REFERENCES news_articles(id) ON DELETE CASCADE,\n    social_post_id INTEGER REFERENCES social_posts(id) ON DELETE CASCADE,\n    target_language VARCHAR(10),\n    provider VARCHAR(100),\n    model VARCHAR(100),\n    attempts INTEGER NOT NULL DEFAULT 0,\n    max_attempts INTEGER NOT NULL DEFAULT 3,\n    error_message TEXT,\n    result JSONB,\n    requested_by INTEGER REFERENCES users(id) ON DELETE SET NULL,\n    started_at TIMESTAMP WITH TIME ZONE,\n    finished_at TIMESTAMP WITH TIME ZONE,\n    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now(),\n    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now()\n)")
    op.execute('CREATE INDEX IF NOT EXISTS ix_ai_jobs_type_status ON ai_jobs (job_type, status)')
    op.execute('CREATE INDEX IF NOT EXISTS ix_ai_jobs_pending ON ai_jobs (status, created_at)')
    op.execute('CREATE INDEX IF NOT EXISTS ix_ai_jobs_article ON ai_jobs (news_article_id)')


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS ai_jobs")
    op.execute("DROP TABLE IF EXISTS claims")
    op.execute("DROP TABLE IF EXISTS article_translations")
    op.execute("DROP TABLE IF EXISTS article_summaries")
    op.execute("DROP TABLE IF EXISTS event_social_sources")
    op.execute("ALTER TABLE event_sources DROP COLUMN IF EXISTS review_status")
    op.execute("ALTER TABLE event_sources DROP COLUMN IF EXISTS reason")
    op.execute("ALTER TABLE event_sources DROP COLUMN IF EXISTS confidence")
    op.execute("ALTER TABLE events DROP COLUMN IF EXISTS summary_generated_at")
    op.execute("ALTER TABLE events DROP COLUMN IF EXISTS ai_model")
    op.execute("ALTER TABLE events DROP COLUMN IF EXISTS ai_summary")
    op.execute("ALTER TABLE events DROP COLUMN IF EXISTS event_status")
    op.execute("ALTER TABLE events DROP COLUMN IF EXISTS verification_status")
    op.execute("DROP TABLE IF EXISTS social_entities")
    op.execute("ALTER TABLE news_entities DROP COLUMN IF EXISTS extracted_at")
    op.execute("ALTER TABLE news_entities DROP COLUMN IF EXISTS model")
    op.execute("ALTER TABLE news_entities DROP COLUMN IF EXISTS language")
    op.execute("ALTER TABLE news_entities DROP COLUMN IF EXISTS mention_text")
    op.execute("ALTER TABLE news_entities DROP COLUMN IF EXISTS confidence")
    op.execute("ALTER TABLE entities DROP COLUMN IF EXISTS aliases")
