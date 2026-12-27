from datetime import datetime

from sqlalchemy import BigInteger, Boolean, DateTime, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class QuizManagerAccess(Base):
    __tablename__ = "quiz_manager_access"

    user_id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
    )

    group_id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
    )

    enabled: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default="1",
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=func.now(),
    )
