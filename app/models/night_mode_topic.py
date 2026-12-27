from datetime import datetime

from sqlalchemy import BigInteger, Boolean, DateTime, Integer
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class NightModeTopic(Base):
    __tablename__ = "night_mode_topics"

    chat_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    thread_id: Mapped[int] = mapped_column(Integer, primary_key=True)

    enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True
    )

    notification_message_id: Mapped[int | None] = mapped_column(
        Integer, nullable=True, default=None
    )

    day_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )

    day_notification_message_id: Mapped[int | None] = mapped_column(
        Integer, nullable=True, default=None
    )

    day_start_minute: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=540,
    )

    day_end_minute: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=900,
    )

    admins_exempt: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
    )

    night_start_minute: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1320,
    )

    night_end_minute: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=420,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=datetime.utcnow
    )
