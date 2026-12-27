"""add quiz poll mappings

Revision ID: ace0f3d88647
Revises: 69678c68a814
Create Date: 2026-09-01
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "ace0f3d88647"
down_revision: Union[str, Sequence[str], None] = "69678c68a814"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "quiz_poll_mappings",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("quiz_run_id", sa.Integer(), nullable=False),
        sa.Column("question_id", sa.Integer(), nullable=False),
        sa.Column("poll_id", sa.String(length=255), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),

        sa.ForeignKeyConstraint(
            ["quiz_run_id"],
            ["quiz_runs.id"],
        ),
        sa.ForeignKeyConstraint(
            ["question_id"],
            ["questions.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "poll_id",
            name="uq_quiz_poll_mappings_poll_id",
        ),
        sa.UniqueConstraint(
            "quiz_run_id",
            "question_id",
            name="uq_quiz_poll_mappings_run_question",
        ),
    )

    op.create_index(
        op.f("ix_quiz_poll_mappings_quiz_run_id"),
        "quiz_poll_mappings",
        ["quiz_run_id"],
        unique=False,
    )

    op.create_index(
        op.f("ix_quiz_poll_mappings_question_id"),
        "quiz_poll_mappings",
        ["question_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_quiz_poll_mappings_question_id"),
        table_name="quiz_poll_mappings",
    )

    op.drop_index(
        op.f("ix_quiz_poll_mappings_quiz_run_id"),
        table_name="quiz_poll_mappings",
    )

    op.drop_table("quiz_poll_mappings")
