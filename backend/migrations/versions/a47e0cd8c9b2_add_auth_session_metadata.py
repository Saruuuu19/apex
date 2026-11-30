"""Add creation time and user agent to auth sessions.

Revision ID: a47e0cd8c9b2
Revises: 3d90b14f765c
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "a47e0cd8c9b2"
down_revision: str | Sequence[str] | None = "3d90b14f765c"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "auth_sessions", sa.Column("created_at", sa.DateTime(), nullable=True)
    )
    op.add_column("auth_sessions", sa.Column("user_agent", sa.Text(), nullable=True))
    # Honor legacy expirations without giving sessions of unknown age a fresh window.
    op.execute(
        "UPDATE auth_sessions SET created_at = "
        "datetime(substr(expires_at, 1, 19), '-90 days') || substr(expires_at, 20)"
    )
    with op.batch_alter_table("auth_sessions") as batch_op:
        batch_op.alter_column("created_at", existing_type=sa.DateTime(), nullable=False)


def downgrade() -> None:
    with op.batch_alter_table("auth_sessions") as batch_op:
        batch_op.drop_column("user_agent")
        batch_op.drop_column("created_at")
