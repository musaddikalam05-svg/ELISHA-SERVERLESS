"""add quiz groups and target chat

Revision ID: 69678c68a814
Revises: 5c1757a93101
Create Date: 2026-09-01 13:44:45.253156

"""
from typing import Sequence, Union

from alembic import op


revision: str = "69678c68a814"
down_revision: Union[str, Sequence[str], None] = "5c1757a93101"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # groups table and target_chat_id column already exist.
    # They were successfully created during the previous
    # partially completed migration attempt.
    #
    # Only the foreign key is still missing.
    #
    # SQLite requires batch mode to add a foreign key
    # to an existing table.

    with op.batch_alter_table("quizzes") as batch_op:
        batch_op.create_foreign_key(
            "fk_quizzes_target_chat_id_groups",
            "groups",
            ["target_chat_id"],
            ["id"],
        )


def downgrade() -> None:
    with op.batch_alter_table("quizzes") as batch_op:
        batch_op.drop_constraint(
            "fk_quizzes_target_chat_id_groups",
            type_="foreignkey",
        )
