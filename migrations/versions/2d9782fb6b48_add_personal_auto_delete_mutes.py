"""add personal auto delete mutes

Revision ID: 2d9782fb6b48
Revises: 2029433c1988
"""

from alembic import op
import sqlalchemy as sa


revision = "2d9782fb6b48"
down_revision = "2029433c1988"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "group_personal_mutes",
        sa.Column("chat_id", sa.BigInteger(), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("mute_until", sa.DateTime(), nullable=True),
        sa.Column("muted_by", sa.BigInteger(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("chat_id", "user_id"),
    )


def downgrade():
    op.drop_table("group_personal_mutes")
