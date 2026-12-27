"""add muted group permissions

Revision ID: 4dddc9a19533
Revises: 712ecd3f0910
Create Date: 2026-09-02 11:30:18.025270

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '4dddc9a19533'
down_revision: Union[str, Sequence[str], None] = '712ecd3f0910'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        'groups',
        sa.Column('muted_permissions', sa.Text(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column('groups', 'muted_permissions')
