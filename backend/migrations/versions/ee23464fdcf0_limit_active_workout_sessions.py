"""Allow only one active workout session per user.

Revision ID: ee23464fdcf0
Revises: a47e0cd8c9b2
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "ee23464fdcf0"
down_revision: str | Sequence[str] | None = "a47e0cd8c9b2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_index(
        "uq_workout_sessions_active_user",
        "workout_sessions",
        ["user_id"],
        unique=True,
        sqlite_where=sa.text("completed_at IS NULL"),
        postgresql_where=sa.text("completed_at IS NULL"),
    )


def downgrade() -> None:
    op.drop_index("uq_workout_sessions_active_user", table_name="workout_sessions")
