"""add yakeen announcement settings

Revision ID: 5ae0479d7fc6
Revises: f1a7c9d2e4b6
Create Date: 2026-09-10
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "5ae0479d7fc6"
down_revision: Union[str, Sequence[str], None] = "f1a7c9d2e4b6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "groups",
        sa.Column(
            "yakeen_announcement_thread_id",
            sa.Integer(),
            nullable=True,
        ),
    )
    op.add_column(
        "groups",
        sa.Column(
            "yakeen_announcement_message_id",
            sa.Integer(),
            nullable=True,
        ),
    )


def downgrade() -> None:
    op.drop_column("groups", "yakeen_announcement_message_id")
    op.drop_column("groups", "yakeen_announcement_thread_id")
