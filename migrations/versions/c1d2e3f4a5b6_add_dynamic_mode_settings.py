"""add dynamic night mode times and admin exemption

Revision ID: c1d2e3f4a5b6
Revises: b7d8e9f0a1b2
"""

from alembic import op
import sqlalchemy as sa


revision = "c1d2e3f4a5b6"
down_revision = "b7d8e9f0a1b2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "night_mode_topics",
        sa.Column(
            "admins_exempt",
            sa.Boolean(),
            nullable=False,
            server_default=sa.true(),
        ),
    )

    op.add_column(
        "night_mode_topics",
        sa.Column(
            "night_start_minute",
            sa.Integer(),
            nullable=False,
            server_default="1320",
        ),
    )

    op.add_column(
        "night_mode_topics",
        sa.Column(
            "night_end_minute",
            sa.Integer(),
            nullable=False,
            server_default="420",
        ),
    )


def downgrade() -> None:
    op.drop_column("night_mode_topics", "night_end_minute")
    op.drop_column("night_mode_topics", "night_start_minute")
    op.drop_column("night_mode_topics", "admins_exempt")
