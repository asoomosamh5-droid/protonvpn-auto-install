"""Add TimestampMixin columns to cameras and camera_sources.

The Batch 4 camera migration created both tables without
created_at/updated_at, while the models use TimestampMixin, so any
fresh database (migrations only) 500s on camera queries with
"column cameras.created_at does not exist". Guarded by inspection:
databases already carrying the columns (e.g. local dev DBs built
with create_all) are left untouched.
"""
import sqlalchemy as sa
from alembic import op

revision: str = "p43camts001"
down_revision: str = "p42merge001"
branch_labels: str | None = None
depends_on: str | None = None

_TABLES = ("cameras", "camera_sources")
_COLUMNS = ("created_at", "updated_at")


def _existing_columns(table: str) -> set[str]:
    insp = sa.inspect(op.get_bind())
    if table not in insp.get_table_names():
        return set()
    return {c["name"] for c in insp.get_columns(table)}


def upgrade() -> None:
    for table in _TABLES:
        existing = _existing_columns(table)
        if not existing and table not in sa.inspect(op.get_bind()).get_table_names():
            continue
        for col in _COLUMNS:
            if col not in existing:
                op.add_column(
                    table,
                    sa.Column(col, sa.DateTime(timezone=True),
                              server_default=sa.func.now(), nullable=False),
                )


def downgrade() -> None:
    for table in _TABLES:
        existing = _existing_columns(table)
        for col in _COLUMNS:
            if col in existing:
                op.drop_column(table, col)
