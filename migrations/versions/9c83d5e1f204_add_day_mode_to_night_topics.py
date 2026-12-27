"""add day mode to night mode topics

Revision ID: 9c83d5e1f204
Revises: 8b72f1c4d901
"""

from alembic import op
import sqlalchemy as sa


revision = "9c83d5e1f204"
down_revision = "8b72f1c4d901"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "night_mode_topics",
        sa.Column(
            "day_enabled",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )
    op.add_column(
        "night_mode_topics",
        sa.Column(
            "day_notification_message_id",
            sa.Integer(),
            nullable=True,
        ),
    )


def downgrade():
    op.drop_column(
        "night_mode_topics",
        "day_notification_message_id",
    )
    op.drop_column(
        "night_mode_topics",
        "day_enabled",
    )
