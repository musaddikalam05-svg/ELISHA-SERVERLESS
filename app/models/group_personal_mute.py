from datetime import datetime
from sqlalchemy import BigInteger, Boolean, DateTime, Text
from sqlalchemy.orm import Mapped, mapped_column
from app.models.base import Base


class GroupPersonalMute(Base):
    __tablename__ = "group_personal_mutes"

    chat_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    mute_until: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, default=None)
    muted_by: Mapped[int | None] = mapped_column(BigInteger, nullable=True, default=None)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.utcnow)

    # Saved administrator permissions for temporary mute/demotion.
    admin_permissions: Mapped[str | None] = mapped_column(
        Text, nullable=True, default=None
    )

    # Human-readable reason for condition-based mutes.
    mute_reason: Mapped[str | None] = mapped_column(
        Text, nullable=True, default=None
    )

    # Permissions saved before native personal mute.
    member_permissions: Mapped[str | None] = mapped_column(
        Text, nullable=True, default=None
    )

    # Only slash-command personal mutes use native restriction enforcement.
    # Callback mutes retain their existing deletion path.
    native_lock: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )

