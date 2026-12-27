from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class QuizRun(Base):
    __tablename__ = "quiz_runs"

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
    )

    quiz_id: Mapped[int] = mapped_column(
        ForeignKey("quizzes.id"),
        nullable=False,
        index=True,
    )

    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="scheduled",
    )

    scheduled_at: Mapped[datetime | None] = mapped_column(
        DateTime,
        nullable=True,
    )

    # Optional per-run destination.
    # NULL = use the original Quiz destination.
    target_chat_id: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    target_thread_id: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    subject: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    alert_last_sent_at: Mapped[datetime | None] = mapped_column(
        DateTime,
        nullable=True,
    )
    alert_message_id: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    live_leaderboard_message_id: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    final_leaderboard_message_id: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    seconds_per_question: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=60,
    )

    started_at: Mapped[datetime | None] = mapped_column(
        DateTime,
        nullable=True,
    )

    ended_at: Mapped[datetime | None] = mapped_column(
        DateTime,
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        default=datetime.utcnow,
    )
