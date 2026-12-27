"""add group member tracking

Revision ID: 2029433c1988
Revises: 4dddc9a19533
Create Date: 2026-09-03 01:31:23.058535
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "2029433c1988"
down_revision: Union[str, Sequence[str], None] = "4dddc9a19533"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "groups",
        sa.Column("member_ids", sa.Text(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("groups", "member_ids")
