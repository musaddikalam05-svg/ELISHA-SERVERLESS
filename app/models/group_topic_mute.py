from datetime import datetime

from sqlalchemy import BigInteger, DateTime, Integer
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class GroupTopicMute(Base):
    __tablename__ = "group_topic_mutes"

    chat_id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
    )

    thread_id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
    )

    mute_until: Mapped[datetime | None] = mapped_column(
        DateTime,
        nullable=True,
        default=None,
    )

    muted_by: Mapped[int | None] = mapped_column(
        BigInteger,
        nullable=True,
        default=None,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        default=datetime.utcnow,
    )
