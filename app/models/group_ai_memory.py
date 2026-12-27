from datetime import datetime

from sqlalchemy import BigInteger, DateTime, Integer, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class GroupAIMemory(Base):
    __tablename__ = "group_ai_memory"

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        autoincrement=True,
    )

    group_id: Mapped[int] = mapped_column(
        BigInteger,
        index=True,
        nullable=False,
    )

    user_id: Mapped[int] = mapped_column(
        BigInteger,
        index=True,
        nullable=False,
    )

    user_name: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="Unknown User",
    )

    username: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    message_text: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        index=True,
        nullable=False,
        default=datetime.utcnow,
    )
