"""add persistent AutoQuiz jobs

Revision ID: d4e5f6a7b8c9
Revises: c1d2e3f4a5b6
"""

from alembic import op
import sqlalchemy as sa


revision = "d4e5f6a7b8c9"
down_revision = "c1d2e3f4a5b6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "autoquiz_jobs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("owner_id", sa.BigInteger(), nullable=False),
        sa.Column(
            "status",
            sa.String(length=32),
            nullable=False,
            server_default="running",
        ),
        sa.Column(
            "subject",
            sa.String(length=100),
            nullable=False,
        ),
        sa.Column(
            "chapter",
            sa.String(length=255),
            nullable=False,
        ),
        sa.Column(
            "chapter_details_json",
            sa.Text(),
            nullable=True,
        ),
        sa.Column(
            "requested_count",
            sa.Integer(),
            nullable=False,
        ),
        sa.Column(
            "generated_count",
            sa.Integer(),
            nullable=False,
            server_default="0",
        ),
        sa.Column(
            "questions_json",
            sa.Text(),
            nullable=False,
            server_default="[]",
        ),
        sa.Column(
            "retry_round",
            sa.Integer(),
            nullable=False,
            server_default="0",
        ),
        sa.Column(
            "max_retry_rounds",
            sa.Integer(),
            nullable=False,
            server_default="5",
        ),
        sa.Column(
            "progress_chat_id",
            sa.BigInteger(),
            nullable=True,
        ),
        sa.Column(
            "progress_message_id",
            sa.BigInteger(),
            nullable=True,
        ),
        sa.Column(
            "last_error",
            sa.Text(),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(),
            nullable=False,
        ),
    )

    op.create_index(
        "ix_autoquiz_jobs_owner_id",
        "autoquiz_jobs",
        ["owner_id"],
    )

    op.create_index(
        "ix_autoquiz_jobs_status",
        "autoquiz_jobs",
        ["status"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_autoquiz_jobs_status",
        table_name="autoquiz_jobs",
    )
    op.drop_index(
        "ix_autoquiz_jobs_owner_id",
        table_name="autoquiz_jobs",
    )
    op.drop_table("autoquiz_jobs")
