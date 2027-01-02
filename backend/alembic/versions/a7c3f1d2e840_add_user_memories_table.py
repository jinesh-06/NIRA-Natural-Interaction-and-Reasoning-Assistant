"""add_user_memories_table

Revision ID: a7c3f1d2e840
Revises: 528fd8952e04
Create Date: 2027-01-02 14:12:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "a7c3f1d2e840"
down_revision: str | Sequence[str] | None = "528fd8952e04"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create user_memories table with uniqueness, category check, and indexes."""
    op.create_table(
        "user_memories",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.String(length=120), nullable=False),
        sa.Column("memory_key", sa.String(length=100), nullable=False),
        sa.Column("memory_value", sa.Text(), nullable=False),
        sa.Column(
            "category",
            sa.String(length=30),
            server_default="other",
            nullable=False,
        ),
        sa.Column("source_session_id", sa.Uuid(), nullable=True),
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
        sa.CheckConstraint(
            "category IN ('personal', 'preference', 'work', 'location', 'other')",
            name=op.f("ck_user_memories_valid_category"),
        ),
        sa.ForeignKeyConstraint(
            ["source_session_id"],
            ["chat_sessions.id"],
            name=op.f("fk_user_memories_source_session_id_chat_sessions"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_user_memories")),
        sa.UniqueConstraint(
            "user_id",
            "memory_key",
            name=op.f("uq_user_memories_user_id_memory_key"),
        ),
    )
    op.create_index(
        op.f("ix_user_memories_category"),
        "user_memories",
        ["category"],
        unique=False,
    )
    op.create_index(
        op.f("ix_user_memories_source_session_id"),
        "user_memories",
        ["source_session_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_user_memories_user_id"),
        "user_memories",
        ["user_id"],
        unique=False,
    )
    op.create_index(
        "ix_user_memories_user_id_updated_at",
        "user_memories",
        ["user_id", "updated_at"],
        unique=False,
    )


def downgrade() -> None:
    """Drop user_memories table and indexes."""
    op.drop_index("ix_user_memories_user_id_updated_at", table_name="user_memories")
    op.drop_index(op.f("ix_user_memories_user_id"), table_name="user_memories")
    op.drop_index(op.f("ix_user_memories_source_session_id"), table_name="user_memories")
    op.drop_index(op.f("ix_user_memories_category"), table_name="user_memories")
    op.drop_table("user_memories")
