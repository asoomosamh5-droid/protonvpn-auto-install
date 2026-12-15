"""Part 35 Phase D Batch 6 — Satellite scene persistence migration.

Revision ID: p41scene001
Revises: p27alert001
Create Date: 2026-12-10

This migration creates the satellite_scenes table required for
Phase D Batch 6 (Satellite Search & Persistence API). The table mirrors
the domain SatelliteScene models in app.services.satellites.models and
enforces the unique constraint (provider_id, provider_scene_id) plus
derived indexes for bounding-box, temporal, cloud cover, provider,
verification, availability, and acquisition-type queries.

No PostGIS extension is required: bounding_box and geometry are stored
as JSONB. CRS is restricted to WGS84/EPSG:4326 by the validator layer.

Idempotent: all CREATE INDEX / CREATE TABLE statements use IF NOT EXISTS
and the upgrade is safe to re-run.

IMPORTANT: This migration must NOT be applied to production without
explicit operator approval. Running alembic upgrade p41scene001 is the
only supported way to apply it; no DDL should be executed directly.
"""

from typing import Sequence, Union

from alembic import op

revision: str = "p41scene001"
down_revision: Union[str, Sequence[str], None] = "p27alert001"
branch_labels: Union[Sequence[str], None] = None
depends_on: Union[Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """CREATE TABLE IF NOT EXISTS satellite_scenes (
            id SERIAL PRIMARY KEY,
            provider_id VARCHAR(100),
            provider_scene_id VARCHAR(255),
            product_id VARCHAR(255),
            collection_id VARCHAR(255),
            satellite_name VARCHAR(255),
            sensor_name VARCHAR(255),
            product_type VARCHAR(100),
            source_url VARCHAR(500),
            metadata_url VARCHAR(500),
            bounding_box JSONB,
            geometry JSONB,
            coordinate_reference_system VARCHAR(50),
            spatial_resolution_meters DOUBLE PRECISION,
            acquisition_time TIMESTAMP WITH TIME ZONE,
            published_time TIMESTAMP WITH TIME ZONE,
            fetched_at TIMESTAMP WITH TIME ZONE,
            processing_time DOUBLE PRECISION,
            cloud_cover_percentage DOUBLE PRECISION,
            band_information JSONB,
            processing_level VARCHAR(50),
            quality_indicators JSONB,
            availability_status VARCHAR(50),
            acquisition_type VARCHAR(50),
            acquisition_evidence TEXT,
            verification_status VARCHAR(50),
            license TEXT,
            usage_constraints TEXT,
            metadata_verified_at TIMESTAMP WITH TIME ZONE,
            last_checked_at TIMESTAMP WITH TIME ZONE,
            source_status VARCHAR(50),
            extra JSONB,
            created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
            updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW()
        )"""
    )
    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS "
        "uq_satellite_provider_scene_id ON satellite_scenes (provider_id, provider_scene_id)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_satellite_scenes_provider_status "
        "ON satellite_scenes (provider_id, source_status)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_satellite_scenes_availability "
        "ON satellite_scenes (availability_status)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_satellite_scenes_acquisition "
        "ON satellite_scenes (acquisition_type)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_satellite_scenes_acquisition_time "
        "ON satellite_scenes (acquisition_time)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_satellite_scenes_published_time "
        "ON satellite_scenes (published_time)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_satellite_scenes_cloud_cover "
        "ON satellite_scenes (cloud_cover_percentage)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_satellite_scenes_verified "
        "ON satellite_scenes (verification_status)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_satellite_scenes_verified")
    op.execute("DROP INDEX IF EXISTS ix_satellite_scenes_cloud_cover")
    op.execute("DROP INDEX IF EXISTS ix_satellite_scenes_published_time")
    op.execute("DROP INDEX IF EXISTS ix_satellite_scenes_acquisition_time")
    op.execute("DROP INDEX IF EXISTS ix_satellite_scenes_acquisition")
    op.execute("DROP INDEX IF EXISTS ix_satellite_scenes_availability")
    op.execute("DROP INDEX IF EXISTS ix_satellite_scenes_provider_status")
    op.execute("DROP INDEX IF EXISTS uq_satellite_provider_scene_id")
    op.execute("DROP TABLE IF EXISTS satellite_scenes")
