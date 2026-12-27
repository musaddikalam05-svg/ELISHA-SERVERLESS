from datetime import datetime

from sqlalchemy import BigInteger, DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class AutoQuizJob(Base):
    __tablename__ = "autoquiz_jobs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)

    owner_id: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
        index=True,
    )

    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="running",
        index=True,
    )

    subject: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    chapter: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    chapter_details_json: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    question_style: Mapped[str] = mapped_column(
        String(32), nullable=False, default="normal", server_default="normal"
    )

    requested_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    generated_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
    )

    questions_json: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="[]",
    )

    retry_round: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
    )

    max_retry_rounds: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=5,
    )

    progress_chat_id: Mapped[int | None] = mapped_column(
        BigInteger,
        nullable=True,
    )

    progress_message_id: Mapped[int | None] = mapped_column(
        BigInteger,
        nullable=True,
    )

    last_error: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        default=datetime.utcnow,
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
    )
