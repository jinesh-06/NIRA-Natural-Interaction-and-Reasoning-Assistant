"""add_assistant_state_table

Revision ID: 1a705e7119c8
Revises: c95f000b8d90
Create Date: 2026-12-31 19:15:58.435186

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "1a705e7119c8"
down_revision: str | Sequence[str] | None = "c95f000b8d90"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create the singleton assistant_state table."""
    op.create_table(
        "assistant_state",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column(
            "is_active",
            sa.Boolean(),
            server_default=sa.false(),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint("id = 1", name=op.f("ck_assistant_state_singleton_row")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_assistant_state")),
    )


def downgrade() -> None:
    """Drop the assistant_state table."""
    op.drop_table("assistant_state")
