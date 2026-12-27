"""add group ai memory

Revision ID: e9c54329c1b4
Revises: 5f8a2d1c7b34
Create Date: 2026-09-09 12:22:19.371991

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'e9c54329c1b4'
down_revision: Union[str, Sequence[str], None] = '5f8a2d1c7b34'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "group_ai_memory",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("group_id", sa.BigInteger(), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("user_name", sa.Text(), nullable=False),
        sa.Column("username", sa.Text(), nullable=True),
        sa.Column("message_text", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_index(
        "ix_group_ai_memory_group_id",
        "group_ai_memory",
        ["group_id"],
    )

    op.create_index(
        "ix_group_ai_memory_user_id",
        "group_ai_memory",
        ["user_id"],
    )

    op.create_index(
        "ix_group_ai_memory_created_at",
        "group_ai_memory",
        ["created_at"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_group_ai_memory_created_at",
        table_name="group_ai_memory",
    )
    op.drop_index(
        "ix_group_ai_memory_user_id",
        table_name="group_ai_memory",
    )
    op.drop_index(
        "ix_group_ai_memory_group_id",
        table_name="group_ai_memory",
    )
    op.drop_table("group_ai_memory")
