from datetime import datetime

from sqlalchemy import BigInteger, Integer, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Quiz(Base):
    __tablename__ = "quizzes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)

    title: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    subject: Mapped[str | None] = mapped_column(
        String(100), nullable=True,
    )

    description: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    target_chat_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("groups.id"),
        nullable=True,
        index=True,
    )

    target_thread_id: Mapped[int | None] = mapped_column(Integer, nullable=True, default=None)

    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="draft",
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
