"""add live leaderboard message id

Revision ID: 4c2e7f91ab36
Revises: 3a1f8c9d7e21
"""

from alembic import op
import sqlalchemy as sa

revision = "4c2e7f91ab36"
down_revision = "3a1f8c9d7e21"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "quiz_runs",
        sa.Column("live_leaderboard_message_id", sa.Integer(), nullable=True),
    )


def downgrade():
    op.drop_column("quiz_runs", "live_leaderboard_message_id")
