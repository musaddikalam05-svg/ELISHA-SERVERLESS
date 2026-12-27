from alembic import op
import sqlalchemy as sa

revision = "5f8a2d1c7b34"
down_revision = "4c2e7f91ab36"
branch_labels = None
depends_on = None

def upgrade():
    op.add_column("groups", sa.Column("quiz_thread_id", sa.Integer(), nullable=True))
    op.add_column("quizzes", sa.Column("target_thread_id", sa.Integer(), nullable=True))

def downgrade():
    op.drop_column("quizzes", "target_thread_id")
    op.drop_column("groups", "quiz_thread_id")
