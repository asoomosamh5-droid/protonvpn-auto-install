"""Merge the two divergent heads into a single head.

Revision ID: p42merge001
Revises: p40camera001, p41scene001
Create Date: 2026-12-15

History: both p22abbad001 -> p27alert001 -> p41scene001 and p40camera001
branch from p7idx001, leaving two heads. `alembic upgrade head` would
stamp both, and any tooling expecting a single head (Render pre-deploy,
test_phase7_migration_is_head) breaks or stays ambiguous. This empty
merge migration restores one head without touching data or DDL:
both branch migrations are idempotent (IF NOT EXISTS), so databases
already stamped at p27alert001 with tables present upgrade cleanly,
and fresh databases apply both branches then merge.
"""

from typing import Sequence, Union

from alembic import op  # noqa: F401  (no DDL in a merge migration)

revision: str = "p42merge001"
down_revision: Union[str, Sequence[str], None] = ("p40camera001", "p41scene001")
branch_labels: Union[Sequence[str], None] = None
depends_on: Union[Sequence[str], None] = None


def upgrade() -> None:
    # Merge-only revision: no schema/data changes.
    pass


def downgrade() -> None:
    # Merge-only revision: no schema/data changes.
    pass
