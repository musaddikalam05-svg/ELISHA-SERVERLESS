"""add bot messages

Revision ID: 712ecd3f0910
Revises: a959c4d4ddee
Create Date: 2026-09-02 02:18:40.800883

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '712ecd3f0910'
down_revision: Union[str, Sequence[str], None] = 'a959c4d4ddee'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'bot_messages',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('chat_id', sa.BigInteger(), nullable=False),
        sa.Column('message_id', sa.BigInteger(), nullable=False),
        sa.Column('chat_title', sa.String(length=255), nullable=False),
        sa.Column('text', sa.Text(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('message_id'),
    )
    op.create_index(
        'ix_bot_messages_chat_id',
        'bot_messages',
        ['chat_id'],
        unique=False,
    )
    op.create_index(
        'ix_bot_messages_message_id',
        'bot_messages',
        ['message_id'],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index('ix_bot_messages_message_id', table_name='bot_messages')
    op.drop_index('ix_bot_messages_chat_id', table_name='bot_messages')
    op.drop_table('bot_messages')
