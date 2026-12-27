"""add quiz manager access

Revision ID: a7b8c9d0e1f2
Revises: 9c83d5e1f204
"""

from alembic import op
import sqlalchemy as sa


revision = "a7b8c9d0e1f2"
down_revision = "9c83d5e1f204"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "quiz_manager_access",
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("group_id", sa.BigInteger(), nullable=False),
        sa.Column(
            "enabled",
            sa.Boolean(),
            nullable=False,
            server_default=sa.true(),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.PrimaryKeyConstraint("user_id", "group_id"),
    )


def downgrade():
    op.drop_table("quiz_manager_access")
