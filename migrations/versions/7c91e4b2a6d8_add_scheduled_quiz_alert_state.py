"""add scheduled quiz alert state

Revision ID: 7c91e4b2a6d8
Revises: 5ae0479d7fc6
"""

from alembic import op
import sqlalchemy as sa


revision = "7c91e4b2a6d8"
down_revision = "5ae0479d7fc6"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "quiz_runs",
        sa.Column("subject", sa.String(length=100), nullable=True),
    )
    op.add_column(
        "quiz_runs",
        sa.Column("alert_last_sent_at", sa.DateTime(), nullable=True),
    )


def downgrade():
    op.drop_column("quiz_runs", "alert_last_sent_at")
    op.drop_column("quiz_runs", "subject")
