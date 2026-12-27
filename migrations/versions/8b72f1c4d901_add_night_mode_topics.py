"""add night mode topics

Revision ID: 8b72f1c4d901
Revises: 7c91e4b2a6d8
"""

from alembic import op
import sqlalchemy as sa


revision = "8b72f1c4d901"
down_revision = "7c91e4b2a6d8"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "night_mode_topics",
        sa.Column("chat_id", sa.BigInteger(), nullable=False),
        sa.Column("thread_id", sa.Integer(), nullable=False),
        sa.Column(
            "enabled",
            sa.Boolean(),
            nullable=False,
            server_default=sa.true(),
        ),
        sa.Column("notification_message_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("chat_id", "thread_id"),
    )


def downgrade():
    op.drop_table("night_mode_topics")
