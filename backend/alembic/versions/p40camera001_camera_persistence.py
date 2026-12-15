"""Part 35 Phase D Batch 4 — Camera persistence migration.

Revision ID: p40camera001
Revises: p7idx001
Create Date: 2026-12-10

This migration creates the camera_sources and cameras tables required for
Phase D Batch 4 (Camera Persistence & Backend API). The tables mirror the
SQLAlchemy models in app.db.models and enforce the unique constraint
(source_id, provider_camera_id) and derived indexes.

Idempotent: all CREATE INDEX / CREATE TABLE statements use IF NOT EXISTS /
IF EXISTS patterns where supported, and the upgrade is safe to re-run.
"""
from typing import Sequence, Union

from alembic import op

revision: str = "p40camera001"
down_revision: Union[str, Sequence[str], None] = "p7idx001"
branch_labels: Union[Sequence[str], None] = None
depends_on: Union[Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """CREATE TABLE IF NOT EXISTS camera_sources (
            id SERIAL PRIMARY KEY,
            name VARCHAR(255) NOT NULL,
            provider VARCHAR(100) NOT NULL,
            base_url VARCHAR(500),
            config JSONB,
            is_enabled BOOLEAN NOT NULL DEFAULT TRUE,
            last_sync_at TIMESTAMP WITH TIME ZONE,
            sync_status VARCHAR(50),
            error_count INTEGER NOT NULL DEFAULT 0,
            last_error TEXT,
            last_success_at TIMESTAMP WITH TIME ZONE,
            consecutive_failures INTEGER NOT NULL DEFAULT 0,
            last_checked_at TIMESTAMP WITH TIME ZONE
        )"""
    )
    op.execute(
        """CREATE TABLE IF NOT EXISTS cameras (
            id SERIAL PRIMARY KEY,
            source_id INTEGER NOT NULL REFERENCES camera_sources(id) ON DELETE CASCADE,
            provider_camera_id VARCHAR(255) NOT NULL,
            name VARCHAR(255) NOT NULL,
            description TEXT,
            source_url VARCHAR(500),
            metadata_url VARCHAR(500),
            content_type VARCHAR(50) NOT NULL,
            camera_type VARCHAR(50) NOT NULL,
            latitude FLOAT,
            longitude FLOAT,
            location_name VARCHAR(255),
            country_code VARCHAR(3),
            region VARCHAR(100),
            status VARCHAR(50) NOT NULL DEFAULT 'unverified',
            verification_status VARCHAR(50),
            last_checked_at TIMESTAMP WITH TIME ZONE,
            last_seen_at TIMESTAMP WITH TIME ZONE,
            is_enabled BOOLEAN NOT NULL DEFAULT TRUE,
            metadata JSONB
        )"""
    )
    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS "
        "uq_camera_source_provider_camera_id ON cameras (source_id, provider_camera_id)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_cameras_provider_status ON cameras (source_id, status)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_cameras_content_type ON cameras (content_type)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_cameras_country_region ON cameras (country_code, region)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_cameras_enabled_status ON cameras (is_enabled, status)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_cameras_enabled_status ON cameras")
    op.execute("DROP INDEX IF EXISTS ix_cameras_country_region ON cameras")
    op.execute("DROP INDEX IF EXISTS ix_cameras_content_type ON cameras")
    op.execute("DROP INDEX IF EXISTS ix_cameras_provider_status ON cameras")
    op.execute("DROP INDEX IF EXISTS uq_camera_source_provider_camera_id ON cameras")
    op.execute("DROP TABLE IF EXISTS cameras")
    op.execute("DROP TABLE IF EXISTS camera_sources")