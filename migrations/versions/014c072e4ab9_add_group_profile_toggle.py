"""add group profile toggle

Revision ID: 014c072e4ab9
Revises: a7b8c9d0e1f2
"""

from alembic import op
import sqlalchemy as sa


revision = "014c072e4ab9"
down_revision = "a7b8c9d0e1f2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "groups",
        sa.Column(
            "profile_enabled",
            sa.Boolean(),
            nullable=False,
            server_default="1",
        ),
    )


def downgrade() -> None:
    op.drop_column("groups", "profile_enabled")
