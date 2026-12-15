"""Part 27: alert episode number for source-failure re-arming.

Revision ID: p27alert001
Revises: p22abbad001
Create Date: 2026-12-09

Additive and reversible:
- alert_matches: +episode (default 1). The old unique constraint
  (rule_id, record_type, record_id) is replaced by
  (rule_id, record_type, record_id, episode) so a source that recovers
  and later fails again can produce a new AlertMatch/notification for
  the new failure episode without deleting or rewriting history.
- Downgrade keeps only episode-1 rows (later episodes are dropped),
  restores the original unique constraint, drops the column.
"""
from alembic import op
import sqlalchemy as sa

revision: str = "p27alert001"
down_revision: str | None = "p22abbad001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("alert_matches", sa.Column(
        "episode", sa.Integer(), nullable=False, server_default="1"))
    op.drop_constraint("uq_alert_match_once", "alert_matches", type_="unique")
    op.create_unique_constraint(
        "uq_alert_match_episode", "alert_matches",
        ["rule_id", "record_type", "record_id", "episode"])


def downgrade() -> None:
    op.drop_constraint("uq_alert_match_episode", "alert_matches", type_="unique")
    op.execute("DELETE FROM alert_matches WHERE episode > 1")
    op.create_unique_constraint(
        "uq_alert_match_once", "alert_matches",
        ["rule_id", "record_type", "record_id"])
    op.drop_column("alert_matches", "episode")
