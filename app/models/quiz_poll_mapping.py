from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class QuizPollMapping(Base):
    __tablename__ = "quiz_poll_mappings"

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
    )

    quiz_run_id: Mapped[int] = mapped_column(
        ForeignKey("quiz_runs.id"),
        nullable=False,
        index=True,
    )

    question_id: Mapped[int] = mapped_column(
        ForeignKey("questions.id"),
        nullable=False,
        index=True,
    )

    poll_id: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        unique=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        default=datetime.utcnow,
    )
