"""add group welcome system

Revision ID: f2c7a91d4e6b
Revises: e9c54329c1b4
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "f2c7a91d4e6b"
down_revision: Union[str, Sequence[str], None] = "e9c54329c1b4"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "groups",
        sa.Column(
            "welcome_enabled",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )

    op.create_table(
        "group_welcome_history",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("group_id", sa.BigInteger(), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("user_name", sa.String(length=255), nullable=False),
        sa.Column("username", sa.String(length=255), nullable=True),
        sa.Column("join_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("leave_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_joined_at", sa.DateTime(), nullable=True),
        sa.Column("last_left_at", sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_index(
        "ix_group_welcome_history_group_id",
        "group_welcome_history",
        ["group_id"],
    )
    op.create_index(
        "ix_group_welcome_history_user_id",
        "group_welcome_history",
        ["user_id"],
    )

    op.create_table(
        "group_welcome_event",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("group_id", sa.BigInteger(), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("event_type", sa.String(length=16), nullable=False),
        sa.Column("message_text", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_index(
        "ix_group_welcome_event_group_id",
        "group_welcome_event",
        ["group_id"],
    )
    op.create_index(
        "ix_group_welcome_event_created_at",
        "group_welcome_event",
        ["created_at"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_group_welcome_event_created_at",
        table_name="group_welcome_event",
    )
    op.drop_index(
        "ix_group_welcome_event_group_id",
        table_name="group_welcome_event",
    )
    op.drop_table("group_welcome_event")

    op.drop_index(
        "ix_group_welcome_history_user_id",
        table_name="group_welcome_history",
    )
    op.drop_index(
        "ix_group_welcome_history_group_id",
        table_name="group_welcome_history",
    )
    op.drop_table("group_welcome_history")

    op.drop_column("groups", "welcome_enabled")
