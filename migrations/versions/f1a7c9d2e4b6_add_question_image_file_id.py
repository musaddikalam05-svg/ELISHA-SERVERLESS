"""add question image file id

Revision ID: f1a7c9d2e4b6
Revises: e9c54329c1b4
"""
from alembic import op
import sqlalchemy as sa

revision = "f1a7c9d2e4b6"
down_revision = "f2c7a91d4e6b"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "questions",
        sa.Column("image_file_id", sa.Text(), nullable=True),
    )


def downgrade():
    op.drop_column("questions", "image_file_id")
