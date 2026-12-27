from datetime import datetime

from sqlalchemy import BigInteger, DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class GroupWelcomeHistory(Base):
    __tablename__ = "group_welcome_history"

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        autoincrement=True,
    )

    group_id: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
        index=True,
    )

    user_id: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
        index=True,
    )

    user_name: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    username: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
    )

    join_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
    )

    leave_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
    )

    last_joined_at: Mapped[datetime | None] = mapped_column(
        DateTime,
        nullable=True,
    )

    last_left_at: Mapped[datetime | None] = mapped_column(
        DateTime,
        nullable=True,
    )


class GroupWelcomeEvent(Base):
    __tablename__ = "group_welcome_event"

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        autoincrement=True,
    )

    group_id: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
        index=True,
    )

    user_id: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
    )

    event_type: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
    )

    message_text: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        default=datetime.utcnow,
        index=True,
    )
