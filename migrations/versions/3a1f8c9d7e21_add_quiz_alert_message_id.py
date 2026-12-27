"""add quiz alert message id

Revision ID: 3a1f8c9d7e21
Revises: 2d9782fb6b48
"""

from alembic import op
import sqlalchemy as sa

revision = "3a1f8c9d7e21"
down_revision = "2d9782fb6b48"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "quiz_runs",
        sa.Column("alert_message_id", sa.Integer(), nullable=True),
    )


def downgrade():
    op.drop_column("quiz_runs", "alert_message_id")
