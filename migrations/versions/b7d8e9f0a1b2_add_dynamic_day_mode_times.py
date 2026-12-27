"""add dynamic day mode times

Revision ID: b7d8e9f0a1b2
Revises: 014c072e4ab9
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "b7d8e9f0a1b2"
down_revision: Union[str, Sequence[str], None] = "014c072e4ab9"

branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "night_mode_topics",
        sa.Column(
            "day_start_minute",
            sa.Integer(),
            nullable=False,
            server_default="540",
        ),
    )

    op.add_column(
        "night_mode_topics",
        sa.Column(
            "day_end_minute",
            sa.Integer(),
            nullable=False,
            server_default="900",
        ),
    )


def downgrade() -> None:
    op.drop_column(
        "night_mode_topics",
        "day_end_minute",
    )

    op.drop_column(
        "night_mode_topics",
        "day_start_minute",
    )
