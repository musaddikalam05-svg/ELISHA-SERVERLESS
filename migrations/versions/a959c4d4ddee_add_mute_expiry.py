"""add mute expiry

Revision ID: a959c4d4ddee
Revises: ace0f3d88647
Create Date: 2026-09-02 01:48:57.495203

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a959c4d4ddee'
down_revision: Union[str, Sequence[str], None] = 'ace0f3d88647'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "groups",
        sa.Column("mute_until", sa.DateTime(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("groups", "mute_until")
